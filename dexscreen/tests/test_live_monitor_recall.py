from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_extract_token_address_supports_plain_and_urls() -> None:
    assert extract_token_address(PROMO_TOKEN) == PROMO_TOKEN
    assert (
        extract_token_address(f"https://app.debot.ai/token/eth/{PROMO_TOKEN}")
        == PROMO_TOKEN
    )
    assert (
        extract_token_address(f"https://dexscreener.com/ethereum/{PROMO_TOKEN}")
        == PROMO_TOKEN
    )
    assert extract_token_address("not-a-token") == ""

def test_build_live_gainer_recall_counts_prior_low_mc_alert_as_hit(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x1111111111111111111111111111111111111111"
    pool = "0x2222222222222222222222222222222222222222"
    _insert_recall_snapshot(store, pool=pool, token=token, ts=900, market_cap=40_000.0, h6_change=80.0)
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1200, market_cap=220_000.0, h6_change=1_000.0)
    store.record_alert(
        detector="ENTER_100",
        pool_address=pool,
        token_address=token,
        trigger_ts=950,
        market_cap_usd=40_000.0,
        payload={"symbol": "MOON", "holder_count": 150},
    )

    recall = build_live_gainer_recall(
        [
            {
                "token_address": token,
                "pair_address": pool,
                "symbol": "MOON",
                "market_cap_usd": 200_000.0,
                "h6_change_pct": 1_000.0,
                "holder_count": 150,
                "debot_url": f"https://app.debot.ai/token/eth/{token}",
            }
        ],
        store=store,
        current_ts=1200,
    )

    assert recall["total_candidates"] == 1
    assert recall["hit_count"] == 1
    assert recall["recall_pct"] == 100.0
    hit = recall["hits"][0]
    assert hit["symbol"] == "MOON"
    assert hit["debot_url"] == f"https://app.debot.ai/token/eth/{token}"
    assert hit["alert_market_cap_usd"] == 40_000.0
    assert hit["reference_market_cap_usd"] == 220_000.0
    assert hit["alert_to_reference_mc_ratio"] == 0.181818
    assert hit["status"] == "hit_prior_low_mc_alert_before_first_100pct"
    assert hit["alert_detector"] == "ENTER_100"
    assert hit["first_snapshot_ts"] == 900
    assert hit["first_snapshot_market_cap_usd"] == 40_000.0
    assert hit["first_100k_ts"] == 1200
    assert hit["first_100k_market_cap_usd"] == 220_000.0

def test_build_live_gainer_recall_uses_later_low_mc_alert_before_peak(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    pool = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    _insert_recall_snapshot(store, pool=pool, token=token, ts=900, market_cap=60_000.0, h6_change=80.0)
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1150, market_cap=80_000.0, h6_change=300.0)
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1200, market_cap=220_000.0, h6_change=1_000.0)
    store.record_alert(
        detector="LATE_GOLD_WATCH",
        pool_address=pool,
        token_address=token,
        trigger_ts=950,
        market_cap_usd=90_000.0,
        payload={"symbol": "MOON", "holder_count": 150},
    )
    store.record_alert(
        detector="ENTER_100",
        pool_address=pool,
        token_address=token,
        trigger_ts=1100,
        market_cap_usd=18_000.0,
        payload={"symbol": "MOON", "holder_count": 150},
    )

    recall = build_live_gainer_recall(
        [
            {
                "token_address": token,
                "pair_address": pool,
                "symbol": "MOON",
                "market_cap_usd": 200_000.0,
                "h6_change_pct": 1_000.0,
                "holder_count": 150,
            }
        ],
        store=store,
        current_ts=1200,
    )

    assert recall["hit_count"] == 1
    hit = recall["hits"][0]
    assert hit["alert_detector"] == "ENTER_100"
    assert hit["alert_market_cap_usd"] == 18_000.0
    assert hit["alert_to_reference_mc_ratio"] == 0.081818

