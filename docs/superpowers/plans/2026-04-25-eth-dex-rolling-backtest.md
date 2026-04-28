# ETH DexScreener Rolling Backtest Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a runnable local service that scans real DexScreener ETH `5m` / `1h` / `6h` boards every minute, persists the positive board universe, emits real alerts with alert-time market cap, runs rolling 1h/6h backtests, and records severe misses for later gold-dog winners that were not alerted in time.

**Architecture:** Add one dedicated ETH board scanner module, one dedicated SQLite store module, and one dedicated orchestration/CLI module inside `dexscreen`. Keep this workflow separate from the existing promo/live monitor path, reuse `MarketApiClient` for token tracking, and drive implementation with TDD around board parsing, session lifecycle, alert timing, rolling outcome evaluation, and severe-miss auditing.

**Tech Stack:** Python 3, sqlite3, requests, pytest, DexScreener HTML + pair/token endpoints

---

**Workspace note:** `/home/john/eth` is currently **not** a git repository. The “commit” step in each task becomes a checkpoint step: verify the workspace state, record the touched files, and continue. If the workspace is later placed under git, replace checkpoint steps with normal commits.

## File Structure

### New files

- `dexscreen/eth_board_scanner.py`
  - Fetch DexScreener ETH ranking pages and parse normalized positive board rows from `window.__SERVER_DATA`.
- `dexscreen/eth_board_store.py`
  - Own the SQLite schema and CRUD for board scans, sessions, tracked snapshots, real alerts, alert evaluations, session outcomes, and severe misses.
- `dexscreen/eth_board_backtest.py`
  - Run one backtest cycle, manage session updates, call the alert engine, recompute rolling outcomes, and expose a CLI.
- `dexscreen/tests/test_eth_board_scanner.py`
  - Lock page parsing, filtering, and raw-row extraction behavior.
- `dexscreen/tests/test_eth_board_store.py`
  - Lock schema behavior, session lifecycle, rolling alert outcomes, and severe-miss auditing.
- `dexscreen/tests/test_eth_board_backtest.py`
  - Lock orchestration behavior for single-cycle runtime execution and summary output.

### Modified files

- `dexscreen/README.md`
  - Document the new backtest service commands and artifact paths.

## Task 1: Lock DexScreener board parsing behavior

**Files:**
- Create: `dexscreen/tests/test_eth_board_scanner.py`
- Create: `dexscreen/eth_board_scanner.py`
- Test: `dexscreen/tests/test_eth_board_scanner.py`

- [ ] **Step 1: Write the failing scanner tests**

Use `@superpowers:test-driven-development`. Add tests that prove all of the following:

```python
from dexscreen.eth_board_scanner import (
    extract_server_data_blob,
    load_server_data,
    positive_board_rows_from_html,
)


def test_extract_server_data_blob_finds_window_server_data():
    html = '<script>window.__SERVER_DATA = {"route": {"timeframe": "h24"}};</script>'
    assert extract_server_data_blob(html).startswith('{"route"')


def test_load_server_data_normalizes_undefined_and_new_url():
    blob = '{"route":{"data":{"x":undefined,"img":new URL("https://x.example")}}}'
    payload = load_server_data(blob)
    assert payload["route"]["data"]["x"] is None
    assert payload["route"]["data"]["img"] == "https://x.example"


def test_positive_board_rows_from_html_filters_by_timeframe_specific_change():
    html = build_fake_platform_html(
        pairs=[
            fake_pair("AAA", "0xpair1", "0xtoken1", m5=4.2, h1=1.0, h6=1.0),
            fake_pair("BBB", "0xpair2", "0xtoken2", m5=2.9, h1=8.0, h6=1.0),
        ]
    )
    m5_rows = positive_board_rows_from_html(html, timeframe="m5", scanned_at_ts=1_000)
    h1_rows = positive_board_rows_from_html(html, timeframe="h1", scanned_at_ts=1_000)
    assert [row.symbol for row in m5_rows] == ["AAA"]
    assert [row.symbol for row in h1_rows] == ["BBB"]
```

