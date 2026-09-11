import random
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from src import config
from src.nim_client import Message, NIMClient
from src.prompts import build_aggregation_prompt
from src.scoring import extract_answer_for_voting


class AggregationTrace:
    def __init__(self, initial_candidates: list[str], rounds: list[list[str]]) -> None:
        self.initial_candidates = initial_candidates
        self.rounds = rounds


class RSAAggregator:
    def __init__(
        self,
        client: Optional[NIMClient] = None,
        population_size: int = config.POPULATION_SIZE,
        aggregation_k: int = config.AGGREGATION_K,
        num_rounds: int = config.NUM_ROUNDS,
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
        if max_workers < 1:
            raise ValueError("NIM_MAX_CONCURRENCY must be at least 1.")

        self.client = client or NIMClient()
        self.population_size = population_size
        self.aggregation_k = aggregation_k
        self.num_rounds = num_rounds
        self.max_workers = max_workers
        self.temperature = temperature
        self._rng = random.Random(seed)

    def aggregate(self, messages: Sequence[Message]) -> str:
        answer, _ = self.aggregate_with_trace(messages)
        return answer

    def aggregate_with_trace(
        self,
        messages: Sequence[Message],
        on_call_complete: Optional[Callable[[], None]] = None,
    ) -> tuple[str, AggregationTrace]:
        initial_candidates = self._generate_population(messages, on_call_complete)
        population = initial_candidates
        rounds: list[list[str]] = []

        for _ in range(self.num_rounds):
            population = self._aggregate_round(messages, population, on_call_complete)
            rounds.append(population)

        trace = AggregationTrace(initial_candidates, rounds)
        return self._select_final_answer(population), trace

    def _generate_population(
        self,
        messages: Sequence[Message],
        on_call_complete: Optional[Callable[[], None]] = None,
    ) -> list[str]:
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = [
                executor.submit(self.client.chat_completion, messages, self.temperature)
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
    ) -> list[str]:
        original_prompt = self._prompt_text(messages)
        grouped_candidates = [
            self._sample_candidates(population)
            for _ in range(self.population_size)
        ]

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = [
                executor.submit(self._aggregate_group, original_prompt, candidates)
                for candidates in grouped_candidates
            ]
            results = []
            for future in futures:
                results.append(future.result())
                if on_call_complete:
                    on_call_complete()
            return results

    def _aggregate_group(self, original_prompt: str, candidates: Sequence[str]) -> str:
        prompt = build_aggregation_prompt(original_prompt, candidates)
        messages = [{"role": "user", "content": prompt}]
        return self.client.chat_completion(messages, self.temperature)

    def _sample_candidates(self, population: Sequence[str]) -> list[str]:
        return self._rng.sample(list(population), self.aggregation_k)

    def _prompt_text(self, messages: Sequence[Message]) -> str:
        return "\n".join(
            message["content"]
            for message in messages
            if message.get("role") in {"system", "user"} and message.get("content")
        )

    def _select_final_answer(self, population: Sequence[str]) -> str:
        if not population:
            raise ValueError("Cannot select from an empty population.")

        # Vote on each candidate's EXTRACTED answer, not its raw text. Full
        # free-form solutions are almost never textually identical even when
        # they agree on the same final answer, so voting on raw text finds a
        # real majority essentially never and silently falls back to "shortest
        # candidate wins" -- which has no relationship to correctness, and can
        # actively pick a wrong (or truncated/garbled) candidate over several
        # correct ones. Confirmed in practice: a real run had 3+ candidates
        # agree on the correct answer while the final pick was a truncated,
        # wrong one, because none of the full texts matched each other exactly.
        extracted = [
            self._normalize_answer(extract_answer_for_voting(candidate))
            for candidate in population
        ]
        best_extracted = Counter(extracted).most_common(1)[0][0]
        tied_candidates = [
            candidate
            for candidate, extracted_answer in zip(population, extracted)
            if extracted_answer == best_extracted
        ]
        return min(tied_candidates, key=len)

    def _normalize_answer(self, answer: str) -> str:
        return " ".join(answer.lower().strip().split())
