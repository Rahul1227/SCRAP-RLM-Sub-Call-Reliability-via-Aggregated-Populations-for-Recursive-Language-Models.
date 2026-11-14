import random
import re
import threading
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Optional

from src import config
from src.nim_client import Message, NIMClient
from src.prompts import build_aggregation_prompt
from src.scoring import clean_extracted_text, extract_labeled_answer

AGGREGATION_METHOD_VERSION = "evidence-consensus-v2"


class AggregationTrace:
    def __init__(
        self,
        initial_candidates: list[str],
        rounds: list[list[str]],
        selection_source: str,
        completions: Optional[list[dict]] = None,
    ) -> None:
        self.initial_candidates = initial_candidates
        self.rounds = rounds
        self.selection_source = selection_source
        self.method_version = AGGREGATION_METHOD_VERSION
        self.completions = completions or []


class RSAAggregator:
    def __init__(
        self,
        client: Optional[NIMClient] = None,
        population_size: int = config.POPULATION_SIZE,
        aggregation_k: int = config.AGGREGATION_K,
        num_rounds: int = config.NUM_ROUNDS,
        outputs_per_round: int = config.AGGREGATION_OUTPUTS_PER_ROUND,
        max_workers: int = config.NIM_MAX_CONCURRENCY,
        temperature: float = config.AGGREGATION_TEMPERATURE,
        seed: int = config.AGGREGATION_SEED,
    ) -> None:
        if population_size < 1:
            raise ValueError("POPULATION_SIZE must be at least 1.")
        if aggregation_k < 1:
            raise ValueError("AGGREGATION_K must be at least 1.")
        if aggregation_k > population_size:
            raise ValueError("AGGREGATION_K cannot exceed POPULATION_SIZE.")
        if num_rounds < 0:
            raise ValueError("NUM_ROUNDS must be non-negative.")
        if outputs_per_round < 1:
            raise ValueError("AGGREGATION_OUTPUTS_PER_ROUND must be at least 1.")
        if num_rounds > 1 and outputs_per_round < aggregation_k:
            raise ValueError(
                "For multiple aggregation rounds, AGGREGATION_OUTPUTS_PER_ROUND "
                "must be at least AGGREGATION_K."
            )
        if max_workers < 1:
            raise ValueError("NIM_MAX_CONCURRENCY must be at least 1.")

        self.client = client or NIMClient()
        self.population_size = population_size
        self.aggregation_k = aggregation_k
        self.num_rounds = num_rounds
        self.outputs_per_round = outputs_per_round
        self.max_workers = max_workers
        self.temperature = temperature
        self._rng = random.Random(seed)
        self._metadata_lock = threading.Lock()

    def aggregate(self, messages: Sequence[Message]) -> str:
        answer, _ = self.aggregate_with_trace(messages)
        return answer

    def aggregate_with_trace(
        self,
        messages: Sequence[Message],
        on_call_complete: Optional[Callable[[], None]] = None,
    ) -> tuple[str, AggregationTrace]:
        completions: list[dict] = []
        try:
            initial_candidates = self._generate_population(messages, on_call_complete, completions)
            population = initial_candidates
            rounds: list[list[str]] = []

            for round_index in range(self.num_rounds):
                population = self._aggregate_round(
                    messages, population, on_call_complete,
                    final_round=round_index == self.num_rounds - 1,
                    completions=completions,
                )
                rounds.append(population)
        except Exception as exc:
            exc.aggregation_completions = completions
            raise

        final_answer = self._select_final_answer(population)
        initial_answer, initial_votes = self._majority_answer(initial_candidates)
        final_key = self._answer_key(final_answer)
        initial_key = self._answer_key(initial_answer)

        # A single budgeted synthesis can occasionally invent a new answer
        # despite an independent initial majority. Preserve that majority when
        # the synthesis disagrees; this uses no ground truth and applies to
        # every task, not only the observed failures.
        if (
            initial_votes >= config.CONSENSUS_GUARD_MIN_VOTES
            and initial_votes > len(initial_candidates) / 2
            and final_key != initial_key
        ):
            trace = AggregationTrace(initial_candidates, rounds, "initial_majority_guard", completions)
            return initial_answer, trace

        trace = AggregationTrace(initial_candidates, rounds, "aggregated_population", completions)
        return final_answer, trace

    def _generate_population(
        self,
        messages: Sequence[Message],
        on_call_complete: Optional[Callable[[], None]] = None,
        completions: Optional[list[dict]] = None,
    ) -> list[str]:
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = [
                executor.submit(self._complete, messages, completions)
                for _ in range(self.population_size)
            ]
            results = []
            for future in futures:
                results.append(future.result())
                if on_call_complete:
                    on_call_complete()
            return results

    def _aggregate_round(
        self,
        messages: Sequence[Message],
        population: Sequence[str],
        on_call_complete: Optional[Callable[[], None]] = None,
        final_round: bool = False,
        completions: Optional[list[dict]] = None,
    ) -> list[str]:
        # Include every available candidate in the last, single synthesis so
        # random sampling cannot discard the only evidence for a correction.
        grouped_candidates = [
            list(population)
            if final_round and self.outputs_per_round == 1
            else self._sample_candidates(population)
            for _ in range(self.outputs_per_round)
        ]

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = [
                executor.submit(self._aggregate_group, messages, candidates, completions)
                for candidates in grouped_candidates
            ]
            results = []
            for future in futures:
                results.append(future.result())
                if on_call_complete:
                    on_call_complete()
            return results

    def _aggregate_group(
        self, messages: Sequence[Message], candidates: Sequence[str],
        completions: Optional[list[dict]] = None,
    ) -> str:
        prompt = build_aggregation_prompt(
            "Use the original request and evidence in the preceding conversation.", candidates
        )
        # Preserve system instructions and assistant history without duplicating
        # a potentially long context inside the synthesis prompt.
        synthesis_messages = [dict(message) for message in messages]
        synthesis_messages.append({"role": "user", "content": prompt})
        return self._complete(synthesis_messages, completions)

    def _complete(self, messages: Sequence[Message], completions: Optional[list[dict]]) -> str:
        success = False
        try:
            answer = self.client.chat_completion(messages, self.temperature)
            success = True
            return answer
        finally:
            if completions is not None:
                metadata = getattr(self.client, "last_completion_metadata", {})
                entry = {**metadata, "success": success, "metadata_available": bool(metadata)}
                with self._metadata_lock:
                    completions.append(entry)

    def _sample_candidates(self, population: Sequence[str]) -> list[str]:
        return self._rng.sample(list(population), self.aggregation_k)

    def _select_final_answer(self, population: Sequence[str]) -> str:
        answer, _ = self._majority_answer(population)
        return answer

    def _majority_answer(self, population: Sequence[str]) -> tuple[str, int]:
        if not population:
            raise ValueError("Cannot select from an empty population.")

        extracted = [self._answer_key(candidate) for candidate in population]
        if not any(extracted):
            raise ValueError("Cannot select from a population without usable answers.")
        # Exclude empty outputs so they cannot form an apparent consensus.
        extracted_counts = Counter(key for key in extracted if key)
        best_extracted = extracted_counts.most_common(1)[0][0]
        tied_candidates = [
            candidate
            for candidate, extracted_answer in zip(population, extracted)
            if extracted_answer == best_extracted
        ]
        return min(tied_candidates, key=len), len(tied_candidates)

    def _answer_key(self, answer: str) -> str:
        # Keep dates, units, percentages and entity names intact: taking the
        # last number falsely makes "August 1944" and "July 1944" agree.
        boxed = re.findall(r"\\boxed\{([^{}]+)\}", answer)
        extracted = boxed[-1].strip() if boxed else extract_labeled_answer(answer)
        return self._normalize_answer(extracted if extracted else answer)

    def _normalize_answer(self, answer: str) -> str:
        cleaned = clean_extracted_text(answer).strip("\"'").strip()
        cleaned = " ".join(cleaned.casefold().split()).rstrip(".")
        if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", cleaned):
            numeric = format(Decimal(cleaned), "f")
            if "." in numeric:
                numeric = numeric.rstrip("0").rstrip(".")
            return "0" if Decimal(cleaned) == 0 else numeric
        return re.sub(r"^(?:a|an|the)\s+", "", cleaned)