- [ ] **Step 2: Run the scanner tests to verify RED**

Run:

```bash
pytest dexscreen/tests/test_eth_board_scanner.py -q
```

Expected:

- FAIL because `dexscreen.eth_board_scanner` does not exist yet or the parsing functions are missing.

- [ ] **Step 3: Write the minimal scanner implementation**

Implement the smallest scanner surface needed by the tests:

```python
TIMEFRAME_TO_RANKBY = {"m5": "priceChangeM5", "h1": "priceChangeH1", "h6": "priceChangeH6"}

def extract_server_data_blob(html: str) -> str:
    marker = "window.__SERVER_DATA = "
    start = html.index(marker) + len(marker)
    end = html.index("</script>", start)
    return html[start:end].strip().rstrip(";")


def load_server_data(blob: str) -> dict[str, Any]:
    normalized = blob.replace(":undefined", ":null")
    normalized = re.sub(r'new URL\\("([^"]*)"\\)', r'"\\1"', normalized)
    return json.loads(normalized)


def positive_board_rows_from_html(html: str, *, timeframe: str, scanned_at_ts: int) -> list[BoardRow]:
    payload = load_server_data(extract_server_data_blob(html))
    pairs = (((payload.get("route") or {}).get("data") or {}).get("dexScreenerData") or {}).get("pairs") or []
    return [row for row in rows_from_pairs(pairs, timeframe=timeframe, scanned_at_ts=scanned_at_ts) if row.price_change_pct > 3.0]
```

Include:

- `BoardRow` dataclass with normalized fields
- separate `market_cap_usd` and `fdv_usd` fields
- strict `> 3` timeframe filtering
- preservation of `raw_json`

- [ ] **Step 4: Run the scanner tests to verify GREEN**

Run:

```bash
pytest dexscreen/tests/test_eth_board_scanner.py -q
```

Expected:

- PASS

- [ ] **Step 5: Checkpoint the workspace state**

Run:

```bash
git status --short
```

Expected:

- In this workspace, likely FAIL with `not a git repository`.
- Record the touched files for this task:
  - `dexscreen/tests/test_eth_board_scanner.py`
  - `dexscreen/eth_board_scanner.py`

## Task 2: Lock store behavior for sessions, alerts, rolling outcomes, and severe misses

**Files:**
- Create: `dexscreen/tests/test_eth_board_store.py`
- Create: `dexscreen/eth_board_store.py`
- Test: `dexscreen/tests/test_eth_board_store.py`

- [ ] **Step 1: Write the failing store tests**

Add focused tests for:

```python
from dexscreen.eth_board_store import EthBoardStore


def test_upsert_session_preserves_first_seen_and_reopens_only_after_finalize(tmp_path):
    store = EthBoardStore(tmp_path / "board.db")
    first = store.upsert_board_observation(token_address="0xtoken", pair_address="0xpair1", timeframe="m5", observed_at_ts=1_000, market_cap_usd=20_000)
    again = store.upsert_board_observation(token_address="0xtoken", pair_address="0xpair2", timeframe="h1", observed_at_ts=1_060, market_cap_usd=25_000)
    assert again["session_id"] == first["session_id"]
    assert again["first_seen_at"] == 1_000


def test_record_alert_outcome_hits_when_1h_peak_cap_and_gain_rule_pass(tmp_path):
    store = EthBoardStore(tmp_path / "board.db")
    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=20.0,
        market_cap_usd=50_000.0,
        fdv_usd=55_000.0,
        liquidity_usd=10_000.0,
        price_usd=0.05,
        raw={"source": "board"},
    )
    alert = store.record_strategy_alert(
        session_id=session["session_id"],
        strategy_name="precision_v1",
        token_address="0xtoken",
        pair_address="0xpair",
        alert_emitted_at=1_600,
        alert_market_cap_usd=50_000.0,
        alert_price_usd=0.05,
        decision_context={"reason": "test"},
    )
    store.insert_tracked_snapshot(
        session_id=session["session_id"],
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=1_900,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=125_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.12,
        volume_m5_usd=5_000.0,
        volume_h1_usd=20_000.0,
        price_change_m5_pct=30.0,
        price_change_h1_pct=140.0,
        raw={"source": "track"},
    )
    evaluation = store.refresh_alert_evaluation(alert_id=alert["alert_id"], current_ts=1_900)
    assert evaluation["is_hit"] is True
    assert evaluation["outcome_status"] == "hit_1h"


def test_finalize_session_marks_severe_miss_when_gold_dog_has_no_timely_alert(tmp_path):
    store = EthBoardStore(tmp_path / "board.db")
    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=8.0,
        market_cap_usd=20_000.0,
        fdv_usd=22_000.0,
        liquidity_usd=8_000.0,
        price_usd=0.02,
        raw={"source": "board"},
    )
    store.insert_tracked_snapshot(
        session_id=session["session_id"],
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=1_200,
        source_kind="token_primary_pair",
        market_cap_usd=25_000.0,
        fdv_usd=27_000.0,
        liquidity_usd=8_500.0,
        price_usd=0.025,
        volume_m5_usd=2_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=15.0,
        price_change_h1_pct=25.0,
        raw={"source": "track"},
    )
    store.insert_tracked_snapshot(
        session_id=session["session_id"],
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=4_000,
        source_kind="token_primary_pair",
        market_cap_usd=130_000.0,
        fdv_usd=132_000.0,
        liquidity_usd=15_000.0,
        price_usd=0.13,
        volume_m5_usd=10_000.0,
        volume_h1_usd=45_000.0,
        price_change_m5_pct=80.0,
        price_change_h1_pct=550.0,
        raw={"source": "track"},
    )
    outcome = store.refresh_session_gold_outcome(session_id=session["session_id"], current_ts=9_000)
    assert outcome["qualifies_gold_dog"] is True
    severe = store.refresh_severe_miss(session_id=session["session_id"])
    assert severe["is_severe_miss"] is True
```

- [ ] **Step 2: Run the store tests to verify RED**

Run:

```bash
pytest dexscreen/tests/test_eth_board_store.py -q
```

Expected:

- FAIL because `EthBoardStore` and its tables/methods do not exist yet.

- [ ] **Step 3: Write the minimal store implementation**

Implement a dedicated store class with:

```python
class EthBoardStore:
    def upsert_board_observation(
        self,
        *,
        token_address: str,
        pair_address: str,
        timeframe: str,
        observed_at_ts: int,
        board_rank: int,
        symbol: str,
        token_name: str,
        price_change_pct: float,
        market_cap_usd: float | None,
        fdv_usd: float | None,
        liquidity_usd: float | None,
        price_usd: float | None,
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        raise NotImplementedError

    def insert_tracked_snapshot(self, *, session_id: int, token_address: str, pair_address: str, tracked_at_ts: int, source_kind: str, market_cap_usd: float | None, fdv_usd: float | None, liquidity_usd: float | None, price_usd: float | None, volume_m5_usd: float | None, volume_h1_usd: float | None, price_change_m5_pct: float | None, price_change_h1_pct: float | None, raw: dict[str, Any]) -> None:
        raise NotImplementedError

    def record_strategy_alert(self, *, session_id: int, strategy_name: str, token_address: str, pair_address: str, alert_emitted_at: int, alert_market_cap_usd: float, alert_price_usd: float | None, decision_context: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def refresh_alert_evaluation(self, *, alert_id: int, current_ts: int) -> dict[str, Any]:
        raise NotImplementedError

    def refresh_session_gold_outcome(self, *, session_id: int, current_ts: int) -> dict[str, Any]:
        raise NotImplementedError

    def refresh_severe_miss(self, *, session_id: int) -> dict[str, Any]:
        raise NotImplementedError
```

Back the class with the dedicated tables from the spec:

- `board_scan_runs`
- `board_scan_rows`
- `tracked_sessions`
- `tracked_snapshots`
- `strategy_alerts`
- `alert_evaluations`
- `session_gold_outcomes`
- `severe_misses`
- `runtime_state`

- [ ] **Step 4: Run the store tests to verify GREEN**

Run:

