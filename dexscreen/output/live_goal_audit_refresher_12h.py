from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

OUTPUT_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = OUTPUT_ROOT.parent.parent
LOG = OUTPUT_ROOT / "live_goal_audit_refresher_12h.log"
SCRIPT = OUTPUT_ROOT / "update_live_goal_completion_audit.py"
RUN_WINDOW_SEC = 12 * 3600
INTERVAL_SEC = 300


def build_env(project_root: Path = PROJECT_ROOT) -> dict[str, str]:
    env = dict(os.environ)
    root = str(Path(project_root).resolve())
    current = env.get("PYTHONPATH", "").strip()
    if not current:
        env["PYTHONPATH"] = root
    elif root not in current.split(":"):
        env["PYTHONPATH"] = f"{root}:{current}"
    return env


def run_once(*, project_root: Path = PROJECT_ROOT, script: Path = SCRIPT, log_path: Path = LOG) -> int:
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    proc = subprocess.run(
        [sys.executable, str(script)],
        text=True,
        capture_output=True,
        cwd=str(project_root),
        env=build_env(project_root),
    )
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{started}] exit={proc.returncode}\n")
        if proc.stdout:
            handle.write(proc.stdout.rstrip() + "\n")
        if proc.stderr:
            handle.write(proc.stderr.rstrip() + "\n")
    return int(proc.returncode)


def main(*, end_ts: float | None = None, interval_sec: int = INTERVAL_SEC) -> None:
    deadline = time.time() + RUN_WINDOW_SEC if end_ts is None else float(end_ts)
    while time.time() < deadline:
        run_once()
        time.sleep(interval_sec)


if __name__ == "__main__":
    main()