def test_build_live_gainer_recall_counts_low_mc_alert_after_first_100pct_when_before_peak(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xabababababababababababababababababababab"
    pool = "0xcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd"
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1_000, market_cap=7_000.0, h6_change=120.0)
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1_200, market_cap=180_000.0, h6_change=900.0)
    store.record_alert(
        detector="ENTER_100",
        pool_address=pool,
        token_address=token,
        trigger_ts=1_100,
        market_cap_usd=12_000.0,
        payload={"symbol": "LATELOW", "holder_count": 180},
    )

    recall = build_live_gainer_recall(
        [
            {
                "token_address": token,
                "pair_address": pool,
                "symbol": "LATELOW",
                "market_cap_usd": 120_000.0,
                "h6_change_pct": 900.0,
                "holder_count": 180,
            }
        ],
        store=store,
        current_ts=1_200,
    )

    assert recall["hit_count"] == 1
    assert recall["miss_count"] == 0
    hit = recall["hits"][0]
    assert hit["alert_detector"] == "ENTER_100"
    assert hit["alert_market_cap_usd"] == 12_000.0
    assert hit["first_100pct_ts"] == 1_000
    assert hit["alert_to_reference_mc_ratio"] == 0.066667
    assert hit["status"] == "hit_low_mc_alert_before_reference_peak"

def test_build_live_gainer_recall_counts_formal_low_mc_alert_within_first_100_scan_grace(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xbabababababababababababababababababababa"
    pool = "0xdededededededededededededededededededede"
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1_000, market_cap=8_000.0, h6_change=130.0)
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1_200, market_cap=180_000.0, h6_change=900.0)
    store.record_alert(
        detector="ENTER_100",
        pool_address=pool,
        token_address=token,
        trigger_ts=1_050,
        market_cap_usd=8_500.0,
        payload={"symbol": "SKEW", "holder_count": 160},
    )

    recall = build_live_gainer_recall(
        [
            {
                "token_address": token,
                "pair_address": pool,
                "symbol": "SKEW",
                "market_cap_usd": 150_000.0,
                "h6_change_pct": 900.0,
                "holder_count": 160,
            }
        ],
        store=store,
        current_ts=1_200,
    )

    assert recall["hit_count"] == 1
    hit = recall["hits"][0]
    assert hit["alert_detector"] == "ENTER_100"
    assert hit["alert_market_cap_usd"] == 8_500.0
    assert hit["first_100pct_ts"] == 1_000
    assert hit["first_100pct_alert_grace_sec"] == 60
    assert hit["status"] == "hit_prior_low_mc_alert_before_first_100pct"

def test_build_live_gainer_recall_ignores_pre_holder_watch_before_first_100pct(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xefefefefefefefefefefefefefefefefefefefef"
    pool = "0x1212121212121212121212121212121212121212"
    _insert_recall_snapshot(store, pool=pool, token=token, ts=900, market_cap=8_000.0, h6_change=80.0, holder_count=42)
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1_000, market_cap=28_000.0, h6_change=150.0, holder_count=120)
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1_200, market_cap=160_000.0, h6_change=600.0, holder_count=180)
    store.record_alert(
        detector="PRE_HOLDER_GOLD_WATCH",
        pool_address=pool,
        token_address=token,
        trigger_ts=900,
        market_cap_usd=8_000.0,
        payload={"symbol": "PREMOON", "holder_count": 42},
    )

    recall = build_live_gainer_recall(
        [
            {
                "token_address": token,
                "pair_address": pool,
                "symbol": "PREMOON",
                "market_cap_usd": 150_000.0,
                "h6_change_pct": 600.0,
                "holder_count": 180,
            }
        ],
        store=store,
        current_ts=1_200,
    )

    assert recall["hit_count"] == 0
    assert recall["miss_count"] == 1
    miss = recall["misses"][0]
    assert miss["alert_detector"] == ""
    assert miss["alert_market_cap_usd"] == 0.0
    assert miss["first_100pct_ts"] == 1_000
    assert miss["status"] == "miss_no_alert"