```bash
pytest dexscreen/tests/test_eth_board_store.py -q
```

Expected:

- PASS

- [ ] **Step 5: Checkpoint the workspace state**

Run:

```bash
git status --short
```

Expected:

- likely FAIL with `not a git repository`
- Record the touched files for this task:
  - `dexscreen/tests/test_eth_board_store.py`
  - `dexscreen/eth_board_store.py`

## Task 3: Lock single-cycle orchestration behavior

**Files:**
- Create: `dexscreen/tests/test_eth_board_backtest.py`
- Create: `dexscreen/eth_board_backtest.py`
- Test: `dexscreen/tests/test_eth_board_backtest.py`

- [ ] **Step 1: Write the failing orchestration tests**

Add tests that prove a single cycle:

- scans all three boards
- upserts/extends sessions
- tracks active sessions with real alert-time MC
- emits at most one `precision_v1` alert per session
- recomputes rolling outcomes and severe misses
- writes a summary payload

Example shape:

```python
from dexscreen.eth_board_backtest import run_cycle


def test_run_cycle_records_board_rows_alert_and_summary(monkeypatch, tmp_path):
    store_path = tmp_path / "board.db"
    summary_path = tmp_path / "summary.json"

    monkeypatch.setattr("dexscreen.eth_board_backtest.scan_positive_board", fake_scan_positive_board)
    monkeypatch.setattr("dexscreen.eth_board_backtest.MarketApiClient", FakeMarketApiClient)
    monkeypatch.setattr("dexscreen.eth_board_backtest.time.time", lambda: 2_000)

    result = run_cycle(
        db_path=store_path,
        summary_path=summary_path,
        alert_strategy=default_precision_strategy(),
    )

    assert result["scan"]["rows_seen"] > 0
    assert result["alerts"]["emitted"] >= 0
    assert summary_path.exists()
```

- [ ] **Step 2: Run the orchestration tests to verify RED**

Run:

```bash
pytest dexscreen/tests/test_eth_board_backtest.py -q
```

Expected:

- FAIL because `run_cycle()` and the orchestration module do not exist yet.

- [ ] **Step 3: Write the minimal orchestration implementation**

Implement:

```python
def default_precision_strategy() -> dict[str, float]:
    return {
        "max_market_cap_usd": 100_000.0,
        "min_liquidity_usd": 5_000.0,
        "min_m5_change_pct": 15.0,
        "min_h1_change_pct": 20.0,
        "min_positive_board_count": 2.0,
    }


def run_cycle(*, db_path: Path, summary_path: Path, alert_strategy: dict[str, float], now_ts: int | None = None) -> dict[str, Any]:
    current_ts = int(now_ts or time.time())
    store = EthBoardStore(db_path)
    board_rows = scan_all_positive_boards(scanned_at_ts=current_ts)
    persist_board_scan(store=store, scanned_at_ts=current_ts, board_rows=board_rows)
    refresh_sessions_from_board_rows(store=store, board_rows=board_rows)
    refresh_active_session_snapshots(store=store, tracked_at_ts=current_ts)
    emit_precision_alerts(store=store, current_ts=current_ts, strategy=alert_strategy)
    refresh_all_alert_evaluations(store=store, current_ts=current_ts)
    refresh_all_session_gold_outcomes(store=store, current_ts=current_ts)
    summary = build_summary(store=store, current_ts=current_ts)
    write_summary(summary_path, summary)
    return summary
```

Include the exact runtime order from the spec:

1. scan boards
2. persist board evidence
3. upsert sessions
4. refresh tracked snapshots
5. evaluate real alerts
6. recompute alert evaluations
7. recompute session outcomes and severe misses
8. write summary JSON

- [ ] **Step 4: Run the orchestration tests to verify GREEN**

Run:

```bash
pytest dexscreen/tests/test_eth_board_backtest.py -q
```

Expected:

- PASS

- [ ] **Step 5: Checkpoint the workspace state**

Run:

```bash
git status --short
```

Expected:

- likely FAIL with `not a git repository`
- Record the touched files for this task:
  - `dexscreen/tests/test_eth_board_backtest.py`
  - `dexscreen/eth_board_backtest.py`

