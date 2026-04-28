from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

OUTPUT_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = OUTPUT_ROOT.parent.parent
SCRIPT_PATH = OUTPUT_ROOT / "live_coverage_observer_12h.py"
OUT_PATH = OUTPUT_ROOT / "live_coverage_observer_12h.jsonl"
PID_PATH = OUTPUT_ROOT / "live_coverage_observer_12h.pid"
PID_TMP_PATH = OUTPUT_ROOT / "live_coverage_observer_12h.pid.tmp"
LOG_PATH = OUTPUT_ROOT / "live_coverage_observer_12h.log"

DEFAULT_URL = "http://127.0.0.1:18083/api/live"
DEFAULT_DURATION_SEC = 43_200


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


def pid_matches_observer(pid: int) -> bool:
    command = pid_command(pid)
    return bool(command) and str(SCRIPT_PATH) in command


def pid_alive(pid: int) -> bool:
    try:
        os.kill(int(pid), 0)
    except OSError:
        return False
    return pid_matches_observer(pid)


def clear_pid_files() -> None:
    for path in (PID_PATH, PID_TMP_PATH):
        try:
            path.unlink()
        except FileNotFoundError:
            continue


def _command() -> list[str]:
    return [sys.executable, str(SCRIPT_PATH)]


def _launch_env(*, url: str, duration_sec: int) -> dict[str, str]:
    env = os.environ.copy()
    project_pythonpath = str(PROJECT_ROOT)
    existing_pythonpath = str(env.get("PYTHONPATH") or "").strip()
    if existing_pythonpath:
        if project_pythonpath not in existing_pythonpath.split(os.pathsep):
            env["PYTHONPATH"] = os.pathsep.join([project_pythonpath, existing_pythonpath])
    else:
        env["PYTHONPATH"] = project_pythonpath
    env["DEXSCREEN_RUNTIME_OUTPUT_ROOT"] = str(OUTPUT_ROOT)
    env["DEXSCREEN_COVERAGE_OBSERVER_OUT_PATH"] = str(OUT_PATH)
    env["DEXSCREEN_LIVE_API_URL"] = str(url)
    env["DEXSCREEN_OBSERVER_DURATION_SEC"] = str(int(duration_sec))
    return env


def _write_pid_note(pid: int, command: list[str], env: dict[str, str]) -> None:
    PID_PATH.write_text(f"{int(pid)}\n", encoding="utf-8")
    PID_TMP_PATH.write_text(
        f"{int(pid)} DEXSCREEN_LIVE_API_URL={env['DEXSCREEN_LIVE_API_URL']} "
        f"DEXSCREEN_COVERAGE_OBSERVER_OUT_PATH={env['DEXSCREEN_COVERAGE_OBSERVER_OUT_PATH']} {' '.join(command)}\n",
        encoding="utf-8",
    )


def observer_ready(output_path: Path) -> bool:
    path = Path(output_path)
    return path.exists() and path.stat().st_size > 0


def start_observer(
    *,
    url: str = DEFAULT_URL,
    duration_sec: int = DEFAULT_DURATION_SEC,
    wait_timeout_sec: float = 15.0,
) -> int:
    current_pid = read_pid()
    if current_pid is not None and pid_alive(current_pid):
        return current_pid
    clear_pid_files()
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    command = _command()
    env = _launch_env(url=url, duration_sec=duration_sec)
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
            raise RuntimeError(f"live_coverage_observer_exited_early: returncode={proc.poll()}")
        if observer_ready(OUT_PATH):
            _write_pid_note(proc.pid, command, env)
            return int(proc.pid)
        time.sleep(0.2)
    try:
        proc.terminate()
    except Exception:
        pass
    raise TimeoutError("live_coverage_observer_not_ready")


def stop_observer(*, wait_timeout_sec: float = 15.0) -> bool:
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
        "output_path": str(OUT_PATH),
        "script_path": str(SCRIPT_PATH),
        "project_root": str(PROJECT_ROOT),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage the detached 12h live coverage observer process.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_start_like(name: str) -> argparse.ArgumentParser:
        sub = subparsers.add_parser(name)
        sub.add_argument("--url", default=DEFAULT_URL)
        sub.add_argument("--duration-sec", type=int, default=DEFAULT_DURATION_SEC)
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
        stopped = stop_observer(wait_timeout_sec=args.wait_timeout_sec)
        print({"stopped": stopped, **status_payload()})
        return
    if args.command == "restart":
        stop_observer(wait_timeout_sec=args.wait_timeout_sec)
    pid = start_observer(url=args.url, duration_sec=args.duration_sec, wait_timeout_sec=args.wait_timeout_sec)
    print({"started": True, "pid": pid, **status_payload()})


if __name__ == "__main__":
    main()
