# ETH Dex Ignition Report Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate ETH meme investigation reports only for DexScreener pairs that pass the approved 5-minute ignition hard gate, while keeping Debot only as KOL / smart-wallet priority enrichment after the Dex hit.

**Architecture:** `dexscreen/eth_ignition_scan.py` owns report eligibility by applying one strict DexScreener hard gate and marking matched rows as `report_eligible`. `dexscreen/live_monitor.py` may still merge promo / movers / ignition rows for display context, but report queueing must only accept rows that already carry Dex ignition eligibility. `dexscreen/debot.py` enriches those eligible rows with KOL and verified smart-wallet counts, and queue/report sorting uses `max(kol_count, smart_wallet_count)` before Dex strength tie-breakers.

**Tech Stack:** Python 3, requests, browser_cookie3, stdlib threading / queue, pytest, DexScreener HTTP endpoints, Debot web-session wallet count endpoint.

---

## Approved behavior and non-negotiable gates

A row is report-eligible only when the ETH DexScreener pair satisfies all conditions at scan time:

```text
liquidity.usd >= 5_000
priceChange.m5 > 15
marketCap or fdv >= 10_000
txns.m5.buys >= 2
```

There is no `volume.m5 >= 5_000` requirement, and there is no max market-cap requirement in the report gate.

Debot is not a discovery source for this change. Debot can only enrich a token after the Dex hard gate has already passed.

---

## File structure and responsibilities

- Modify: `dexscreen/eth_ignition_scan.py`
  - Own the hard gate defaults and exact comparisons.
  - Mark matched rows with `report_eligible=True` and gate metadata.
  - Keep fetched-but-not-matched rows non-eligible when `--include-fetched` is used.

- Modify: `dexscreen/tests/test_eth_ignition_scan.py`
  - Lock strict `priceChange.m5 > 15` behavior.
  - Lock liquidity, market-cap/fdv, buys, and no-volume-condition behavior.
  - Lock ignition sorting by wallet priority then Dex strength.

- Modify: `dexscreen/debot.py`
  - Return `kols`, `smart_wallet_count`, `report_priority_score`, and existing Debot URL/status fields.
  - Keep `smart_wallet_count=0` unless the real Debot payload exposes a verified smart-wallet field.
  - Stop using `kol_hold_count` as report priority unless it remains only a display/backward-compatible field.

- Modify: `dexscreen/tests/test_debot.py`
  - Prove KOL count still parses from `data.kol`.
  - Prove `kol_hold` is not treated as smart wallet count.
  - Prove priority is `max(kols, smart_wallet_count)`.

- Modify: `dexscreen/live_monitor.py`
  - Preserve merged board context from promo / ignition / movers.
  - Make auto enqueue, visible enqueue, and manual enqueue reject non-eligible rows.
  - Sort report work by wallet priority first, then Dex strength.
  - Inject hard-gate and wallet-priority fields into report context/prompt.

- Modify: `dexscreen/tests/test_live_monitor.py`
  - Prove promo-only and movers-only rows stay visible but do not enqueue.
  - Prove ignition hard-gated rows enqueue.
  - Prove manual enqueue cannot bypass the Dex hard gate.
  - Prove report priority favors the larger of KOL count and smart-wallet count.

- Modify: `dexscreen/live_frontend.py`
  - Rename UI copy away from broad “Generate Visible” semantics.
  - Show Dex gate eligibility and KOL / smart-wallet priority fields.
  - Make it clear promo / movers are context, not report triggers.

- Modify: `dexscreen/README.md`
  - Document ETH-only Dex ignition report gate.
  - Document Debot as enrichment-only.
  - Document smoke-test commands.

---

### Task 1: Lock and implement the DexScreener hard gate

**Files:**
- Modify: `dexscreen/tests/test_eth_ignition_scan.py`
- Modify: `dexscreen/eth_ignition_scan.py`

- [ ] **Step 1: Replace the existing permissive ignition test with failing hard-gate coverage**

Add focused tests like this to `dexscreen/tests/test_eth_ignition_scan.py`:

```python
def _ignition_pair(**overrides):
    pair = {
        "priceChange": {"m5": 15.01},
        "txns": {"m5": {"buys": 2, "sells": 0}},
        "marketCap": 10_000,
        "fdv": 10_000,
        "liquidity": {"usd": 5_000},
        "volume": {"m5": 0},
    }
    pair.update(overrides)
    return pair


def test_pair_passes_ignition_filter_matches_approved_hard_gate() -> None:
    assert pair_passes_ignition_filter(_ignition_pair())

    assert not pair_passes_ignition_filter(_ignition_pair(priceChange={"m5": 15.0}))
    assert not pair_passes_ignition_filter(_ignition_pair(liquidity={"usd": 4_999.99}))
    assert not pair_passes_ignition_filter(_ignition_pair(marketCap=9_999.99, fdv=9_999.99))
    assert not pair_passes_ignition_filter(_ignition_pair(txns={"m5": {"buys": 1, "sells": 0}}))


def test_pair_passes_ignition_filter_allows_fdv_fallback_and_zero_volume() -> None:
    pair = _ignition_pair(marketCap=None, fdv=10_000, volume={"m5": 0})

    assert pair_passes_ignition_filter(pair)
```

- [ ] **Step 2: Update the embed URL expectation to the new default threshold**

Change the existing URL test to expect `min5MChg=15` when called with the default live value. Keep the existing direct `build_embed_url(min_m5_change=8.0, ...)` compact-number test only if it is still useful as a pure formatting test.

- [ ] **Step 3: Run the targeted ignition tests and confirm they fail for the current code**

Run:

```bash
pytest dexscreen/tests/test_eth_ignition_scan.py -v
```

Expected before implementation: failures showing that the current defaults still allow `m5 >= 8`, use `>=` instead of strict `> 15`, and require `min_market_cap=15_000` / max market cap behavior.

- [ ] **Step 4: Implement the minimal hard-gate change in `eth_ignition_scan.py`**

Change `pair_passes_ignition_filter()` so its defaults and comparisons match the approved gate:

```python
def pair_passes_ignition_filter(
    pair: dict[str, Any],
    *,
    min_m5_change: float = 15.0,
    min_m5_buys: int = 2,
    min_market_cap: float = 10_000,
    min_liquidity: float = 5_000,
) -> bool:
    market_cap = _float(pair.get("marketCap") or pair.get("fdv"))
    return (
        _float((pair.get("priceChange") or {}).get("m5")) > min_m5_change
        and _int(((pair.get("txns") or {}).get("m5") or {}).get("buys")) >= min_m5_buys
        and market_cap >= min_market_cap
        and _float((pair.get("liquidity") or {}).get("usd")) >= min_liquidity
    )
```

Do not add a volume check. Do not keep a max market-cap check in report eligibility.

- [ ] **Step 5: Update CLI/live defaults in `eth_ignition_scan.py`**

Set parser defaults to:

```python
parser.add_argument("--min-m5-change", type=float, default=15.0)
parser.add_argument("--min-m5-buys", type=int, default=2)
parser.add_argument("--min-market-cap", type=float, default=10_000)
parser.add_argument("--min-liquidity", type=float, default=5_000)
```

Remove `--max-market-cap`, remove `max_market_cap=args.max_market_cap` from the `pair_passes_ignition_filter(...)` call, and remove `max_market_cap` from the returned `thresholds`. If another caller breaks, update that caller to the new no-upper-cap gate instead of preserving an unused gate.

- [ ] **Step 6: Mark matched rows as report-eligible**

Inside `scan_eth_ignition()`, only after `pair_passes_ignition_filter(...)` returns true, add:

```python
row["report_eligible"] = True
row["report_gate_source"] = "dex_ignition"
row["report_gate"] = {
    "liquidity_usd_min": args.min_liquidity,
    "price_change_m5_gt": args.min_m5_change,
    "market_cap_usd_min": args.min_market_cap,
    "txns_m5_buys_min": args.min_m5_buys,
}
```

Keep rows that only appear in `fetched` without this flag or with `report_eligible=False`.

- [ ] **Step 7: Re-run targeted ignition tests**

Run:

```bash
pytest dexscreen/tests/test_eth_ignition_scan.py -v
```

Expected: all ignition tests pass.

---
### Task 2: Preserve board context but make report eligibility explicit

**Files:**
- Modify: `dexscreen/tests/test_live_monitor.py`
- Modify: `dexscreen/live_monitor.py`

- [ ] **Step 1: Write a failing merge test that separates display context from report eligibility**

