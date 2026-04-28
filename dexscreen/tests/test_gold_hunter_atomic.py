import threading
from pathlib import Path

from dexscreen.gold_hunter import _atomic_write


def test_atomic_write_uses_isolated_temp_files_for_concurrent_writers(monkeypatch, tmp_path) -> None:
    target = tmp_path / "metrics.json"
    barrier = threading.Barrier(2)
    original_write_text = Path.write_text

    def synchronized_tmp_write(path: Path, *args, **kwargs):
        result = original_write_text(path, *args, **kwargs)
        if path.name == f".{target.name}.tmp" or path.name.startswith(f".{target.name}."):
            barrier.wait(timeout=5)
        return result

    monkeypatch.setattr(Path, "write_text", synchronized_tmp_write)
    errors: list[BaseException] = []

    def write_payload(text: str) -> None:
        try:
            _atomic_write(target, text)
        except BaseException as exc:  # noqa: BLE001 - preserve thread failure for assertion
            errors.append(exc)

    threads = [
        threading.Thread(target=write_payload, args=("one\n",)),
        threading.Thread(target=write_payload, args=("two\n",)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert [thread.is_alive() for thread in threads] == [False, False]
    assert errors == []
    assert target.read_text(encoding="utf-8") in {"one\n", "two\n"}
    assert list(tmp_path.glob(f".{target.name}*.tmp")) == []