def test_build_live_gainer_recall_rejects_low_mc_alert_after_peak(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xcccccccccccccccccccccccccccccccccccccccc"
    pool = "0xdddddddddddddddddddddddddddddddddddddddd"
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1000, market_cap=220_000.0, h6_change=1_000.0)
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1200, market_cap=80_000.0, h6_change=300.0)
    store.record_alert(
        detector="ENTER_100",
        pool_address=pool,
        token_address=token,
        trigger_ts=1100,
        market_cap_usd=18_000.0,
        payload={"symbol": "MOON", "holder_count": 150},
    )

    recall = build_live_gainer_recall(
        [
            {
                "token_address": token,
                "pair_address": pool,
                "symbol": "MOON",
                "market_cap_usd": 80_000.0,
                "h6_change_pct": 300.0,
                "holder_count": 150,
            }
        ],
        store=store,
        current_ts=1200,
    )

    assert recall["hit_count"] == 0
    assert recall["miss_count"] == 1
    miss = recall["misses"][0]
    assert miss["alert_detector"] == "ENTER_100"
    assert miss["alert_market_cap_usd"] == 18_000.0
    assert miss["status"] == "miss_low_mc_alert_after_reference_peak"

def test_build_live_gainer_recall_excludes_sub_100k_reference_mc_candidates(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
    pool = "0xffffffffffffffffffffffffffffffffffffffff"
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1000, market_cap=90_000.0, h6_change=500.0)
    store.record_alert(
        detector="ENTER_100",
        pool_address=pool,
        token_address=token,
        trigger_ts=900,
        market_cap_usd=10_000.0,
        payload={"symbol": "SMALL", "holder_count": 150},
    )

    recall = build_live_gainer_recall(
        [
            {
                "token_address": token,
                "pair_address": pool,
                "symbol": "SMALL",
                "market_cap_usd": 80_000.0,
                "h6_change_pct": 500.0,
                "holder_count": 150,
            }
        ],
        store=store,
        current_ts=1000,
    )

    assert recall["total_candidates"] == 0
    assert recall["hit_count"] == 0
    assert recall["miss_count"] == 0

def test_build_live_gainer_recall_counts_high_mc_or_missing_alert_as_miss(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    late_token = "0x3333333333333333333333333333333333333333"
    missing_token = "0x4444444444444444444444444444444444444444"
    late_pool = "0x5555555555555555555555555555555555555555"
    missing_pool = "0x6666666666666666666666666666666666666666"
    _insert_recall_snapshot(store, pool=late_pool, token=late_token, ts=1000, market_cap=120_000.0, h6_change=300.0)
    _insert_recall_snapshot(store, pool=missing_pool, token=missing_token, ts=1000, market_cap=180_000.0, h6_change=500.0)
    store.record_alert(
        detector="ENTER_100",
        pool_address=late_pool,
        token_address=late_token,
        trigger_ts=1010,
        market_cap_usd=110_000.0,
        payload={"symbol": "LATE", "holder_count": 160},
    )

    recall = build_live_gainer_recall(
        [
            {
                "token_address": late_token,
                "pair_address": late_pool,
                "symbol": "LATE",
                "market_cap_usd": 120_000.0,
                "h6_change_pct": 300.0,
                "holder_count": 160,
            },
            {
                "token_address": missing_token,
                "pair_address": missing_pool,
                "symbol": "MISS",
                "market_cap_usd": 180_000.0,
                "h6_change_pct": 500.0,
                "holder_count": 180,
            },
        ],
        store=store,
        current_ts=1100,
    )

    assert recall["total_candidates"] == 2
    assert recall["hit_count"] == 0
    assert recall["miss_count"] == 2
    assert recall["recall_pct"] == 0.0
    statuses = {row["symbol"]: row["status"] for row in recall["misses"]}
    assert statuses == {
        "LATE": "miss_alert_mc_gt_20pct_of_reference",
        "MISS": "miss_no_alert",
    }