In `dexscreen/tests/test_live_monitor.py`, add a test with one promo-only row, one movers-only row, and one ignition row carrying `report_eligible=True`:

```python
def test_merge_candidate_rows_marks_only_dex_ignition_matches_report_eligible() -> None:
    promo_token = "0x1111111111111111111111111111111111111111"
    mover_token = "0x2222222222222222222222222222222222222222"
    ignition_token = "0x3333333333333333333333333333333333333333"

    board = merge_candidate_rows(
        promo={"scanned_at_utc": "2026-04-24T12:00:00+00:00", "matches": [{"token_address": promo_token, "symbol": "PROMO"}]},
        ignition={"scanned_at_utc": "2026-04-24T12:00:00+00:00", "matches": [{"token": ignition_token, "symbol": "FIRE", "report_eligible": True}]},
        movers={"generated_at": 1777032000, "movers": [{"token_address": mover_token, "symbol": "MOVE"}]},
    )

    by_token = {row["token_address"]: row for row in board}
    assert by_token[promo_token]["report_eligible"] is False
    assert by_token[mover_token]["report_eligible"] is False
    assert by_token[ignition_token]["report_eligible"] is True
    assert by_token[ignition_token]["report_gate_source"] == "dex_ignition"
```

- [ ] **Step 2: Run the merge test and confirm it fails**

Run:

```bash
pytest dexscreen/tests/test_live_monitor.py::test_merge_candidate_rows_marks_only_dex_ignition_matches_report_eligible -v
```

Expected before implementation: failure because `report_eligible` is not present.

- [ ] **Step 3: Thread eligibility through `merge_candidate_rows()`**

Inside `merge_candidate_rows()`, initialize every new merged entry with:

```python
"report_eligible": False,
"report_gate_source": "",
```

When upserting an ignition row, copy eligibility only from the ignition row:

```python
if source == "ignition" and bool(row.get("report_eligible")):
    entry["report_eligible"] = True
    entry["report_gate_source"] = str(row.get("report_gate_source") or "dex_ignition")
    if isinstance(row.get("report_gate"), dict):
        entry["report_gate"] = dict(row["report_gate"])
```

Do not set eligibility from promo, boost, profile update, or movers rows.

- [ ] **Step 4: Keep promo / movers useful as context only**

Do not delete `scan_eth_promos()` or `poll_movers_once()` in this task. Their rows should still appear in `board`, `source_rows`, and report context if the same token also has an eligible ignition match.

- [ ] **Step 5: Re-run the merge test**

Run:

```bash
pytest dexscreen/tests/test_live_monitor.py::test_merge_candidate_rows_marks_only_dex_ignition_matches_report_eligible -v
```

Expected: PASS.

---

### Task 3: Gate all report enqueue paths on Dex ignition eligibility

**Files:**
- Modify: `dexscreen/tests/test_live_monitor.py`
- Modify: `dexscreen/live_monitor.py`

- [ ] **Step 1: Write failing tests for auto enqueue, visible enqueue, and manual enqueue**

Add tests like these:

```python
def _monitor_for_queue_tests():
    from dexscreen.live_monitor import DEFAULT_CONFIG_PATH, LiveMonitor

    return LiveMonitor(
        config_path=DEFAULT_CONFIG_PATH,
        host="127.0.0.1",
        port=18081,
        scan_interval_sec=60,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )


def _queue_row(token: str, *, eligible: bool) -> dict:
    return {
        "token_address": token,
        "symbol": token[:6],
        "report_eligible": eligible,
        "report_gate_source": "dex_ignition" if eligible else "",
        "source_tags": ["ignition"] if eligible else ["promo"],
        "kols": 0,
        "smart_wallet_count": 0,
        "report_priority_score": 0,
        "m5_change_pct": 20.0 if eligible else 0.0,
        "m5_buys": 2 if eligible else 0,
        "liquidity_usd": 5_000 if eligible else 0,
        "market_cap_usd": 10_000 if eligible else 0,
        "latest_event_ts_ms": 123,
    }


def test_auto_enqueue_only_queues_report_eligible_ignition_rows() -> None:
    monitor = _monitor_for_queue_tests()
    eligible = "0x3333333333333333333333333333333333333333"
    ineligible = "0x4444444444444444444444444444444444444444"

    with monitor.lock:
        monitor._auto_enqueue_locked([_queue_row(ineligible, eligible=False), _queue_row(eligible, eligible=True)])

    assert ineligible not in monitor.report_states or monitor.report_states[ineligible].status != "queued"
    assert monitor.report_states[eligible].status == "queued"
    _, _, queued_token = monitor.report_queue.get_nowait()
    assert queued_token == eligible


def test_manual_enqueue_rejects_tokens_that_are_not_report_eligible() -> None:
    monitor = _monitor_for_queue_tests()
    token = "0x5555555555555555555555555555555555555555"

    out = monitor.enqueue_manual(token)

    assert out == {"ok": False, "error": "not_report_eligible", "token_address": token}
```

