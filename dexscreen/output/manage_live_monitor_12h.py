from __future__ import annotations

import argparse
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

OUTPUT_ROOT = Path(__file__).resolve().parent
PACKAGE_ROOT = OUTPUT_ROOT.parent
PROJECT_ROOT = PACKAGE_ROOT.parent
CONFIG_PATH = OUTPUT_ROOT / "live_monitor_forward_config.json"
PID_PATH = OUTPUT_ROOT / "live_monitor_12h.pid"
PID_TMP_PATH = OUTPUT_ROOT / "live_monitor_12h.pid.tmp"
LOG_PATH = OUTPUT_ROOT / "live_monitor_12h.log"
CONFIG_TEMPLATE_PATH = PACKAGE_ROOT / "config.example.json"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 18083
DEFAULT_SCAN_INTERVAL_SEC = 40
DEFAULT_REPORT_CONCURRENCY = 2
DEFAULT_ADJUDICATION_CONCURRENCY = 1
DEFAULT_AUTO_ENQUEUE_LIMIT = 12


def read_pid() -> int | None:
    if not PID_PATH.exists():
        return None
    raw = PID_PATH.read_text(encoding="utf-8", errors="replace").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def pid_command(pid: int) -> str:
    try:
        return subprocess.check_output(["ps", "-p", str(int(pid)), "-o", "command="], text=True).strip()
    except (subprocess.CalledProcessError, ValueError):
        return ""


def pid_matches_monitor(pid: int) -> bool:
    command = pid_command(pid)
    return bool(command) and "dexscreen.live_monitor" in command and str(CONFIG_PATH) in command


def pid_alive(pid: int) -> bool:
    try:
        os.kill(int(pid), 0)
    except OSError:
        return False
    return pid_matches_monitor(pid)


