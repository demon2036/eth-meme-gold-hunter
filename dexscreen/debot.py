from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import browser_cookie3
import requests

DEFAULT_DEBOT_BASE_URL = "https://app.debot.ai"
DEFAULT_MAX_ENRICH_WORKERS = 5
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, text/plain, */*",
    "Origin": DEFAULT_DEBOT_BASE_URL,
}


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _optional_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return None


def _verified_smart_wallet_count(data: dict[str, Any]) -> int:
    return 0


def report_priority_score(row: dict[str, Any]) -> int:
    explicit = _int(row.get("report_priority_score"))
    if explicit:
        return explicit
    return max(_int(row.get("kols")), _int(row.get("smart_wallet_count")))


def build_debot_token_url(*, chain: str, token_address: str, base_url: str = DEFAULT_DEBOT_BASE_URL) -> str:
    clean_chain = str(chain or "").strip().lower()
    clean_token = str(token_address or "").strip()
    return f"{str(base_url).rstrip('/')}/token/{clean_chain}/{clean_token}"


class DebotWebClient:
    def __init__(self, *, session: requests.Session | None = None, base_url: str = DEFAULT_DEBOT_BASE_URL) -> None:
        self.base_url = str(base_url).rstrip("/")
        self.session = session or requests.Session()
        headers = getattr(self.session, "headers", None)
        if hasattr(headers, "update"):
            headers.update(DEFAULT_HEADERS)
        if session is None:
            self.session.cookies = browser_cookie3.chrome(domain_name="debot.ai")

    def fetch_token_kol_snapshot(self, *, chain: str, token_address: str) -> dict[str, Any]:
        response = self.session.get(
            f"{self.base_url}/api/dashboard/tab/wallet/count?chain={str(chain).strip().lower()}&token={str(token_address).strip()}",
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        code = _int(payload.get("code", -1))
        if code == 0:
            data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
            kols = _int(data.get("kol"))
            kol_hold_count = _int(data.get("kol_hold"))
            smart_wallet_count = _verified_smart_wallet_count(data)
            status = "ok"
        elif code == 101:
            kols = 0
            kol_hold_count = 0
            smart_wallet_count = 0
            status = "login_required"
        else:
            kols = 0
            kol_hold_count = 0
            smart_wallet_count = 0
            status = "error"
        holder_count = self.fetch_token_holder_count(chain=chain, token_address=token_address)
        priority_score = max(kols, smart_wallet_count)
        return {
            "kols": kols,
            "kol_hold_count": kol_hold_count,
            "holder_count": holder_count,
            "smart_wallet_count": smart_wallet_count,
            "report_priority_score": priority_score,
            "has_kol_holders": kol_hold_count > 0,
            "debot_status": status,
            "debot_url": build_debot_token_url(chain=chain, token_address=token_address, base_url=self.base_url),
        }

    def fetch_token_holder_count(self, *, chain: str, token_address: str) -> int | None:
        response = self.session.get(
            f"{self.base_url}/api/dashboard/token/market/metrics?chain={str(chain).strip().lower()}&token={str(token_address).strip()}",
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        if _int(payload.get("code", -1)) != 0:
            return None
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        return _optional_int(data.get("holders"))


def enrich_rows_with_debot_kol(
    rows: list[dict[str, Any]],
    *,
    chain: str,
    token_key: str,
    client: DebotWebClient | Any | None = None,
    max_workers: int = DEFAULT_MAX_ENRICH_WORKERS,
) -> list[dict[str, Any]]:
    if not rows:
        return []
    debot_client = client or DebotWebClient()
    workers = max(1, min(int(max_workers or DEFAULT_MAX_ENRICH_WORKERS), DEFAULT_MAX_ENRICH_WORKERS, len(rows)))
    enriched: list[dict[str, Any] | None] = [None] * len(rows)

    def _enrich(index: int, row: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        token_address = str(row.get(token_key) or "").strip()
        base = dict(row)
        if not token_address:
            base.update(
                {
                    "kols": 0,
                    "kol_hold_count": 0,
                    "holder_count": None,
                    "smart_wallet_count": 0,
                    "report_priority_score": 0,
                    "has_kol_holders": False,
                    "debot_status": "missing_token",
                    "debot_url": "",
                }
            )
            return index, base
        base.update(debot_client.fetch_token_kol_snapshot(chain=chain, token_address=token_address))
        base.setdefault("smart_wallet_count", 0)
        base.setdefault("report_priority_score", report_priority_score(base))
        return index, base

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_enrich, index, row) for index, row in enumerate(rows)]
        for future in as_completed(futures):
            index, value = future.result()
            enriched[index] = value
    return [row for row in enriched if row is not None]


def kol_priority_tuple(row: dict[str, Any]) -> tuple[int, int, int]:
    priority_score = report_priority_score(row)
    return (
        -priority_score,
        -_int(row.get("kols")),
        -_int(row.get("smart_wallet_count")),
    )