Adjust assertions to the exact shape chosen during implementation, but keep the behavior strict: no fake manual row can enter the report queue.

- [ ] **Step 2: Run the targeted live-monitor queue tests and confirm they fail**

Run:

```bash
pytest dexscreen/tests/test_live_monitor.py -k "enqueue or report_eligible" -v
```

Expected before implementation: current code enqueues visible board rows broadly and manual enqueue creates fake report rows.

- [ ] **Step 3: Add a final guard inside `_enqueue_candidate_locked()`**

At the top of `_enqueue_candidate_locked()` after token extraction, reject ineligible rows:

```python
if not bool(row.get("report_eligible")):
    state = self.report_states.get(token)
    if state is None:
        state = ReportState(token_address=token, status="idle", created_at=int(time.time()))
        self.report_states[token] = state
    return False
```

This protects auto, visible, and manual paths from accidental bypasses.

- [ ] **Step 4: Update `_auto_enqueue_locked()` and `enqueue_visible()` to count only eligible rows as queue candidates**

Keep the code simple:

```python
for row in board[: self.auto_enqueue_limit]:
    if not bool(row.get("report_eligible")):
        continue
    self._enqueue_candidate_locked(row, source="auto")
```

For `enqueue_visible()`, count ineligible rows as skipped, not queued.

- [ ] **Step 5: Update `enqueue_manual()` so it cannot create an eligible-looking fake row**

Change manual enqueue semantics:

```python
row = self.board_by_token.get(token.lower())
if row is None or not bool(row.get("report_eligible")):
    return {"ok": False, "error": "not_report_eligible", "token_address": token}
```

Then call `_enqueue_candidate_locked(row, source="manual")` only for existing eligible board rows.

- [ ] **Step 6: Re-run live-monitor tests**

Run:

```bash
pytest dexscreen/tests/test_live_monitor.py -v
```

Expected: all live-monitor tests pass after updating any older tests that assumed promo/manual rows could enqueue.

---
### Task 4: Make Debot enrichment priority `max(kol_count, smart_wallet_count)`

**Files:**
- Modify: `dexscreen/tests/test_debot.py`
- Modify: `dexscreen/debot.py`
- Modify if imports need the new helper name: `dexscreen/eth_ignition_scan.py`, `dexscreen/live_monitor.py`, `dexscreen/eth_promo_scan.py`, `dexscreen/runner.py`

- [ ] **Step 1: Write failing tests that preserve KOL parsing and prevent fake smart-wallet mapping**

In `dexscreen/tests/test_debot.py`, update the existing wallet count test and add priority tests:

```python
def test_fetch_token_kol_snapshot_reads_kol_but_does_not_fake_smart_wallets() -> None:
    session = _FakeSession({"code": 0, "description": "success", "data": {"kol": 8, "kol_hold": 2}})
    client = DebotWebClient(session=session, base_url="https://app.debot.ai")

    out = client.fetch_token_kol_snapshot(chain="eth", token_address="0xAbC")

    assert out["kols"] == 8
    assert out["kol_hold_count"] == 2
    assert out["smart_wallet_count"] == 0
    assert out["report_priority_score"] == 8


def test_wallet_priority_tuple_uses_larger_of_kols_and_smart_wallets() -> None:
    from dexscreen.debot import kol_priority_tuple

    smart_heavy = {"kols": 3, "smart_wallet_count": 9, "report_priority_score": 9}
    kol_heavy = {"kols": 7, "smart_wallet_count": 1, "report_priority_score": 7}

    assert kol_priority_tuple(smart_heavy) < kol_priority_tuple(kol_heavy)
```

