import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from experiments import analyze_challenge as challenge
from src import task_scoring


def challenge_fixture():
    cases = (
        ("single_needle", "identifier", "Tag_A-1"),
        ("multi_needle", "ordered_identifiers", "V1, V2, V3, V4"),
        ("variable_tracking", "identifier", "A"),
        ("aggregation", "integer", "-5"),
        ("decimal_reasoning", "decimal", "1.50"),
    )
    dataset = []
    for index, (family, answer_type, answer) in enumerate(cases):
        context = f"Source record {index} gives a complete task description."
        dataset.append({"id": f"item{index}", "question": f"Find the requested value for task {index}.",
                        "context": context, "context_sha256": hashlib.sha256(context.encode()).hexdigest(),
                        "answer": answer, "answer_aliases": [answer], "answer_type": answer_type,
                        "dataset_family": family, "split": "eval"})
    payload = json.dumps(dataset).encode()
    sha = hashlib.sha256(payload).hexdigest()
    config = {"provider": "groq", "model": "test-model", "benchmark_sha256": sha,
              "scoring_version": "qa-alias-exact-f1-v1", "max_completion_tokens": 1000,
              "max_input_characters": 16000, "root_temperature": 0.0}
    runs = []
    for condition in challenge.CONDITIONS:
        rows = []
        for index, source in enumerate(dataset, 1):
            row = {key: source[key] for key in
                   ("id", "question", "answer", "answer_aliases", "answer_type", "context_sha256")}
            row.update(prediction=source["answer"].replace(", ", ","), elapsed_seconds=2.0,
                       execution_failed=False, rlm_subcalls=1,
                       usage={"model_usage_summaries": {"test-model": {
                           "total_calls": 2, "total_input_tokens": 110, "total_output_tokens": 20}}})
            if condition == "baseline_rsa_long_context":
                row["completions"] = [{"physical_attempts": 2}, {"physical_attempts": 1}]
            else:
                row["direct_inference"] = {"schema_version": "direct-inference-v1", "logical_calls": 1,
                                            "physical_attempts": 2, "prompt_tokens": 110, "completion_tokens": 20}
            if condition == "combined":
                row.update(proxy_logical_calls_including_failed=index*2, proxy_physical_attempts=index*3,
                           proxy_reported_prompt_tokens=index*200, proxy_reported_completion_tokens=index*20,
                           proxy_elapsed_seconds=index*.5)
            rows.append(row)
        runs.append({"condition": condition, "run_config": dict(config), "examples": rows})
    manifest = {"status": "complete", "run_id": "challenge_fixture", "split": "eval",
                "dataset_sha256": sha, "method_order": list(challenge.CONDITIONS),
                "scoring_policy": {"primary": task_scoring.SCORING_VERSION,
                                   "frozen_before_inference": True, "answer_type_field": "answer_type"},
                "source_sha256": {"src/task_scoring.py": hashlib.sha256(Path(task_scoring.__file__).read_bytes()).hexdigest()},
                "profile": {"MODEL_PROVIDER": "groq", "GROQ_MODEL_NAME": "test-model"}}
    return dataset, runs, manifest, sha


