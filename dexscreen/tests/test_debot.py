from __future__ import annotations

import threading
import time

from dexscreen.debot import DebotWebClient, enrich_rows_with_debot_kol, kol_priority_tuple


class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


class _FakeSession:
    def __init__(self, payload: dict | list[dict]) -> None:
        self.payloads = list(payload) if isinstance(payload, list) else [payload]
        self.requested_url = ""
        self.requested_urls: list[str] = []

    def get(self, url: str, timeout: float = 0):
        self.requested_url = url
        self.requested_urls.append(url)
        payload = self.payloads.pop(0) if self.payloads else {}
        return _FakeResponse(payload)


def test_fetch_token_kol_snapshot_reads_wallet_count_payload() -> None:
    session = _FakeSession(
        [
            {"code": 0, "description": "success", "data": {"kol": 8, "kol_hold": 2}},
            {"code": 0, "description": "success", "data": {"holders": 194}},
        ]
    )
    client = DebotWebClient(session=session, base_url="https://app.debot.ai")

    out = client.fetch_token_kol_snapshot(chain="eth", token_address="0xAbC")

    assert session.requested_urls == [
        "https://app.debot.ai/api/dashboard/tab/wallet/count?chain=eth&token=0xAbC"
        ,
        "https://app.debot.ai/api/dashboard/token/market/metrics?chain=eth&token=0xAbC",
    ]
    assert out["kols"] == 8
    assert out["kol_hold_count"] == 2
    assert out["holder_count"] == 194
    assert out["smart_wallet_count"] == 0
    assert out["report_priority_score"] == 8
    assert out["has_kol_holders"] is True
    assert out["debot_status"] == "ok"
    assert out["debot_url"] == "https://app.debot.ai/token/eth/0xAbC"


def test_fetch_token_kol_snapshot_marks_login_required_when_web_session_missing() -> None:
    session = _FakeSession(
        [
            {"code": 101, "message": "未登录", "data": None},
            {"code": 101, "message": "未登录", "data": None},
        ]
    )
    client = DebotWebClient(session=session, base_url="https://app.debot.ai")

    out = client.fetch_token_kol_snapshot(chain="eth", token_address="0xAbC")

    assert out["kols"] == 0
    assert out["kol_hold_count"] == 0
    assert out["smart_wallet_count"] == 0
    assert out["holder_count"] is None
    assert out["report_priority_score"] == 0
    assert out["has_kol_holders"] is False
    assert out["debot_status"] == "login_required"


def test_fetch_token_holder_count_reads_market_metrics_payload() -> None:
    session = _FakeSession({"code": 0, "description": "success", "data": {"holders": 101}})
    client = DebotWebClient(session=session, base_url="https://app.debot.ai")

    out = client.fetch_token_holder_count(chain="eth", token_address="0xAbC")

    assert session.requested_url == (
        "https://app.debot.ai/api/dashboard/token/market/metrics?chain=eth&token=0xAbC"
    )
    assert out == 101


def test_fetch_token_holder_count_returns_none_when_missing_or_login_required() -> None:
    session = _FakeSession({"code": 101, "message": "未登录", "data": None})
    client = DebotWebClient(session=session, base_url="https://app.debot.ai")

    assert client.fetch_token_holder_count(chain="eth", token_address="0xAbC") is None


def test_wallet_priority_tuple_uses_larger_of_kols_and_smart_wallets() -> None:
    smart_heavy = {"kols": 3, "smart_wallet_count": 9, "report_priority_score": 9}
    kol_heavy = {"kols": 7, "smart_wallet_count": 1, "report_priority_score": 7}

    assert kol_priority_tuple(smart_heavy) < kol_priority_tuple(kol_heavy)


def test_enrich_rows_with_debot_kol_caps_concurrency_at_five() -> None:
    rows = [{"token": f"0x{i:040x}"} for i in range(7)]
    state = {"active": 0, "peak": 0}
    lock = threading.Lock()

    class FakeClient:
        def fetch_token_kol_snapshot(self, *, chain: str, token_address: str) -> dict:
            with lock:
                state["active"] += 1
                state["peak"] = max(state["peak"], state["active"])
            time.sleep(0.05)
            with lock:
                state["active"] -= 1
            return {
                "kols": 1,
                "kol_hold_count": 1,
                "holder_count": 101,
                "has_kol_holders": True,
                "debot_status": "ok",
                "debot_url": f"https://app.debot.ai/token/eth/{token_address}",
            }

    out = enrich_rows_with_debot_kol(rows, chain="eth", token_key="token", client=FakeClient(), max_workers=99)

    assert len(out) == 7
    assert state["peak"] == 5
    assert all(row["has_kol_holders"] for row in out)