The function name can remain `kol_priority_tuple` for a smaller diff, but its semantics become wallet-priority semantics. If renaming to `wallet_priority_tuple`, keep a compatibility alias only if it avoids touching unrelated modules.

- [ ] **Step 2: Run Debot tests and confirm failures**

Run:

```bash
pytest dexscreen/tests/test_debot.py -v
```

Expected before implementation: missing `smart_wallet_count` / `report_priority_score`, and old priority still prefers `kol_hold_count`.

- [ ] **Step 3: Implement explicit count parsing in `debot.py`**

Keep the current endpoint:

```text
/api/dashboard/tab/wallet/count?chain=eth&token=<token>
```

For `code == 0`, parse:

```python
kols = _int(data.get("kol"))
kol_hold_count = _int(data.get("kol_hold"))
smart_wallet_count = _verified_smart_wallet_count(data)
report_priority_score = max(kols, smart_wallet_count)
```

Add a small helper with no broad guesswork:

```python
def _verified_smart_wallet_count(data: dict[str, Any]) -> int:
    return 0
```

If, during implementation, a real captured Debot payload clearly exposes a smart-wallet field, replace the helper with exactly that verified key and add a fixture test using the captured key. Do not infer smart wallets from `kol_hold`, `kolsHolds`, total holders, or any unrelated Debot rank statistic.

- [ ] **Step 4: Return consistent fields for login-required, error, and missing-token paths**

Every Debot enrichment result must include:

```python
{
    "kols": 0,
    "kol_hold_count": 0,
    "smart_wallet_count": 0,
    "report_priority_score": 0,
    "has_kol_holders": False,
    "debot_status": "...",
    "debot_url": "...",
}
```

`kol_hold_count` can remain for display/backward compatibility, but it is not the smart-wallet count.

- [ ] **Step 5: Replace priority tuple semantics**

Change `kol_priority_tuple(row)` to sort higher priority first using negative numbers because Python sorts ascending:

```python
def report_priority_score(row: dict[str, Any]) -> int:
    explicit = _int(row.get("report_priority_score"))
    if explicit:
        return explicit
    return max(_int(row.get("kols")), _int(row.get("smart_wallet_count")))


def kol_priority_tuple(row: dict[str, Any]) -> tuple[int, int, int]:
    score = report_priority_score(row)
    return (
        -score,
        -_int(row.get("kols")),
        -_int(row.get("smart_wallet_count")),
    )
```

This implements the user-approved priority rule:

```text
report_priority_score = max(kol_count, smart_wallet_count)
```

- [ ] **Step 6: Re-run Debot tests**

Run:

```bash
pytest dexscreen/tests/test_debot.py -v
```

Expected: PASS.

---

### Task 5: Sort report work by wallet priority first, then Dex strength

**Files:**
- Modify: `dexscreen/tests/test_eth_ignition_scan.py`
- Modify: `dexscreen/tests/test_live_monitor.py`
- Modify: `dexscreen/eth_ignition_scan.py`
- Modify: `dexscreen/live_monitor.py`

- [ ] **Step 1: Update ignition sorting tests**

Replace the old “active KOL holders” expectation with wallet priority:

```python
def test_sort_ignition_rows_prioritizes_wallet_priority_then_dex_strength() -> None:
    rows = [
        {"symbol": "LOW", "kols": 1, "smart_wallet_count": 0, "report_priority_score": 1, "m5_change_pct": 200.0, "volume_m5_usd": 999_999, "market_cap_usd": 20_000},
        {"symbol": "SMART", "kols": 2, "smart_wallet_count": 8, "report_priority_score": 8, "m5_change_pct": 16.0, "volume_m5_usd": 1, "market_cap_usd": 10_000},
        {"symbol": "KOL", "kols": 8, "smart_wallet_count": 1, "report_priority_score": 8, "m5_change_pct": 30.0, "volume_m5_usd": 2, "market_cap_usd": 12_000},
    ]

    assert [row["symbol"] for row in sort_ignition_rows(rows)] == ["KOL", "SMART", "LOW"]
```

This keeps wallet score first. On equal score, use KOL count, then smart-wallet count, then Dex strength.

- [ ] **Step 2: Update live monitor priority tests**

Change `test_report_priority_tuple_prioritizes_active_kol_holders()` to assert:

