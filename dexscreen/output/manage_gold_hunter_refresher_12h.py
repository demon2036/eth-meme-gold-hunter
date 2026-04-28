from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

OUTPUT_ROOT = Path(__file__).resolve().parent
PACKAGE_ROOT = OUTPUT_ROOT.parent
PROJECT_ROOT = PACKAGE_ROOT.parent
LIVE_STATE_PATH = OUTPUT_ROOT / "live_state.json"
DB_PATH = OUTPUT_ROOT / "dexscreen.db"
GOLD_HUNTER_OUTPUT_DIR = OUTPUT_ROOT / "gold_hunter"
PID_PATH = OUTPUT_ROOT / "gold_hunter_refresher_12h.pid"
PID_TMP_PATH = OUTPUT_ROOT / "gold_hunter_refresher_12h.pid.tmp"
LOG_PATH = OUTPUT_ROOT / "gold_hunter_refresher_12h.log"

DEFAULT_INTERVAL_SEC = 60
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


def pid_alive(pid: int) -> bool:
    try:
        os.kill(int(pid), 0)
    except OSError:
        return False
    return True


def clear_pid_files() -> None:
    for path in (PID_PATH, PID_TMP_PATH):
        try:
            path.unlink()
        except FileNotFoundError:
            continue


def _command(*, interval_sec: int, duration_sec: int) -> list[str]:
    return [
        sys.executable,
        "-m",
        "dexscreen.gold_hunter",
        "--live-state",
        str(LIVE_STATE_PATH),
        "--db",
        str(DB_PATH),
        "--output-dir",
        str(GOLD_HUNTER_OUTPUT_DIR),
        "--interval-sec",
        str(int(interval_sec)),
        "--duration-sec",
        str(int(duration_sec)),
    ]


def _launch_env() -> dict[str, str]:
    env = os.environ.copy()
    project_pythonpath = str(PROJECT_ROOT)
    existing_pythonpath = str(env.get("PYTHONPATH") or "").strip()
    if existing_pythonpath:
        if project_pythonpath not in existing_pythonpath.split(os.pathsep):
            env["PYTHONPATH"] = os.pathsep.join([project_pythonpath, existing_pythonpath])
    else:
        env["PYTHONPATH"] = project_pythonpath
    return env


def _write_pid_note(pid: int, command: list[str]) -> None:
    PID_PATH.write_text(f"{int(pid)}\n", encoding="utf-8")
    PID_TMP_PATH.write_text(f"{int(pid)} {' '.join(command)}\n", encoding="utf-8")


def artifacts_ready(output_dir: Path) -> bool:
    for name in ("state.json", "metrics.json", "candidates_seen.jsonl", "achievers_seen.jsonl"):
        if (Path(output_dir) / name).exists():
            return True
    return False


def start_refresher(
    *,
    interval_sec: int = DEFAULT_INTERVAL_SEC,
    duration_sec: int = DEFAULT_DURATION_SEC,
    wait_timeout_sec: float = 15.0,
) -> int:
    current_pid = read_pid()
    if current_pid is not None and pid_alive(current_pid):
        return current_pid
    clear_pid_files()
    GOLD_HUNTER_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    command = _command(interval_sec=interval_sec, duration_sec=duration_sec)
    env = _launch_env()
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
            raise RuntimeError(f"gold_hunter_refresher_exited_early: returncode={proc.poll()}")
        if artifacts_ready(GOLD_HUNTER_OUTPUT_DIR):
            _write_pid_note(proc.pid, command)
            return int(proc.pid)
        time.sleep(0.2)
    try:
        proc.terminate()
    except Exception:
        pass
    raise TimeoutError("gold_hunter_refresher_not_ready")


def stop_refresher(*, wait_timeout_sec: float = 15.0) -> bool:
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
        "live_state_path": str(LIVE_STATE_PATH),
        "db_path": str(DB_PATH),
        "output_dir": str(GOLD_HUNTER_OUTPUT_DIR),
        "project_root": str(PROJECT_ROOT),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage the detached 12h gold_hunter refresher process.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_start_like(name: str) -> argparse.ArgumentParser:
        sub = subparsers.add_parser(name)
        sub.add_argument("--interval-sec", type=int, default=DEFAULT_INTERVAL_SEC)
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
        stopped = stop_refresher(wait_timeout_sec=args.wait_timeout_sec)
        print({"stopped": stopped, **status_payload()})
        return
    if args.command == "restart":
        stop_refresher(wait_timeout_sec=args.wait_timeout_sec)
    pid = start_refresher(
        interval_sec=args.interval_sec,
        duration_sec=args.duration_sec,
        wait_timeout_sec=args.wait_timeout_sec,
    )
    print({"started": True, "pid": pid, **status_payload()})


if __name__ == "__main__":
    main()
