from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_build_report_prompt_prioritizes_same_day_catalyst_scan() -> None:
    row = {
        "symbol": "DU",
        "name": "DeFi United Fund",
        "token_address": IGNITION_TOKEN,
        "url": "https://dexscreener.com/ethereum/0x6b972795ddc1759c7d3332faab972b96aeac3fb8",
    }
    summary = {
        "alert_time_utc": "2026-04-24T16:45:41+00:00",
        "event_type": "dex_ignition",
        "report_gate": {},
    }

    prompt = build_report_prompt(row, summary, {}, {}, {})

    assert "event_date_utc: 2026-04-24" in prompt
    assert "event_date_search_text: April 24, 2026" in prompt
    assert "T0-6h 到 T0+30m" in prompt
    assert "不要先泛搜旧叙事" in prompt
    assert "如果 T0-60m 没有新公告，不要立刻判定“无催化”" in prompt
    assert "09:17/09:34 PDT" in prompt
    assert "当日新增叙事扫描表" in prompt
    assert "第一性原理目标" in prompt
    assert "赚钱窗口" in prompt
    assert "ALERT:" in prompt
    assert "输出第一行必须是 `ALERT:`" in prompt
    assert "情绪触发点 / 传播路径 / 交易动作" in prompt
    assert "ENTER_SMALL" in prompt
    assert "WATCH" in prompt
    assert "AVOID" in prompt
    assert "第一行 `ALERT` 永远是 alert-time/T0 决策" in prompt
    assert "当前数小时后转弱只能写成 `当前复核: WATCH/AVOID`" in prompt
    assert "report_gate_source: dex_ignition" in prompt
    assert "进场三要素" in prompt
    assert "只有 launch plumbing 时不能给 ENTER" in prompt

def test_build_report_prompt_covers_local_date_and_relaunch_packaging() -> None:
    row = {
        "symbol": "SPIKE",
        "name": "Spike by Matt Furie",
        "token_address": "0xdb1f3bf45e3d6f4aa88c25432b2cd407963f952e",
        "url": "https://dexscreener.com/ethereum/0xa856dbce60acec97c61070ade4aefd9f0b44fd43",
    }
    summary = {
        "alert_time_utc": "2026-04-25T01:57:05+00:00",
        "event_type": "dex_ignition",
        "report_gate": {},
    }

    prompt = build_report_prompt(row, summary, {}, {}, {})

    assert "event_date_utc: 2026-04-25" in prompt
    assert "event_date_us_pacific: 2026-04-24" in prompt
    assert "event_date_us_pacific_search_text: April 24, 2026" in prompt
    assert "若 event_date_utc 与 event_date_us_pacific 不同，必须两天都搜" in prompt
    assert "同日新包装/迁移/重发射扫描" in prompt
    assert "X 账号创建/置顶帖" in prompt
    assert "Telegram 频道创建/首帖" in prompt
    assert "官网 last-modified" in prompt
    assert "Dex tokenProfile paymentTimestamp" in prompt
    assert "api.fxtwitter.com" in prompt
    assert "pinned_tweet_ids_str" in prompt
    assert "api.fxtwitter.com/<handle>/status/<tweet_id>" in prompt
    assert "curl -sL --max-time 12 -A 'Mozilla/5.0' 'https://x.com/<handle>'" in prompt
    assert "r.jina.ai/http://x.com/<handle>` 只能作备用" in prompt
    assert "X_status_unresolved" in prompt
    assert "t.me/s/<channel>" in prompt
    assert "self_launch/baseline_only" in prompt
    assert "不是叙事本体" in prompt
    assert "市场在买什么概念" in prompt
    assert "pairCreatedAt / tokenProfile / 官方 now live / 官网 CA" in prompt
    assert "只能作为 baseline/timeline" in prompt
    assert "CA call 是扩散证据，不是叙事本体" in prompt
    assert "官方发 CA 所以涨" in prompt
    assert "某账号贴 CA 所以涨" in prompt
    assert "hasn’t posted" in prompt
    assert "LIVE on Ethereum" in prompt
    assert "SPIKE / Spike by Matt Furie" in prompt
    assert "old IP / old chain" in prompt
    assert "First Matt Furie Character Created" in prompt
    assert "如果只有官方上线链条、没有第三方可交易扩散，不能给 `ENTER_SMALL`" in prompt