```python
def test_report_priority_tuple_prioritizes_eligible_wallet_priority_then_dex_strength() -> None:
    high_wallet = {
        "token_address": "0x1111111111111111111111111111111111111111",
        "report_eligible": True,
        "kols": 1,
        "smart_wallet_count": 9,
        "report_priority_score": 9,
        "m5_change_pct": 16.0,
        "m5_buys": 2,
        "liquidity_usd": 5_000,
        "market_cap_usd": 10_000,
        "latest_event_ts_ms": 100,
    }
    high_dex_low_wallet = {
        "token_address": "0x2222222222222222222222222222222222222222",
        "report_eligible": True,
        "kols": 0,
        "smart_wallet_count": 0,
        "report_priority_score": 0,
        "m5_change_pct": 99.0,
        "m5_buys": 20,
        "liquidity_usd": 100_000,
        "market_cap_usd": 1_000_000,
        "latest_event_ts_ms": 200,
    }

    assert report_priority_tuple(high_wallet) < report_priority_tuple(high_dex_low_wallet)
```

- [ ] **Step 3: Run the sorting tests and confirm failures**

Run:

```bash
pytest dexscreen/tests/test_eth_ignition_scan.py::test_sort_ignition_rows_prioritizes_wallet_priority_then_dex_strength dexscreen/tests/test_live_monitor.py::test_report_priority_tuple_prioritizes_eligible_wallet_priority_then_dex_strength -v
```

Expected before implementation: old `kol_hold_count` and source-order priority fail the new expectations.

- [ ] **Step 4: Update `sort_ignition_rows()` tie-breakers**

Use the updated Debot priority tuple first, then Dex strength:

```python
key=lambda row: kol_priority_tuple(row) + (
    -_float(row.get("m5_change_pct")),
    -_int(row.get("m5_buys")),
    -_float(row.get("liquidity_usd")),
    -_float(row.get("market_cap_usd")),
)
```

Do not include `volume_m5_usd` as an eligibility gate. It may remain a tie-breaker only if the team wants it, but the cleaner first pass is to prioritize real gate fields.

- [ ] **Step 5: Update `live_monitor.report_priority_tuple()`**

Make ineligible rows sort after eligible rows on the board, but never rely on sorting as the queue gate:

```python
def report_priority_tuple(row: dict[str, Any]) -> tuple[Any, ...]:
    eligibility_order = 0 if bool(row.get("report_eligible")) else 1
    return (
        eligibility_order,
        *kol_priority_tuple(row),
        -safe_float(row.get("m5_change_pct")),
        -safe_int(row.get("m5_buys")),
        -safe_float(row.get("liquidity_usd")),
        -safe_float(row.get("market_cap_usd")),
        -safe_int(row.get("latest_event_ts_ms")),
    )
```

Remove the old promo-first `source_order` from report priority. Promo can enrich context but must not outrank Dex ignition report eligibility.

- [ ] **Step 6: Re-run sorting tests**

Run:

```bash
pytest dexscreen/tests/test_eth_ignition_scan.py dexscreen/tests/test_live_monitor.py -v
```

Expected: PASS.

---
### Task 6: Inject the Dex gate and wallet priority into report context/prompt

**Files:**
- Modify: `dexscreen/tests/test_live_monitor.py`
- Modify: `dexscreen/live_monitor.py`

- [ ] **Step 1: Add a failing prompt/context test**

Add a small unit test around `build_report_prompt()` or the summary construction in `generate_report_run()` if you extract summary construction into a helper. Prefer extracting this tiny helper because it makes the behavior testable without running Codex:

```python
def test_build_report_summary_includes_dex_gate_and_wallet_priority() -> None:
    from dexscreen.live_monitor import build_report_summary

    row = {
        "token_address": "0x3333333333333333333333333333333333333333",
        "latest_event_time": "2026-04-24T12:00:00+00:00",
        "latest_event_type": "ignition",
        "source_tags": ["ignition", "movers"],
        "report_eligible": True,
        "report_gate_source": "dex_ignition",
        "report_gate": {"price_change_m5_gt": 15.0},
        "market_cap_usd": 10_000,
        "liquidity_usd": 5_000,
        "m5_change_pct": 15.01,
        "m5_buys": 2,
        "kols": 4,
        "smart_wallet_count": 7,
        "report_priority_score": 7,
    }

    summary = build_report_summary(row)

    assert summary["report_eligible"] is True
    assert summary["report_gate_source"] == "dex_ignition"
    assert summary["report_gate"]["price_change_m5_gt"] == 15.0
    assert summary["smart_wallet_count"] == 7
    assert summary["report_priority_score"] == 7
```

