from __future__ import annotations

import importlib.util
import signal
import subprocess
from pathlib import Path


def load_manager_module():
    path = Path(__file__).resolve().parents[1] / "output" / "manage_live_coverage_observer_12h.py"
    spec = importlib.util.spec_from_file_location("manage_live_coverage_observer_12h", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_start_observer_launches_detached_process_with_runtime_overrides(tmp_path, monkeypatch) -> None:
    manager = load_manager_module()
    script_path = tmp_path / "live_coverage_observer_12h.py"
    output_path = tmp_path / "live_coverage_observer_12h.jsonl"
    pid_path = tmp_path / "live_coverage_observer_12h.pid"
    pid_tmp_path = tmp_path / "live_coverage_observer_12h.pid.tmp"
    log_path = tmp_path / "live_coverage_observer_12h.log"
    monkeypatch.setattr(manager, "SCRIPT_PATH", script_path, raising=False)
    monkeypatch.setattr(manager, "OUT_PATH", output_path, raising=False)
    monkeypatch.setattr(manager, "PID_PATH", pid_path, raising=False)
    monkeypatch.setattr(manager, "PID_TMP_PATH", pid_tmp_path, raising=False)
    monkeypatch.setattr(manager, "LOG_PATH", log_path, raising=False)
    monkeypatch.setattr(manager, "pid_alive", lambda _pid: False)
    checks = iter([False, True])
    monkeypatch.setattr(manager, "observer_ready", lambda _path: next(checks))
    monkeypatch.setattr(manager.time, "sleep", lambda _seconds: None)

    captured: dict[str, object] = {}

    class FakePopen:
        def __init__(self, args, **kwargs) -> None:
            captured["args"] = args
            captured["kwargs"] = kwargs
            self.pid = 8765

        def poll(self):
            return None

    monkeypatch.setattr(manager.subprocess, "Popen", FakePopen)

    pid = manager.start_observer(
        url="http://127.0.0.1:28083/api/live",
        duration_sec=7_200,
        wait_timeout_sec=1.0,
    )

    assert pid == 8765
    assert captured["args"] == [manager.sys.executable, str(script_path)]
    kwargs = captured["kwargs"]
    assert kwargs["start_new_session"] is True
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert kwargs["stderr"] is subprocess.STDOUT
    assert Path(kwargs["cwd"]) == manager.PROJECT_ROOT
    env = kwargs["env"]
    assert env["DEXSCREEN_LIVE_API_URL"] == "http://127.0.0.1:28083/api/live"
    assert env["DEXSCREEN_COVERAGE_OBSERVER_OUT_PATH"] == str(output_path)
    assert env["DEXSCREEN_RUNTIME_OUTPUT_ROOT"] == str(manager.OUTPUT_ROOT)
    assert env["DEXSCREEN_OBSERVER_DURATION_SEC"] == "7200"
    assert str(manager.PROJECT_ROOT) in env["PYTHONPATH"]
    assert pid_path.read_text().strip() == "8765"
    assert "8765" in pid_tmp_path.read_text()


def test_stop_observer_terminates_running_pid_and_clears_pid_files(tmp_path, monkeypatch) -> None:
    manager = load_manager_module()
    pid_path = tmp_path / "live_coverage_observer_12h.pid"
    pid_tmp_path = tmp_path / "live_coverage_observer_12h.pid.tmp"
    pid_path.write_text("8765\n", encoding="utf-8")
    pid_tmp_path.write_text("8765 python live_coverage_observer_12h.py\n", encoding="utf-8")
    monkeypatch.setattr(manager, "PID_PATH", pid_path, raising=False)
    monkeypatch.setattr(manager, "PID_TMP_PATH", pid_tmp_path, raising=False)
    alive = iter([True, False])
    monkeypatch.setattr(manager, "pid_alive", lambda _pid: next(alive))
    monkeypatch.setattr(manager.time, "sleep", lambda _seconds: None)
    calls: list[tuple[int, int]] = []
    monkeypatch.setattr(manager.os, "kill", lambda pid, sig: calls.append((pid, sig)))

    stopped = manager.stop_observer(wait_timeout_sec=1.0)

    assert stopped is True
    assert calls == [(8765, signal.SIGTERM)]
    assert not pid_path.exists()
    assert not pid_tmp_path.exists()


def test_pid_alive_requires_matching_observer_command(monkeypatch) -> None:
    manager = load_manager_module()
    monkeypatch.setattr(manager.os, "kill", lambda _pid, _sig: None)
    monkeypatch.setattr(manager, "SCRIPT_PATH", Path("/tmp/exp/live_coverage_observer_12h.py"), raising=False)
    monkeypatch.setattr(
        manager.subprocess,
        "check_output",
        lambda *_args, **_kwargs: "1234 /usr/bin/python /tmp/exp/live_coverage_observer_12h.py",
    )
    assert manager.pid_alive(1234) is True

    monkeypatch.setattr(
        manager.subprocess,
        "check_output",
        lambda *_args, **_kwargs: "1234 /bin/bash -c pgrep -af live_coverage_observer_12h.py",
    )
    assert manager.pid_alive(1234) is False
