from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dexscreen.detectors.old_coin_revival import OldCoinRevivalConfig


@dataclass(slots=True)
class DexscreenConfig:
    rpc_url: str
    db_path: Path
    jsonl_path: Path
    movers_output_path: Path = Path("dexscreen/output/movers_latest.json")
    poll_interval_seconds: int = 60
    block_chunk_size: int = 2_000
    enable_uniswap_v2: bool = True
    enable_uniswap_v3: bool = True
    enable_sushiswap_v2: bool = True
    movers_source_pair_limit: int = 100
    movers_lookback_seconds: int = 60
    movers_age_tolerance_seconds: int = 60
    movers_top_k: int = 20
    movers_min_liquidity_usd: float = 10_000.0
    movers_min_volume_m5_usd: float = 0.0
    movers_min_market_cap_usd: float = 0.0
    movers_max_market_cap_usd: float | None = 100_000_000.0
    movers_min_diff_pct: float = 0.0
    old_coin_revival: OldCoinRevivalConfig = field(default_factory=OldCoinRevivalConfig)

    @classmethod
    def from_file(cls, path: str | Path) -> "DexscreenConfig":
        data: dict[str, Any] = json.loads(Path(path).read_text())
        old = data.get("old_coin_revival") or {}
        return cls(
            rpc_url=str(data["rpc_url"]),
            db_path=Path(data.get("db_path", "dexscreen/output/dexscreen.db")),
            jsonl_path=Path(data.get("jsonl_path", "dexscreen/output/alerts.jsonl")),
            movers_output_path=Path(data.get("movers_output_path", "dexscreen/output/movers_latest.json")),
            poll_interval_seconds=int(data.get("poll_interval_seconds", 60)),
            block_chunk_size=int(data.get("block_chunk_size", 2_000)),
            enable_uniswap_v2=bool(data.get("enable_uniswap_v2", True)),
            enable_uniswap_v3=bool(data.get("enable_uniswap_v3", True)),
            enable_sushiswap_v2=bool(data.get("enable_sushiswap_v2", True)),
            movers_source_pair_limit=int(data.get("movers_source_pair_limit", 100)),
            movers_lookback_seconds=int(data.get("movers_lookback_seconds", 60)),
            movers_age_tolerance_seconds=int(data.get("movers_age_tolerance_seconds", 60)),
            movers_top_k=int(data.get("movers_top_k", 20)),
            movers_min_liquidity_usd=float(data.get("movers_min_liquidity_usd", 10_000.0)),
            movers_min_volume_m5_usd=float(data.get("movers_min_volume_m5_usd", 0.0)),
            movers_min_market_cap_usd=float(data.get("movers_min_market_cap_usd", 0.0)),
            movers_max_market_cap_usd=(
                float(data["movers_max_market_cap_usd"])
                if data.get("movers_max_market_cap_usd") is not None
                else None
            ),
            movers_min_diff_pct=float(data.get("movers_min_diff_pct", 0.0)),
            old_coin_revival=OldCoinRevivalConfig(
                min_pair_age_days=int(old.get("min_pair_age_days", 180)),
                min_market_cap_usd=float(old.get("min_market_cap_usd", 100_000)),
                min_rolling_5m_volume_usd=float(old.get("min_rolling_5m_volume_usd", 15_000)),
                min_rolling_5m_return_pct=float(old.get("min_rolling_5m_return_pct", 20.0)),
                min_breakout_pct=float(old.get("min_breakout_pct", 2.0)),
            ),
        )