## Task 4: Wire the CLI and README surface

**Files:**
- Modify: `dexscreen/README.md`
- Modify: `dexscreen/eth_board_backtest.py`
- Test: `dexscreen/tests/test_eth_board_backtest.py`

- [ ] **Step 1: Write the failing CLI/readme test or assertion**

Add a focused test that proves CLI argument parsing or summary output path defaults:

```python
from dexscreen.eth_board_backtest import build_parser


def test_build_parser_uses_expected_defaults():
    args = build_parser().parse_args([])
    assert str(args.db_path).endswith("dexscreen/output/eth_board_backtest.db")
    assert args.interval_sec == 60
```

- [ ] **Step 2: Run the CLI test to verify RED**

Run:

```bash
pytest dexscreen/tests/test_eth_board_backtest.py::test_build_parser_uses_expected_defaults -q
```

Expected:

- FAIL because the parser/defaults are not in place yet.

- [ ] **Step 3: Implement CLI defaults and README documentation**

Add a CLI surface like:

```python
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ETH DexScreener rolling board backtest")
    parser.add_argument("--db-path", type=Path, default=Path("dexscreen/output/eth_board_backtest.db"))
    parser.add_argument("--summary-path", type=Path, default=Path("dexscreen/output/eth_board_backtest_summary.json"))
    parser.add_argument("--interval-sec", type=int, default=60)
    parser.add_argument("--once", action="store_true")
    return parser
```

Update `dexscreen/README.md` with:

- one-shot smoke command
- continuous daemon command
- output artifact paths
- note that alert backtests are anchored to `alert_emitted_at`

- [ ] **Step 4: Run the targeted CLI test to verify GREEN**

Run:

```bash
pytest dexscreen/tests/test_eth_board_backtest.py::test_build_parser_uses_expected_defaults -q
```

Expected:

- PASS

- [ ] **Step 5: Checkpoint the workspace state**

Run:

```bash
git status --short
```

Expected:

- likely FAIL with `not a git repository`
- Record the touched files for this task:
  - `dexscreen/eth_board_backtest.py`
  - `dexscreen/README.md`

## Task 5: Run full targeted verification

**Files:**
- No new files required unless verification reveals a gap.

- [ ] **Step 1: Run the focused test suite**

Run:

```bash
pytest \
  dexscreen/tests/test_eth_board_scanner.py \
  dexscreen/tests/test_eth_board_store.py \
  dexscreen/tests/test_eth_board_backtest.py -q
```

Expected:

- all targeted tests PASS

- [ ] **Step 2: Run a real one-shot DexScreener smoke cycle**

Run:

```bash
python -m dexscreen.eth_board_backtest --once
```

Expected:

- exit code `0`
- creates `dexscreen/output/eth_board_backtest.db`
- creates `dexscreen/output/eth_board_backtest_summary.json`

- [ ] **Step 3: Inspect the real artifact contents**

Run:

```bash
python - <<'PY'
import json
from pathlib import Path
summary = Path("dexscreen/output/eth_board_backtest_summary.json")
payload = json.loads(summary.read_text())
print(payload["scan"])
print(payload["alerts"])
print(payload["outcomes"])
print(payload["severe_misses"])
PY
```

Expected:

- summary contains non-empty scan counters
- summary includes alert/outcome/severe-miss sections even if counts are zero on the first live run

- [ ] **Step 4: Perform completion audit against the spec**

Use `@superpowers:verification-before-completion`.

Audit checklist:

- real `5m` / `1h` / `6h` board scan exists
- `> 3%` positive rows are persisted
- alert-time MC is stored at `alert_emitted_at`
- 1h and 6h peaks are computed from tracked snapshots
- hit rule exactly matches the spec
- severe-miss audit exists and runs
- real smoke artifacts were produced locally

- [ ] **Step 5: Checkpoint the workspace state**

Run:

```bash
git status --short
```

Expected:

- likely FAIL with `not a git repository`
- Record the touched files from the completed implementation for final reporting
