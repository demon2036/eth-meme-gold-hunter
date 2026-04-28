from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

SourceTask = tuple[Callable[[], Any], Any]


def _run_source(name: str, fetch: Callable[[], Any]) -> tuple[str, Any, float, str]:
    started = time.perf_counter()
    try:
        return name, fetch(), round(time.perf_counter() - started, 3), ""
    except Exception as exc:
        return name, None, round(time.perf_counter() - started, 3), str(exc)


def run_timed_source_fetches(
    sources: Mapping[str, SourceTask],
    *,
    max_workers: int | None = None,
) -> tuple[dict[str, Any], list[str], dict[str, float]]:
    if not sources:
        return {}, [], {}
    worker_count = max(1, min(len(sources), int(max_workers or len(sources))))
    results: dict[str, Any] = {}
    warnings: list[str] = []
    timings: dict[str, float] = {}
    with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="dexscreen-source") as executor:
        futures = {
            executor.submit(_run_source, name, fetch): (name, fallback)
            for name, (fetch, fallback) in sources.items()
        }
        for future in as_completed(futures):
            expected_name, fallback = futures[future]
            name, result, elapsed, error = future.result()
            timings[name] = elapsed
            if error:
                warnings.append(f"{name}: {error}")
                results[name] = fallback
            else:
                results[name] = result
            if name != expected_name:
                warnings.append(f"{expected_name}: returned unexpected source {name}")
    return results, warnings, timings
