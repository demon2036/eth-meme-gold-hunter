import threading

from dexscreen.live_monitor_sources import run_timed_source_fetches


def test_run_timed_source_fetches_runs_independent_sources_concurrently() -> None:
    barrier = threading.Barrier(4)

    def source(name: str) -> dict[str, str]:
        barrier.wait(timeout=1.0)
        return {"name": name}

    results, warnings, timings = run_timed_source_fetches(
        {
            "promo": (lambda: source("promo"), {}),
            "ignition": (lambda: source("ignition"), {}),
            "board_rankings": (lambda: source("board_rankings"), {}),
            "movers": (lambda: source("movers"), {}),
        }
    )

    assert warnings == []
    assert {key: value["name"] for key, value in results.items()} == {
        "promo": "promo",
        "ignition": "ignition",
        "board_rankings": "board_rankings",
        "movers": "movers",
    }
    assert set(timings) == {"promo", "ignition", "board_rankings", "movers"}
