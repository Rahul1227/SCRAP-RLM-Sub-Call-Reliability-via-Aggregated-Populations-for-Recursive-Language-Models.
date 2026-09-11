"""Shared progress-printing helper for long-running experiment scripts."""

import time


class ProgressCounter:
    """Prints a single updating line so a slow run doesn't look frozen."""

    def __init__(self, total: int, label: str = "calls") -> None:
        self.total = total
        self.label = label
        self.done = 0
        self.started = time.monotonic()

    def tick(self) -> None:
        self.done += 1
        elapsed = time.monotonic() - self.started
        print(f"\r  {self.done}/{self.total} {self.label} done ({elapsed:.1f}s)", end="", flush=True)

    def finish(self) -> None:
        print()
