import importlib.util
import signal
import subprocess
from pathlib import Path


def load_manager_module():
    path = Path(__file__).resolve().parents[1] / "output" / "manage_live_monitor_12h.py"
    spec = importlib.util.spec_from_file_location("manage_live_monitor_12h", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_start_monitor_launches_detached_process_with_project_pythonpath(tmp_path, monkeypatch) -> None:
    manager = load_manager_module()
    config_path = tmp_path / "live_monitor_forward_config.json"
    config_path.write_text("{}", encoding="utf-8")
    pid_path = tmp_path / "live_monitor_12h.pid"
    pid_tmp_path = tmp_path / "live_monitor_12h.pid.tmp"
    log_path = tmp_path / "live_monitor_12h.log"
    monkeypatch.setattr(manager, "CONFIG_PATH", config_path, raising=False)
    monkeypatch.setattr(manager, "PID_PATH", pid_path, raising=False)
    monkeypatch.setattr(manager, "PID_TMP_PATH", pid_tmp_path, raising=False)
    monkeypatch.setattr(manager, "LOG_PATH", log_path, raising=False)
    monkeypatch.setattr(manager, "pid_alive", lambda _pid: False)
    checks = iter([False, True])
    monkeypatch.setattr(manager, "port_responding", lambda _host, _port, _timeout=0.5: next(checks))
    monkeypatch.setattr(manager.time, "sleep", lambda _seconds: None)

    captured: dict[str, object] = {}

    class FakePopen:
        def __init__(self, args, **kwargs) -> None:
            captured["args"] = args
            captured["kwargs"] = kwargs
            self.pid = 4321

        def poll(self):
            return None

    monkeypatch.setattr(manager.subprocess, "Popen", FakePopen)

    pid = manager.start_monitor(
        host="127.0.0.1",
        port=18089,
        scan_interval_sec=40,
        report_concurrency=2,
        adjudication_concurrency=3,
        auto_enqueue_limit=12,
        board_fast_refresh_interval_sec=10,
        wait_timeout_sec=1.0,
    )

    assert pid == 4321
    assert captured["args"] == [
        manager.sys.executable,
        "-m",
        "dexscreen.live_monitor",
        "--config",
        str(config_path),
        "--host",
        "127.0.0.1",
        "--port",
        "18089",
        "--scan-interval-sec",
        "40",
        "--report-concurrency",
        "2",
        "--adjudication-concurrency",
        "3",
        "--auto-enqueue-limit",
        "12",
    ]
    kwargs = captured["kwargs"]
    assert kwargs["start_new_session"] is True
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert kwargs["stderr"] is subprocess.STDOUT
    assert Path(kwargs["cwd"]) == manager.PROJECT_ROOT
    env = kwargs["env"]
    assert env["DEXSCREEN_BOARD_FAST_REFRESH_INTERVAL_SEC"] == "10"
    assert str(manager.PROJECT_ROOT) in env["PYTHONPATH"]
    assert pid_path.read_text().strip() == "4321"
    assert "4321" in pid_tmp_path.read_text()


def test_start_monitor_bootstraps_missing_forward_config_from_template(tmp_path, monkeypatch) -> None:
    manager = load_manager_module()
    package_root = tmp_path / "dexscreen"
    package_root.mkdir(parents=True, exist_ok=True)
    template_path = package_root / "config.example.json"
    template_path.write_text('{"rpc_url":"https://eth.drpc.org","db_path":"dexscreen/output/dexscreen.db"}', encoding="utf-8")
    output_root = package_root / "output"
    config_path = output_root / "live_monitor_forward_config.json"
    pid_path = output_root / "live_monitor_12h.pid"
    pid_tmp_path = output_root / "live_monitor_12h.pid.tmp"
    log_path = output_root / "live_monitor_12h.log"
    monkeypatch.setattr(manager, "PACKAGE_ROOT", package_root, raising=False)
    monkeypatch.setattr(manager, "PROJECT_ROOT", package_root.parent, raising=False)
    monkeypatch.setattr(manager, "OUTPUT_ROOT", output_root, raising=False)
    monkeypatch.setattr(manager, "CONFIG_TEMPLATE_PATH", template_path, raising=False)
    monkeypatch.setattr(manager, "CONFIG_PATH", config_path, raising=False)
    monkeypatch.setattr(manager, "PID_PATH", pid_path, raising=False)
    monkeypatch.setattr(manager, "PID_TMP_PATH", pid_tmp_path, raising=False)
    monkeypatch.setattr(manager, "LOG_PATH", log_path, raising=False)
    monkeypatch.setattr(manager, "pid_alive", lambda _pid: False)
    checks = iter([False, True])
    monkeypatch.setattr(manager, "port_responding", lambda _host, _port, _timeout=0.5: next(checks))
    monkeypatch.setattr(manager.time, "sleep", lambda _seconds: None)

    class FakePopen:
        def __init__(self, args, **kwargs) -> None:
            self.pid = 9876

        def poll(self):
            return None

    monkeypatch.setattr(manager.subprocess, "Popen", FakePopen)

    pid = manager.start_monitor(port=18089, wait_timeout_sec=1.0)

    assert pid == 9876
    assert config_path.read_text(encoding="utf-8") == template_path.read_text(encoding="utf-8")


def test_stop_monitor_terminates_running_pid_and_clears_pid_files(tmp_path, monkeypatch) -> None:
    manager = load_manager_module()
    pid_path = tmp_path / "live_monitor_12h.pid"
    pid_tmp_path = tmp_path / "live_monitor_12h.pid.tmp"
    pid_path.write_text("4321\n", encoding="utf-8")
    pid_tmp_path.write_text("4321 python -m dexscreen.live_monitor\n", encoding="utf-8")
    monkeypatch.setattr(manager, "PID_PATH", pid_path, raising=False)
    monkeypatch.setattr(manager, "PID_TMP_PATH", pid_tmp_path, raising=False)
    alive = iter([True, False])
    monkeypatch.setattr(manager, "pid_alive", lambda _pid: next(alive))
    monkeypatch.setattr(manager.time, "sleep", lambda _seconds: None)
    calls: list[tuple[int, int]] = []
    monkeypatch.setattr(manager.os, "kill", lambda pid, sig: calls.append((pid, sig)))

    stopped = manager.stop_monitor(wait_timeout_sec=1.0)

    assert stopped is True
    assert calls == [(4321, signal.SIGTERM)]
    assert not pid_path.exists()
    assert not pid_tmp_path.exists()


def test_pid_alive_requires_matching_live_monitor_command(monkeypatch) -> None:
    manager = load_manager_module()
    monkeypatch.setattr(manager.os, "kill", lambda _pid, _sig: None)
    monkeypatch.setattr(manager, "CONFIG_PATH", Path("/tmp/exp/live_monitor_forward_config.json"), raising=False)
    monkeypatch.setattr(
        manager.subprocess,
        "check_output",
        lambda *_args, **_kwargs: "1234 python -m dexscreen.live_monitor --config /tmp/exp/live_monitor_forward_config.json",
    )
    assert manager.pid_alive(1234) is True

    monkeypatch.setattr(
        manager.subprocess,
        "check_output",
        lambda *_args, **_kwargs: "1234 /bin/bash -c pgrep -af dexscreen.live_monitor",
    )
    assert manager.pid_alive(1234) is False


def test_start_monitor_relaunches_when_pid_file_points_to_unrelated_process(tmp_path, monkeypatch) -> None:
    manager = load_manager_module()
    config_path = tmp_path / "live_monitor_forward_config.json"
    config_path.write_text("{}", encoding="utf-8")
    pid_path = tmp_path / "live_monitor_12h.pid"
    pid_tmp_path = tmp_path / "live_monitor_12h.pid.tmp"
    log_path = tmp_path / "live_monitor_12h.log"
    pid_path.write_text("1234\n", encoding="utf-8")
    monkeypatch.setattr(manager, "CONFIG_PATH", config_path, raising=False)
    monkeypatch.setattr(manager, "PID_PATH", pid_path, raising=False)
    monkeypatch.setattr(manager, "PID_TMP_PATH", pid_tmp_path, raising=False)
    monkeypatch.setattr(manager, "LOG_PATH", log_path, raising=False)
    monkeypatch.setattr(manager.os, "kill", lambda _pid, _sig: None)
    monkeypatch.setattr(
        manager.subprocess,
        "check_output",
        lambda *_args, **_kwargs: "1234 /bin/bash -c pgrep -af dexscreen.live_monitor",
    )
    checks = iter([False, True])
    monkeypatch.setattr(manager, "port_responding", lambda _host, _port, _timeout=0.5: next(checks))
    monkeypatch.setattr(manager.time, "sleep", lambda _seconds: None)

    class FakePopen:
        def __init__(self, args, **kwargs) -> None:
            self.pid = 4321

        def poll(self):
            return None

    monkeypatch.setattr(manager.subprocess, "Popen", FakePopen)

    pid = manager.start_monitor(port=28083, wait_timeout_sec=1.0)

    assert pid == 4321
    assert pid_path.read_text().strip() == "4321"
    assert "4321" in pid_tmp_path.read_text()