- [ ] **Step 2: Run the targeted summary test and confirm failure**

Run:

```bash
pytest dexscreen/tests/test_live_monitor.py::test_build_report_summary_includes_dex_gate_and_wallet_priority -v
```

Expected before implementation: `build_report_summary` does not exist, or summary lacks gate/priority fields.

- [ ] **Step 3: Extract summary construction from `generate_report_run()`**

Move the current inline `summary = {...}` block into:

```python
def build_report_summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "alert_time_utc": row.get("latest_event_time") or iso_now(),
        "event_type": row.get("latest_event_type") or row.get("primary_source") or "live",
        "event_source": ",".join(row.get("source_tags") or []),
        "report_eligible": bool(row.get("report_eligible")),
        "report_gate_source": str(row.get("report_gate_source") or ""),
        "report_gate": row.get("report_gate") if isinstance(row.get("report_gate"), dict) else {},
        "market_cap_usd": safe_float(row.get("market_cap_usd")),
        "liquidity_usd": safe_float(row.get("liquidity_usd")),
        "m5_change_pct": safe_float(row.get("m5_change_pct")),
        "h1_change_pct": safe_float(row.get("h1_change_pct")),
        "one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
        "m5_buys": safe_int(row.get("m5_buys")),
        "m5_sells": safe_int(row.get("m5_sells")),
        "boost_amount": safe_int(row.get("boost_amount")),
        "boost_total_amount": safe_int(row.get("boost_total_amount")),
        "kols": safe_int(row.get("kols")),
        "kol_hold_count": safe_int(row.get("kol_hold_count")),
        "smart_wallet_count": safe_int(row.get("smart_wallet_count")),
        "report_priority_score": safe_int(row.get("report_priority_score")),
        "description": str(row.get("description") or "").strip(),
        "board_sources": row.get("source_tags") or [],
        "debot_url": row.get("debot_url") or "",
        "dex_url": row.get("url") or "",
    }
```

Then call `summary = build_report_summary(row)` in `generate_report_run()`.

- [ ] **Step 4: Update the prompt text to make trigger semantics explicit**

In `build_report_prompt()`, replace broad trigger wording with hard-gate language:

```text
监控触发:
- event_type: ignition
- event_source: DexScreener ETH 5m ignition hard gate
- report_eligible: true
- hard_gate: liquidity.usd >= 5000, priceChange.m5 > 15, marketCap/fdv >= 10000, txns.m5.buys >= 2
- context_sources: <promo/movers/etc if present>
- kols: <count>
- smart_wallet_count: <count>
- report_priority_score: max(kols, smart_wallet_count)
```

Keep promo, boost, profile update, and movers as context sections only. The prompt should explicitly tell the report writer that those sources cannot replace the Dex hard gate as the reason the report was generated.

- [ ] **Step 5: Re-run live-monitor tests**

Run:

```bash
pytest dexscreen/tests/test_live_monitor.py -v
```

Expected: PASS.

---

### Task 7: Update frontend and README copy to match the new source of truth

**Files:**
- Modify: `dexscreen/live_frontend.py`
- Modify: `dexscreen/README.md`

- [ ] **Step 1: Update frontend copy without changing the UI architecture**

In `render_live_index()`:

- Change the subtitle from broad “DexScreener Promo / Ignition / Movers · Debot KOL Priority” to wording like:

```text
DexScreener ETH 5m Ignition Gate · Promo/Movers Context · Debot KOL/Smart Priority
```

- Change the Generate button label from:

```text
Generate Visible
```

to:

```text
Generate Eligible
```

- Change the board helper text from broad auto-queue language to:

```text
仅 Dex ignition hard-gate 命中的行会自动排队；promo/movers 只作为上下文。
```

- Change the KOL column display from only “持有 / 总数” to include smart count and priority:

```javascript
<span class="strong">Priority ${Number(row.report_priority_score || 0)}</span>
<span class="muted">KOL ${Number(row.kols || 0)} · Smart ${Number(row.smart_wallet_count || 0)}</span>
```

Keep `kol_hold_count` if useful, but label it as KOL holders, not smart wallets.

