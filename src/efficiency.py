"""Offline resource accounting for validated matched runs.

These are recorded resources, not invoices. Direct RLM client retries and failed
trajectory usage were not retained in historical runs. Proxy usage is included
in client usage already; replacing proxy call counts must not add its tokens.
"""

import math
from statistics import mean


RESOURCE_NOTE = (
    "Recorded usage only; historical direct RLM retries and failed trajectory usage may be absent. "
    "Recorded upstream attempts include direct successful client calls plus aggregation attempts; "
    "they are lower bounds when direct retry telemetry is absent. Proxy tokens are never counted twice. "
    "Latency sums item wall times, including pacing and retries; it is not total experiment wall time. "
    "Estimated USD applies supplied uniform rates to retained token usage, not a provider invoice. "
    "Unknown and incomplete totals are null, not zero."
)


def _number(value):
    return (float(value) if isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0 else None)


def _sum(values):
    if not values or any(value is None for value in values):
        return None
    total = sum(values)
    return total if math.isfinite(total) else None


def _ratio(numerator, denominator):
    return numerator / denominator if numerator is not None and denominator else None


def _quantile(values, fraction):
    """Linear interpolation at (n-1)*q, including endpoints."""
    values = sorted(values)
    position = (len(values) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def _usage(usage):
    models = (usage or {}).get("model_usage_summaries")
    if not isinstance(models, dict) or not models:
        return dict(prompt=None, completion=None, client=None, direct=None, proxy=None)
    if not all(isinstance(stats, dict) for stats in models.values()):
        return dict(prompt=None, completion=None, client=None, direct=None, proxy=None)
    calls = [_number(stats.get("total_calls")) for stats in models.values()]
    proxy = [_number(stats.get("total_calls")) for name, stats in models.items() if "via-aggregator" in name]
    direct = [_number(stats.get("total_calls")) for name, stats in models.items() if "via-aggregator" not in name]
    return {
        "prompt": _sum([_number(stats.get("total_input_tokens")) for stats in models.values()]),
        "completion": _sum([_number(stats.get("total_output_tokens")) for stats in models.values()]),
        "client": _sum(calls), "direct": _sum(direct) if direct else 0,
        "proxy": _sum(proxy) if proxy else 0,
    }


def _calls(run, usage):
    condition = run["condition"]
    if condition == "combined":
        proxy = run.get("summary", {}).get("proxy") or {}
        logical = _number(proxy.get("logical_calls_including_failed"))
        physical = _number(proxy.get("physical_attempts"))
        direct = usage["direct"]
        # upstream_calls historically counts successful calls; never substitute
        # it for attempts or logical calls including failed work.
        retry = physical - logical if physical is not None and logical is not None else None
        if retry is not None and retry < 0:
            raise ValueError("Proxy physical attempts cannot be below logical calls.")
        return (_sum([direct, logical]), _sum([direct, physical]), retry,
                "aggregation_proxy_only; direct retries unavailable")
    if condition == "baseline_rsa_long_context":
        examples = run.get("examples", [])
        complete = all(isinstance(row.get("completions"), list) and row["completions"] for row in examples)
        if not complete or not examples:
            return usage["client"], None, None, "aggregation telemetry missing"
        completions = [completion for row in examples for completion in row["completions"]]
        physical = _sum([_number(completion.get("physical_attempts")) for completion in completions])
        logical = len(completions)
        retry = physical - logical if physical is not None else None
        if retry is not None and retry < 0:
            raise ValueError("Aggregation physical attempts cannot be below logical calls.")
        return logical, physical, retry, "all retained aggregation completions"
    return usage["client"], usage["client"], None, "direct retry telemetry unavailable"


def build_efficiency_report(runs, scored_rows, *, input_usd_per_million=None,
                            output_usd_per_million=None):
    """Join validated, rescored analyzer rows to raw usage without rescoring.

    Rates must both be supplied or both omitted. They are an explicit uniform
    pricing scenario, appropriate only if all retained usage uses those rates.
    Missing per-item latency makes its full-run aggregates unknown. Available
    latency count is retained to expose that incompleteness.
    """
    rates = (input_usd_per_million, output_usd_per_million)
    if any(rate is not None for rate in rates):
        if any(_number(rate) is None for rate in rates):
            raise ValueError("Supply both finite nonnegative input/output USD rates per million tokens.")
    if not runs or len({run["condition"] for run in runs}) != len(runs):
        raise ValueError("Runs must have unique conditions and contain at least one run.")
    methods = {}
    row_maps = {}
    for run in runs:
        condition = run["condition"]
        raw_ids = [row["id"] for row in run.get("examples", [])]
        rows = [row for row in scored_rows if row["condition"] == condition]
        if (not raw_ids or len(set(raw_ids)) != len(raw_ids)
                or len(rows) != len(raw_ids) or {row["id"] for row in rows} != set(raw_ids)):
            raise ValueError("Scored rows must match every unique run item exactly once.")
        if any(not isinstance(row.get("strict_correct"), bool) for row in rows):
            raise ValueError("Scored rows require boolean strict_correct.")
        row_maps[condition] = {row["id"]: row for row in rows}
        count = len(rows)
        correct = sum(row["strict_correct"] for row in rows)
        latency = [_number(row.get("elapsed_seconds")) for row in rows]
        known_latency = [value for value in latency if value is not None]
        full_latency = len(known_latency) == count
        total_seconds = _sum(latency)
        usage = _usage(run.get("summary", {}).get("tokens"))
        logical, attempts, retries, retry_scope = _calls(run, usage)
        tokens = _sum([usage["prompt"], usage["completion"]])
        cost = None
        if input_usd_per_million is not None and tokens is not None:
            cost = (usage["prompt"] * input_usd_per_million
                    + usage["completion"] * output_usd_per_million) / 1_000_000
        methods[condition] = {
            "num_examples": count, "correct": correct, "strict_exact_match": correct / count,
            "latency_available_items": len(known_latency), "total_item_seconds": total_seconds,
            "mean_elapsed_seconds": _ratio(total_seconds, count),
            "p50_elapsed_seconds": _quantile(known_latency, .5) if full_latency else None,
            "p95_elapsed_seconds": _quantile(known_latency, .95) if full_latency else None,
            "recorded_prompt_tokens": usage["prompt"], "recorded_completion_tokens": usage["completion"],
            "recorded_total_tokens": tokens, "recorded_client_calls": usage["client"],
            "recorded_logical_upstream_calls": logical, "recorded_upstream_attempts": attempts,
            "recorded_retry_attempts": retries, "retry_accounting_scope": retry_scope,
            "estimated_recorded_usd": cost,
            "seconds_per_correct": _ratio(total_seconds, correct),
            "tokens_per_correct": _ratio(tokens, correct),
            "upstream_attempts_per_correct": _ratio(attempts, correct),
            "estimated_usd_per_correct": _ratio(cost, correct),
            "correct_per_1000_recorded_tokens": _ratio(correct * 1000, tokens),
        }
    paired = {}
    if "combined" in methods:
        combined = methods["combined"]
        for baseline, other in methods.items():
            if baseline == "combined":
                continue
            a, b = row_maps["combined"], row_maps[baseline]
            if set(a) != set(b):
                raise ValueError("Paired efficiency requires identical item IDs across conditions.")
            differences = []
            for item_id in a:
                left, right = _number(a[item_id].get("elapsed_seconds")), _number(b[item_id].get("elapsed_seconds"))
                if left is not None and right is not None:
                    differences.append(left - right)
            extra = combined["correct"] - other["correct"]
            values = {"additional_correct": extra,
                      "accuracy_delta": combined["strict_exact_match"] - other["strict_exact_match"],
                      "latency_paired_items": len(differences),
                      "mean_paired_latency_delta_seconds": mean(differences) if len(differences) == len(a) else None,
                      "incremental_resource_interpretation": "Resource difference divided by additional correct answers; null when gain <= 0."}
            for field in ("total_item_seconds", "recorded_total_tokens", "recorded_upstream_attempts", "estimated_recorded_usd"):
                left, right = combined[field], other[field]
                delta = left - right if left is not None and right is not None else None
                values[field + "_delta"] = delta
                values[field + "_per_additional_correct"] = _ratio(delta, extra) if extra > 0 else None
                values[field + "_ratio"] = _ratio(left, right)
            paired["combined_vs_" + baseline] = values
    pareto = {}
    for resource in ("total_item_seconds", "recorded_total_tokens", "recorded_upstream_attempts", "estimated_recorded_usd"):
        # Unknown resources cannot establish either dominance or nondominance.
        if any(method[resource] is None for method in methods.values()):
            pareto[resource] = None
            continue
        pareto[resource] = [name for name, method in methods.items() if not any(
            other["strict_exact_match"] >= method["strict_exact_match"] and other[resource] <= method[resource]
            and (other["strict_exact_match"] > method["strict_exact_match"] or other[resource] < method[resource])
            for other_name, other in methods.items() if other_name != name)]
    return {"schema_version": "recorded-efficiency-v1", "coverage_note": RESOURCE_NOTE,
            "quantile_definition": "linear interpolation at (n-1)*q",
            "pricing": {"input_usd_per_million": input_usd_per_million,
                        "output_usd_per_million": output_usd_per_million,
                        "status": "explicit_uniform_rate_scenario" if input_usd_per_million is not None else "unknown_rates_not_supplied"},
            "methods": methods, "paired_combined_deltas": paired,
            "quality_resource_pareto_methods": pareto}
