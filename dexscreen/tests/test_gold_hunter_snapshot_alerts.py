from dexscreen.gold_hunter_snapshot_alerts import build_snapshot_gold_alerts


def test_build_snapshot_gold_alerts_keeps_one_best_alert_per_pair() -> None:
    rows = [
        {
            "source": "snapshot_scan",
            "coverage_status": "FN",
            "achiever_id": "1h_2x:0xpair:1000",
            "token_address": "0xtoken",
            "pair_address": "0xpair",
            "symbol": "MOON",
            "reference_ts": 1_000,
            "reference_mc": 20_000.0,
            "hit_ts": 1_300,
            "hit_path": "1h_2x",
            "peak_mc_1h": 200_000.0,
            "peak_mc_6h": 200_000.0,
        },
        {
            "source": "snapshot_scan",
            "coverage_status": "FN",
            "achiever_id": "1h_2x:0xpair:900",
            "token_address": "0xtoken",
            "pair_address": "0xpair",
            "symbol": "MOON",
            "reference_ts": 900,
            "reference_mc": 10_000.0,
            "hit_ts": 1_300,
            "hit_path": "1h_2x",
            "peak_mc_1h": 200_000.0,
            "peak_mc_6h": 200_000.0,
        },
    ]

    alerts = build_snapshot_gold_alerts(rows)

    assert len(alerts) == 1
    assert alerts[0]["achiever_id"] == "1h_2x:0xpair:900"
    assert alerts[0]["gain_x"] == 20.0


def test_build_snapshot_gold_alerts_keeps_one_best_alert_per_token_across_pairs() -> None:
    rows = [
        {
            "source": "snapshot_scan",
            "coverage_status": "FN",
            "achiever_id": "1h_2x:0xpaira:1000",
            "token_address": "0xtoken",
            "pair_address": "0xpaira",
            "symbol": "MOON",
            "reference_ts": 1_000,
            "reference_mc": 50_000.0,
            "hit_ts": 1_300,
            "hit_path": "1h_2x",
            "peak_mc_1h": 250_000.0,
            "peak_mc_6h": 250_000.0,
        },
        {
            "source": "snapshot_scan",
            "coverage_status": "FN",
            "achiever_id": "1h_2x:0xpairb:900",
            "token_address": "0xtoken",
            "pair_address": "0xpairb",
            "symbol": "MOON",
            "reference_ts": 900,
            "reference_mc": 10_000.0,
            "hit_ts": 1_300,
            "hit_path": "1h_2x",
            "peak_mc_1h": 250_000.0,
            "peak_mc_6h": 250_000.0,
        },
    ]

    alerts = build_snapshot_gold_alerts(rows)

    assert len(alerts) == 1
    assert alerts[0]["pair_address"] == "0xpairb"
    assert alerts[0]["gain_x"] == 25.0