- [ ] **Step 2: Update frontend enqueue feedback copy**

When `/api/enqueue-visible` returns skipped rows, the flash message should make clear that skipped can mean “not Dex eligible”. No new endpoint is needed.

- [ ] **Step 3: Update README scope**

In `dexscreen/README.md`, add a section:

```markdown
## ETH Dex ignition report gate

Reports are generated only for ETH DexScreener pairs that pass all hard-gate checks:

- `liquidity.usd >= 5_000`
- `priceChange.m5 > 15`
- `(marketCap or fdv) >= 10_000`
- `txns.m5.buys >= 2`

Promo, boost/profile-update, and 1m movers data remain visible as context but do not create reports by themselves. Debot is used only after the Dex hit to enrich KOL / smart-wallet priority; Debot is not a discovery source.
```

- [ ] **Step 4: No separate frontend test is required unless the project already has one**

This frontend is generated as a static Python string and currently has no browser test. Keep this task to copy/schema changes and verify by running live-monitor tests plus a manual smoke if desired.

---

### Task 8: Final verification and real Dex smoke test

**Files:**
- No new files unless tests require fixtures.
- Verify touched files only.

- [ ] **Step 1: Run targeted tests for the changed behavior**

Run:

```bash
pytest dexscreen/tests/test_eth_ignition_scan.py dexscreen/tests/test_debot.py dexscreen/tests/test_live_monitor.py -v
```

Expected: PASS.

- [ ] **Step 2: Run the full dexscreen test suite**

Run:

```bash
pytest dexscreen/tests -v
```

Expected: PASS.

- [ ] **Step 3: Run a real DexScreener smoke scan without generating reports**

Run:

```bash
python -m dexscreen.eth_ignition_scan --max-pairs 10 --include-fetched --output /tmp/eth_ignition_gate_smoke.json
```

Expected:

- Command exits 0 unless DexScreener/network is unavailable.
- Printed `source_url` contains `min5MChg=15` and `min5MBuys=2`.
- Output JSON contains thresholds with `min_m5_change: 15.0`, `min_market_cap: 10000`, `min_liquidity: 5000`, `min_m5_buys: 2`.
- Every row in `matches` has `report_eligible: true`.
- Rows in `fetched` that do not pass the gate are not report-eligible.

- [ ] **Step 4: If the smoke scan finds matches, inspect eligibility quickly**

Run:

```bash
python - <<'PY'
import json
from pathlib import Path
payload = json.loads(Path('/tmp/eth_ignition_gate_smoke.json').read_text())
for row in payload.get('matches', []):
    assert row.get('report_eligible') is True, row
    assert float(row.get('liquidity_usd') or 0) >= 5000, row
    assert float(row.get('m5_change_pct') or 0) > 15, row
    assert float(row.get('market_cap_usd') or 0) >= 10000, row
    assert int(row.get('m5_buys') or 0) >= 2, row
print({'matches': len(payload.get('matches', [])), 'fetched': len(payload.get('fetched', []))})
PY
```

Expected: prints counts and raises no assertion.

- [ ] **Step 5: Run a live-monitor dry start only if safe in the current environment**

If no production monitor is already running on the same port, start it briefly and open `/api/live`:

```bash
python -m dexscreen.live_monitor --config dexscreen/config.example.json --scan-interval-sec 60 --report-concurrency 1 --auto-enqueue-limit 5
```

Expected after first scan:

- Board may include promo/movers/ignition context rows.
- Queue only grows for rows with `report_eligible=true`.
- Manual enqueue for a random token returns `not_report_eligible`.

Stop the process after verification.

---

## Implementation notes and risk controls

- Keep ETH-only scope. Do not add BSC/Solana behavior in this change.
- Do not revive Debot `new/completing/completed/completed_history` stage semantics. DexScreener has no equivalent stage model for this workflow.
- Do not use `volume.m5` as a gate.
- Do not use Debot as a discovery source.
- Do not let manual enqueue bypass the hard gate.
- Do not silently map `kol_hold_count` or `kolsHolds` to smart wallets. Only a verified Debot smart-wallet payload key may populate `smart_wallet_count`.
- Keep changes small and direct. Avoid broad compatibility layers, fallback-heavy parsing, or large refactors.
- If a test reveals an older assumption that promo/movers can generate reports, update that assumption to context-only behavior rather than preserving the old report path.
