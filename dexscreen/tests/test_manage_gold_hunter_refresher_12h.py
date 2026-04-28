import importlib.util
import signal
import subprocess
from pathlib import Path


def load_manager_module():
    path = Path("dexscreen/output/manage_gold_hunter_refresher_12h.py")
    spec = importlib.util.spec_from_file_location("manage_gold_hunter_refresher_12h", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_start_refresher_launches_detached_process_with_project_pythonpath(tmp_path, monkeypatch) -> None:
    manager = load_manager_module()
    live_state_path = tmp_path / "live_state.json"
    db_path = tmp_path / "dexscreen.db"
    output_dir = tmp_path / "gold_hunter"
    pid_path = tmp_path / "gold_hunter_refresher_12h.pid"
    pid_tmp_path = tmp_path / "gold_hunter_refresher_12h.pid.tmp"
    log_path = tmp_path / "gold_hunter_refresher_12h.log"
    monkeypatch.setattr(manager, "LIVE_STATE_PATH", live_state_path, raising=False)
    monkeypatch.setattr(manager, "DB_PATH", db_path, raising=False)
    monkeypatch.setattr(manager, "GOLD_HUNTER_OUTPUT_DIR", output_dir, raising=False)
    monkeypatch.setattr(manager, "PID_PATH", pid_path, raising=False)
    monkeypatch.setattr(manager, "PID_TMP_PATH", pid_tmp_path, raising=False)
    monkeypatch.setattr(manager, "LOG_PATH", log_path, raising=False)
    monkeypatch.setattr(manager, "pid_alive", lambda _pid: False)
    checks = iter([False, True])
    monkeypatch.setattr(manager, "artifacts_ready", lambda _output_dir: next(checks))
    monkeypatch.setattr(manager.time, "sleep", lambda _seconds: None)

    captured: dict[str, object] = {}

    class FakePopen:
        def __init__(self, args, **kwargs) -> None:
            captured["args"] = args
            captured["kwargs"] = kwargs
            self.pid = 7654

        def poll(self):
            return None

    monkeypatch.setattr(manager.subprocess, "Popen", FakePopen)

    pid = manager.start_refresher(
        interval_sec=60,
        duration_sec=43_200,
        wait_timeout_sec=1.0,
    )

    assert pid == 7654
    assert captured["args"] == [
        manager.sys.executable,
        "-m",
        "dexscreen.gold_hunter",
        "--live-state",
        str(live_state_path),
        "--db",
        str(db_path),
        "--output-dir",
        str(output_dir),
        "--interval-sec",
        "60",
        "--duration-sec",
        "43200",
    ]
    kwargs = captured["kwargs"]
    assert kwargs["start_new_session"] is True
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert kwargs["stderr"] is subprocess.STDOUT
    assert Path(kwargs["cwd"]) == manager.PROJECT_ROOT
    env = kwargs["env"]
    assert str(manager.PROJECT_ROOT) in env["PYTHONPATH"]
    assert pid_path.read_text().strip() == "7654"
    assert "7654" in pid_tmp_path.read_text()


def test_stop_refresher_terminates_running_pid_and_clears_pid_files(tmp_path, monkeypatch) -> None:
    manager = load_manager_module()
    pid_path = tmp_path / "gold_hunter_refresher_12h.pid"
    pid_tmp_path = tmp_path / "gold_hunter_refresher_12h.pid.tmp"
    pid_path.write_text("7654\n", encoding="utf-8")
    pid_tmp_path.write_text("7654 python -m dexscreen.gold_hunter\n", encoding="utf-8")
    monkeypatch.setattr(manager, "PID_PATH", pid_path, raising=False)
    monkeypatch.setattr(manager, "PID_TMP_PATH", pid_tmp_path, raising=False)
    alive = iter([True, False])
    monkeypatch.setattr(manager, "pid_alive", lambda _pid: next(alive))
    monkeypatch.setattr(manager.time, "sleep", lambda _seconds: None)
    calls: list[tuple[int, int]] = []
    monkeypatch.setattr(manager.os, "kill", lambda pid, sig: calls.append((pid, sig)))

    stopped = manager.stop_refresher(wait_timeout_sec=1.0)

    assert stopped is True
    assert calls == [(7654, signal.SIGTERM)]
    assert not pid_path.exists()
    assert not pid_tmp_path.exists()
