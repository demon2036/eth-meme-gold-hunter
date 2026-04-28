from __future__ import annotations

import shutil
from pathlib import Path


def prune_report_run_artifacts(run_dir: str | Path) -> None:
    run_path = Path(run_dir)
    shutil.rmtree(run_path / ".codex_home", ignore_errors=True)