def test_build_report_prompt_forces_ca_first_twelve_minute_search() -> None:
    token = "0xdb1f3bf45e3d6f4aa88c25432b2cd407963f952e"
    row = {
        "symbol": "SPIKE",
        "name": "Spike by Matt Furie",
        "token_address": token.upper(),
        "url": "https://dexscreener.com/ethereum/0xa856dbce60acec97c61070ade4aefd9f0b44fd43",
    }
    summary = {
        "alert_time_utc": "2026-04-25T01:57:05+00:00",
        "event_type": "dex_ignition",
        "report_gate": {},
    }

    prompt = build_report_prompt(row, summary, {}, {}, {})

    assert "12 分钟硬上限" in prompt
    assert "前 90 秒" in prompt
    assert "CA-first" in prompt
    assert token in prompt
    assert token.upper() in prompt
    assert "0xdb1f3bf4" in prompt
    assert "db1f3bf45" in prompt
    assert '"0xdb1f3bf45e3d6f4aa88c25432b2cd407963f952e"' in prompt
    assert "CA_call/distribution" in prompt
    assert "narrative_driver/direct_catalyst" in prompt
    assert "CA_same_day_amplifier" in prompt
    assert "self_launch" in prompt
    assert "no CA call found within budget" in prompt
    assert "api.fxtwitter.com" in prompt
    assert "最多 12 个外部请求" in prompt
    assert "不要反复打开 X search 登录页" in prompt
    assert "x_ca_search_prefetch.json" in prompt
    assert "authenticated X search" in prompt
    assert "r.jina.ai/http://x.com/search" in prompt
    assert "有人贴 CA”本身" in prompt
    assert "强制收敛条件" in prompt
    assert "发现真实叙事驱动" in prompt
    assert "立刻停止扩展搜索并输出" in prompt
    assert "禁止整页输出 HTML/JS/JSON" in prompt
    assert "curl -sL" in prompt
    assert "| rg -i" in prompt
    assert "launch plumbing" in prompt
    assert "narrative_driver" in prompt
    assert "ALERT: ENTER_SMALL / WATCH / AVOID | 情绪触发点" in prompt

def test_build_report_prompt_injects_x_ca_prefetch_candidates() -> None:
    token = "0x3f9cf94ff7c43f9a30788ee85e65bcfbd71b8669"
    row = {
        "symbol": "ERC",
        "name": "Expansive Rectal Coin",
        "token_address": token,
        "url": "https://dexscreener.com/ethereum/0x19406e597f0ad8425aa14765ebc7b6912aab31e0",
    }
    summary = {
        "alert_time_utc": "2026-04-25T01:50:00+00:00",
        "event_type": "dex_ignition",
        "report_gate": {},
    }
    prefetch = {
        "status": "ok",
        "source": "parent_authenticated_x_search",
        "results": [
            {
                "classification_hint": "CA_call/distribution_candidate",
                "status_url": "https://x.com/OrdzWorld/status/2047853377409941684",
                "created_at": "Sat Apr 25 01:41:07 +0000 2026",
                "text": "$ERC 实验性meme token 标准，看有没有大佬们玩起来",
            }
        ],
    }

    prompt = build_report_prompt(row, summary, {}, {}, {}, prefetch)

    assert "## x_ca_search_prefetch.json" in prompt
    assert "parent_authenticated_x_search" in prompt
    assert "https://x.com/OrdzWorld/status/2047853377409941684" in prompt
    assert "CA_call/distribution_candidate" in prompt
    assert "实验性meme token 标准" in prompt
    assert "不能替代叙事本体" in prompt
    assert "不能再写 `no CA call found within budget`" in prompt

def test_build_report_prompt_prioritizes_dex_profile_official_urls_over_same_name_search_results() -> None:
    token = "0xdb1f3bf45e3d6f4aa88c25432b2cd407963f952e"
    row = {
        "symbol": "SPIKE",
        "name": "Spike by Matt Furie",
        "token_address": token,
        "url": "https://dexscreener.com/ethereum/0xa856dbce60acec97c61070ade4aefd9f0b44fd43",
    }
    summary = {
        "alert_time_utc": "2026-04-25T01:57:05+00:00",
        "event_type": "dex_ignition",
        "report_gate": {},
    }
    pair_payload = {
        "pair": {
            "info": {
                "websites": [{"url": "https://www.spikebyfurie.fun", "label": "Website"}],
                "socials": [
                    {"url": "https://x.com/SpikebyFurie_x", "type": "twitter"},
                    {"url": "https://t.me/SpikebyFurie", "type": "telegram"},
                ],
            }
        }
    }

    prompt = build_report_prompt(row, summary, pair_payload, [], {})

    assert "Dex profile 官方入口优先" in prompt
    assert "https://www.spikebyfurie.fun" in prompt
    assert "https://x.com/SpikebyFurie_x" in prompt
    assert "https://t.me/SpikebyFurie" in prompt
    assert "同名搜索污染" in prompt
    assert "精确 CA 不匹配" in prompt
    assert "spikefurie_eth" in prompt