def port_responding(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def clear_pid_files() -> None:
    for path in (PID_PATH, PID_TMP_PATH):
        try:
            path.unlink()
        except FileNotFoundError:
            continue


def ensure_config_path() -> Path:
    if CONFIG_PATH.exists():
        return CONFIG_PATH
    if not CONFIG_TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"missing_config_template:{CONFIG_TEMPLATE_PATH}")
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(CONFIG_TEMPLATE_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    return CONFIG_PATH


def _command(
    *,
    host: str,
    port: int,
    scan_interval_sec: int,
    report_concurrency: int,
    adjudication_concurrency: int,
    auto_enqueue_limit: int,
) -> list[str]:
    return [
        sys.executable,
        "-m",
        "dexscreen.live_monitor",
        "--config",
        str(CONFIG_PATH),
        "--host",
        str(host),
        "--port",
        str(int(port)),
        "--scan-interval-sec",
        str(int(scan_interval_sec)),
        "--report-concurrency",
        str(int(report_concurrency)),
        "--adjudication-concurrency",
        str(int(adjudication_concurrency)),
        "--auto-enqueue-limit",
        str(int(auto_enqueue_limit)),
    ]


def _launch_env(board_fast_refresh_interval_sec: int | None = None) -> dict[str, str]:
    env = os.environ.copy()
    project_pythonpath = str(PROJECT_ROOT)
    existing_pythonpath = str(env.get("PYTHONPATH") or "").strip()
    if existing_pythonpath:
        if project_pythonpath not in existing_pythonpath.split(os.pathsep):
            env["PYTHONPATH"] = os.pathsep.join([project_pythonpath, existing_pythonpath])
    else:
        env["PYTHONPATH"] = project_pythonpath
    if board_fast_refresh_interval_sec is not None:
        env["DEXSCREEN_BOARD_FAST_REFRESH_INTERVAL_SEC"] = str(int(board_fast_refresh_interval_sec))
    return env


def _write_pid_note(pid: int, command: list[str], env: dict[str, str]) -> None:
    extra = ""
    if env.get("DEXSCREEN_BOARD_FAST_REFRESH_INTERVAL_SEC"):
        extra = f" DEXSCREEN_BOARD_FAST_REFRESH_INTERVAL_SEC={env['DEXSCREEN_BOARD_FAST_REFRESH_INTERVAL_SEC']}"
    PID_PATH.write_text(f"{int(pid)}\n", encoding="utf-8")
    PID_TMP_PATH.write_text(f"{int(pid)}{extra} {' '.join(command)}\n", encoding="utf-8")


def start_monitor(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    scan_interval_sec: int = DEFAULT_SCAN_INTERVAL_SEC,
    report_concurrency: int = DEFAULT_REPORT_CONCURRENCY,
    adjudication_concurrency: int = DEFAULT_ADJUDICATION_CONCURRENCY,
    auto_enqueue_limit: int = DEFAULT_AUTO_ENQUEUE_LIMIT,
    board_fast_refresh_interval_sec: int | None = None,
    wait_timeout_sec: float = 15.0,
) -> int:
    current_pid = read_pid()
    if current_pid is not None and pid_alive(current_pid):
        return current_pid
    clear_pid_files()
    ensure_config_path()
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    command = _command(
        host=host,
        port=port,
        scan_interval_sec=scan_interval_sec,
        report_concurrency=report_concurrency,
        adjudication_concurrency=adjudication_concurrency,
        auto_enqueue_limit=auto_enqueue_limit,
    )
    env = _launch_env(board_fast_refresh_interval_sec=board_fast_refresh_interval_sec)
    with LOG_PATH.open("a", encoding="utf-8") as log_handle:
        proc = subprocess.Popen(
            command,
            cwd=str(PROJECT_ROOT),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    deadline = time.time() + max(1.0, float(wait_timeout_sec))
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"live_monitor_exited_early: returncode={proc.poll()}")
        if port_responding(host, port):
            _write_pid_note(proc.pid, command, env)
            return int(proc.pid)
        time.sleep(0.2)
    try:
        proc.terminate()
    except Exception:
        pass
    raise TimeoutError(f"live_monitor_not_listening_on_{host}:{port}")


def stop_monitor(*, wait_timeout_sec: float = 15.0) -> bool:
    pid = read_pid()
    if pid is None:
        clear_pid_files()
        return False
    if not pid_alive(pid):
        clear_pid_files()
        return False
    os.kill(pid, signal.SIGTERM)
    deadline = time.time() + max(0.5, float(wait_timeout_sec))
    while time.time() < deadline:
        if not pid_alive(pid):
            clear_pid_files()
            return True
        time.sleep(0.2)
    os.kill(pid, signal.SIGKILL)
    deadline = time.time() + 5.0
    while time.time() < deadline:
        if not pid_alive(pid):
            clear_pid_files()
            return True
        time.sleep(0.2)
    return False


def status_payload() -> dict[str, object]:
    pid = read_pid()
    alive = bool(pid and pid_alive(pid))
    return {
        "pid": pid,
        "alive": alive,
        "pid_file": str(PID_PATH),
        "pid_note_file": str(PID_TMP_PATH),
        "log_path": str(LOG_PATH),
        "config_path": str(CONFIG_PATH),
        "project_root": str(PROJECT_ROOT),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage the detached 12h ETH live monitor process.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_start_like(name: str) -> argparse.ArgumentParser:
        sub = subparsers.add_parser(name)
        sub.add_argument("--host", default=DEFAULT_HOST)
        sub.add_argument("--port", type=int, default=DEFAULT_PORT)
        sub.add_argument("--scan-interval-sec", type=int, default=DEFAULT_SCAN_INTERVAL_SEC)
        sub.add_argument("--report-concurrency", type=int, default=DEFAULT_REPORT_CONCURRENCY)
        sub.add_argument("--adjudication-concurrency", type=int, default=DEFAULT_ADJUDICATION_CONCURRENCY)
        sub.add_argument("--auto-enqueue-limit", type=int, default=DEFAULT_AUTO_ENQUEUE_LIMIT)
        sub.add_argument("--board-fast-refresh-interval-sec", type=int)
        sub.add_argument("--wait-timeout-sec", type=float, default=15.0)
        return sub

    add_start_like("start")
    add_start_like("restart")
    stop_parser = subparsers.add_parser("stop")
    stop_parser.add_argument("--wait-timeout-sec", type=float, default=15.0)
    subparsers.add_parser("status")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "status":
        print(status_payload())
        return
    if args.command == "stop":
        stopped = stop_monitor(wait_timeout_sec=args.wait_timeout_sec)
        print({"stopped": stopped, **status_payload()})
        return
    if args.command == "restart":
        stop_monitor(wait_timeout_sec=args.wait_timeout_sec)
    pid = start_monitor(
        host=args.host,
        port=args.port,
        scan_interval_sec=args.scan_interval_sec,
        report_concurrency=args.report_concurrency,
        adjudication_concurrency=args.adjudication_concurrency,
        auto_enqueue_limit=args.auto_enqueue_limit,
        board_fast_refresh_interval_sec=args.board_fast_refresh_interval_sec,
        wait_timeout_sec=args.wait_timeout_sec,
    )
    print({"started": True, "pid": pid, **status_payload()})


if __name__ == "__main__":
    main()
