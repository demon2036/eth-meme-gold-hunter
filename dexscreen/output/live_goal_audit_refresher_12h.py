import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

LOG = Path('dexscreen/output/live_goal_audit_refresher_12h.log')
SCRIPT = 'dexscreen/output/update_live_goal_completion_audit.py'
END = time.time() + 12 * 3600
INTERVAL_SEC = 300

while time.time() < END:
    started = datetime.now(timezone.utc).isoformat(timespec='seconds')
    proc = subprocess.run(['python', SCRIPT], text=True, capture_output=True)
    with LOG.open('a', encoding='utf-8') as handle:
        handle.write(f'[{started}] exit={proc.returncode}\n')
        if proc.stdout:
            handle.write(proc.stdout.rstrip() + '\n')
        if proc.stderr:
            handle.write(proc.stderr.rstrip() + '\n')
    time.sleep(INTERVAL_SEC)