class ChallengeAnalysisTests(unittest.TestCase):
    def test_typed_success_uses_order_cardinality_and_signs_without_historical_diagnostic(self):
        dataset, runs, manifest, sha = challenge_fixture()
        report, rows = challenge.build_analysis(dataset, runs, manifest, sha)
        self.assertEqual(report["methods"]["combined"]["correct"], 5)
        self.assertEqual(report["holm_hypothesis_count"], 12)
        self.assertEqual(len(rows), 15)
        # Four identifiers are legitimate; the historical fixed-three diagnostic is not called.
        for prediction in ("V1,V2,V3", "V2,V1,V3,V4", "V1,V2,V3,V4,V5"):
            changed = copy.deepcopy(runs)
            changed[2]["examples"][1]["prediction"] = prediction
            changed_report, _ = challenge.build_analysis(dataset, changed, manifest, sha)
            self.assertEqual(changed_report["methods"]["combined"]["correct"], 4)
        runs[2]["examples"][3]["prediction"] = "5"
        report, _ = challenge.build_analysis(dataset, runs, manifest, sha)
        self.assertEqual(report["methods"]["combined"]["correct"], 4)

    def test_failure_overrides_stale_matching_answers_for_every_route(self):
        for condition_index in range(3):
            for field, value in (("execution_failed", True), ("error_type", "TimeoutError"),
                                 ("verification_error", "fallback failed"), ("fallback_error", "budget exceeded")):
                with self.subTest(condition=condition_index, field=field):
                    dataset, runs, manifest, sha = challenge_fixture()
                    runs[condition_index]["examples"][0][field] = value
                    report, rows = challenge.build_analysis(dataset, runs, manifest, sha)
                    summary = report["methods"][challenge.CONDITIONS[condition_index]]
                    self.assertEqual(summary["correct"], 4)
                    self.assertEqual(summary["num_examples"], 5)
                    self.assertEqual(summary["execution_failures"], 1)
                    self.assertFalse(rows[condition_index*5]["task_correct"])

    def test_successful_fallback_allowed_but_missing_verification_fails(self):
        dataset, runs, manifest, sha = challenge_fixture()
        runs[2]["examples"][0]["full_context_fallback"] = True
        report, _ = challenge.build_analysis(dataset, runs, manifest, sha)
        self.assertEqual(report["methods"]["combined"]["correct"], 5)
        runs[2]["examples"][0]["rlm_subcalls"] = 0
        report, _ = challenge.build_analysis(dataset, runs, manifest, sha)
        self.assertEqual(report["methods"]["combined"]["correct"], 4)

    def test_legacy_extraction_failure_does_not_override_valid_typed_answer(self):
        dataset, runs, manifest, sha = challenge_fixture()
        for run in runs:
            run["examples"][2].update(prediction="Answer: A", extraction_failed=True)
        report, _ = challenge.build_analysis(dataset, runs, manifest, sha)
        self.assertTrue(all(report["methods"][c]["correct"] == 5 for c in challenge.CONDITIONS))

    def test_reference_type_context_order_hash_and_profile_mismatches_fail(self):
        cases = (
            ("source_alias", lambda d, r, m: d[0].update(answer_aliases=[])),
            ("bad_reference", lambda d, r, m: d[3].update(answer_aliases=["-5", "five"])),
            ("raw_alias", lambda d, r, m: r[1]["examples"][0].update(answer_aliases=["other"])),
            ("type", lambda d, r, m: r[2]["examples"][0].update(answer_type="qa")),
            ("context", lambda d, r, m: r[0]["examples"][0].update(context_sha256="bad")),
            ("question", lambda d, r, m: r[0]["examples"][0].update(question="different")),
            ("order", lambda d, r, m: r[2]["examples"].reverse()),
            ("partial", lambda d, r, m: r[0]["examples"].pop()),
            ("hash", lambda d, r, m: m.update(dataset_sha256="bad")),
            ("profile", lambda d, r, m: m["profile"].update(GROQ_MODEL_NAME="other-model")),
            ("shared", lambda d, r, m: r[1]["run_config"].update(model="other-model")),
            ("unfrozen", lambda d, r, m: m["scoring_policy"].update(frozen_before_inference=False)),
            ("version", lambda d, r, m: m["scoring_policy"].update(primary="new-scorer")),
            ("scorer_source", lambda d, r, m: m["source_sha256"].update({"src/task_scoring.py": "bad"})),
        )
        for name, change in cases:
            with self.subTest(name=name):
                dataset, runs, manifest, sha = challenge_fixture()
                change(dataset, runs, manifest)
                with self.assertRaises(ValueError):
                    challenge.build_analysis(dataset, runs, manifest, sha)

    def test_accounting_preserves_proxy_deltas_and_unknowns_without_cost_or_f1(self):
        dataset, runs, manifest, sha = challenge_fixture()
        report, rows = challenge.build_analysis(dataset, runs, manifest, sha)
        combined = report["methods"]["combined"]
        self.assertEqual(combined["total_tokens"], 5*350)
        self.assertEqual(combined["logical_upstream_calls"], 5*3)
        self.assertEqual(combined["upstream_attempts"], 5*5)
        self.assertEqual(combined["retry_attempts"], 5*2)
        self.assertEqual(sum(report["by_family"][f]["combined"]["total_tokens"] for f in report["families"]), 1750)
        for row in rows:
            self.assertFalse(any("usd" in key or "cost" in key or "f1" in key for key in row))
        del runs[2]["examples"][0]["proxy_reported_prompt_tokens"]
        report, _ = challenge.build_analysis(dataset, runs, manifest, sha)
        self.assertIsNone(report["methods"]["combined"]["total_tokens"])

    def test_shared_rlm_limits_must_match_the_frozen_profile(self):
        for key in ("rlm_max_iterations", "rlm_max_depth", "rlm_max_concurrent_subcalls"):
            for actual in (4, None, True):
                with self.subTest(key=key, actual=actual):
                    dataset, runs, manifest, sha = challenge_fixture()
                    manifest["profile"][key.upper()] = "6"
                    for run in (runs[0], runs[2]):
                        run["run_config"][key] = actual
                    with self.assertRaisesRegex(ValueError, "declared profile"):
                        challenge.build_analysis(dataset, runs, manifest, sha)
        dataset, runs, manifest, sha = challenge_fixture()
        manifest["profile"]["RLM_MAX_DEPTH"] = "2"
        for run in (runs[0], runs[2]):
            run["run_config"]["rlm_max_depth"] = 2
        challenge.build_analysis(dataset, runs, manifest, sha)

    def test_aggregation_version_must_match_between_population_routes(self):
        dataset, runs, manifest, sha = challenge_fixture()
        runs[2]["run_config"]["aggregation_method_version"] = "evidence-review-v2"
        with self.assertRaisesRegex(ValueError, "aggregation method versions differ"):
            challenge.build_analysis(dataset, runs, manifest, sha)
        runs[1]["run_config"]["aggregation_method_version"] = "evidence-review-v2"
        challenge.build_analysis(dataset, runs, manifest, sha)

    def test_invalid_direct_measurements_stay_unknown_and_impossible_counts_fail(self):
        for value in (-1, float("nan"), float("inf"), True):
            with self.subTest(value=value):
                dataset, runs, manifest, sha = challenge_fixture()
                runs[0]["examples"][0]["direct_inference"]["prompt_tokens"] = value
                report, rows = challenge.build_analysis(dataset, runs, manifest, sha)
                self.assertIsNone(rows[0]["prompt_tokens"])
                self.assertIsNone(report["methods"]["baseline_rlm"]["prompt_tokens"])
                self.assertIsNone(report["methods"]["baseline_rlm"]["total_tokens"])
        dataset, runs, manifest, sha = challenge_fixture()
        runs[0]["examples"][0]["direct_inference"]["physical_attempts"] = 0
        with self.assertRaisesRegex(ValueError, "Physical attempts below logical calls"):
            challenge.build_analysis(dataset, runs, manifest, sha)

    def test_cli_exports_four_pngs_and_complete_tables_without_secrets(self):
        dataset, runs, manifest, sha = challenge_fixture()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data_path = root / "dataset.json"
            data_path.write_text(json.dumps(dataset), encoding="utf-8")
            self.assertEqual(hashlib.sha256(data_path.read_bytes()).hexdigest(), sha)
            manifest["runs"] = {}
            for run in runs:
                path = root / (run["condition"] + ".json")
                path.write_text(json.dumps(run), encoding="utf-8")
                manifest["runs"][run["condition"]] = str(path)
            manifest["profile"]["GROQ_API_KEY"] = "must-not-export"
            manifest_path = root / "run_manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            output = root / "analysis"
            challenge.main(["--dataset", str(data_path), "--run-manifest", str(manifest_path),
                            "--output-dir", str(output)])
            figures = list(output.glob("*.png"))
            self.assertEqual(len(figures), 4)
            self.assertTrue(all(path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" for path in figures))
            saved = (output / "summary.json").read_text(encoding="utf-8")
            self.assertNotIn("must-not-export", saved)
            self.assertNotIn('"estimated_usd"', saved)
            self.assertNotIn('"token_f1"', saved)
            self.assertEqual(len((output / "per_item.csv").read_text().splitlines()), 16)
            self.assertEqual(len((output / "method_summary.csv").read_text().splitlines()), 4)
            self.assertIn("task-specific-exact-v1", (output / "analysis.md").read_text())


if __name__ == "__main__":
    unittest.main()
