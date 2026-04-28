from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_generate_report_run_passes_twelve_minute_timeout(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", tmp_path / "mirror")
    instructions_file = tmp_path / "gpt-5.4-report-instructions.txt"
    instructions_file.write_text("report instructions", encoding="utf-8")
    monkeypatch.setattr(lm, "DEFAULT_REPORT_MODEL_PROVIDER", "crs")
    monkeypatch.setattr(lm, "DEFAULT_REPORT_MODEL", "gpt-5.4")
    monkeypatch.setattr(lm, "DEFAULT_REPORT_REASONING_EFFORT", "xhigh")
    monkeypatch.setattr(lm, "DEFAULT_REPORT_REASONING_SUMMARY", "auto")
    monkeypatch.setattr(lm, "DEFAULT_REPORT_MODEL_INSTRUCTIONS_FILE", str(instructions_file))
    monkeypatch.setattr(lm, "DEFAULT_REPORT_AUTO_COMPACT_TOKEN_LIMIT", "300000")
    monkeypatch.setattr(lm, "DEFAULT_REPORT_CONTEXT_WINDOW", "400000")
    monkeypatch.setattr(lm.time, "time", lambda: 1777000000)
    monkeypatch.setattr(
        lm,
        "fetch_json",
        lambda session, url: (
            [{"pairAddress": "0xpair", "liquidity": {"usd": 10_000}, "volume": {"m5": 1_000}}]
            if "token-pairs" in url
            else {}
        ),
    )
    monkeypatch.setattr(
        lm,
        "prefetch_x_ca_evidence",
        lambda row, summary: {
            "status": "ok",
            "source": "parent_authenticated_x_search",
            "results": [{"status_url": "https://x.com/test/status/1", "text": "CA call"}],
        },
    )
    captured: dict[str, object] = {}

    def fake_run(cmd, *, cwd, env, capture_output, text, timeout=None):
        captured["timeout"] = timeout
        captured["home"] = env["HOME"]
        captured["codex_home"] = env["CODEX_HOME"]
        last_message = Path(cmd[cmd.index("--output-last-message") + 1])
        last_message.write_text("# report\nok", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(lm.subprocess, "run", fake_run)

    result = lm.generate_report_run(
        {
            "token_address": "0x3333333333333333333333333333333333333333",
            "pair_address": "",
            "symbol": "FIRE",
            "name": "Fire",
            "latest_event_time": "2026-04-24T16:45:41+00:00",
            "report_eligible": True,
            "report_gate_source": "dex_ignition",
            "source_tags": ["ignition"],
        }
    )

    assert captured["timeout"] == 720
    assert result["report_url"] == "/reports/1777000000-FIRE-0x33333333/report.md"
    command_json = tmp_path / "runs" / "1777000000-FIRE-0x33333333" / "command.json"
    command = json.loads(command_json.read_text(encoding="utf-8"))["cmd"]
    assert "--ignore-user-config" in command
    assert "--ignore-rules" in command
    assert 'model_provider="crs"' in command
    assert 'model="gpt-5.4"' in command
    assert 'model_reasoning_effort="xhigh"' in command
    assert 'model_reasoning_summary="auto"' in command
    assert f'model_instructions_file="{instructions_file}"' in command
    assert "model_auto_compact_token_limit=300000" in command
    assert "model_context_window=400000" in command
    assert "show_raw_agent_reasoning=true" not in command
    assert captured["home"] == captured["codex_home"]
    prefetch_json = tmp_path / "runs" / "1777000000-FIRE-0x33333333" / "x_ca_search_prefetch.json"
    assert "https://x.com/test/status/1" in prefetch_json.read_text(encoding="utf-8")
    assert "https://x.com/test/status/1" in (
        tmp_path / "runs" / "1777000000-FIRE-0x33333333" / "prompt.txt"
    ).read_text(encoding="utf-8")


def test_generate_report_run_prunes_codex_home_after_success(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", tmp_path / "mirror")
    monkeypatch.setattr(lm.time, "time", lambda: 1777000010)
    monkeypatch.setattr(
        lm,
        "fetch_json",
        lambda session, url: (
            [{"pairAddress": "0xpair", "liquidity": {"usd": 10_000}, "volume": {"m5": 1_000}}]
            if "token-pairs" in url
            else {}
        ),
    )
    monkeypatch.setattr(lm, "prefetch_x_ca_evidence", lambda row, summary: {"status": "disabled", "results": []})

    def fake_run(cmd, *, cwd, env, capture_output, text, timeout=None):
        codex_home = Path(env["CODEX_HOME"])
        codex_home.mkdir(parents=True, exist_ok=True)
        (codex_home / "cache.bin").write_text("heavy-cache", encoding="utf-8")
        last_message = Path(cmd[cmd.index("--output-last-message") + 1])
        last_message.write_text("# report\nok", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="out", stderr="")

    monkeypatch.setattr(lm.subprocess, "run", fake_run)

    result = lm.generate_report_run(
        {
            "token_address": "0x3333333333333333333333333333333333333333",
            "pair_address": "",
            "symbol": "FIRE",
            "name": "Fire",
            "latest_event_time": "2026-04-24T16:45:41+00:00",
            "report_eligible": True,
            "report_gate_source": "dex_ignition",
            "source_tags": ["ignition"],
        }
    )

    run_dir = Path(result["run_dir"])
    assert (run_dir / "report.md").is_file()
    assert (run_dir / "stdout.log").is_file()
    assert not (run_dir / ".codex_home").exists()


def test_parse_agent_alert_decision_extracts_narrative_fields() -> None:
    import dexscreen.live_monitor as lm

    parsed = lm.parse_agent_alert_decision(
        "ALERT: ENTER_SMALL | 情绪触发点 = World Cup odds repricing | "
        "传播路径 = @kol 精确 CA 传播 | 交易动作 = 0.25R 试错\n"
        "# report"
    )

    assert parsed == {
        "agent_decision": "ENTER_SMALL",
        "agent_narrative_trigger": "World Cup odds repricing",
        "agent_distribution_path": "@kol 精确 CA 传播",
        "agent_trade_action": "0.25R 试错",
    }

def test_generate_report_run_converts_timeout_to_runtime_error(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", tmp_path / "mirror")
    monkeypatch.setattr(lm.time, "time", lambda: 1777000001)
    monkeypatch.setattr(
        lm,
        "fetch_json",
        lambda session, url: (
            [{"pairAddress": "0xpair", "liquidity": {"usd": 10_000}, "volume": {"m5": 1_000}}]
            if "token-pairs" in url
            else {}
        ),
    )
    monkeypatch.setattr(lm, "prefetch_x_ca_evidence", lambda row, summary: {"status": "disabled", "results": []})

    def fake_run(cmd, *, cwd, env, capture_output, text, timeout=None):
        raise subprocess.TimeoutExpired(cmd, timeout=timeout, output="partial out", stderr="partial err")

    monkeypatch.setattr(lm.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="report_timeout_720s"):
        lm.generate_report_run(
            {
                "token_address": "0x3333333333333333333333333333333333333333",
                "symbol": "FIRE",
                "name": "Fire",
                "latest_event_time": "2026-04-24T16:45:41+00:00",
                "report_eligible": True,
                "report_gate_source": "dex_ignition",
                "source_tags": ["ignition"],
            }
        )

    run_dir = tmp_path / "runs" / "1777000001-FIRE-0x33333333"
    assert (run_dir / "stdout.log").read_text(encoding="utf-8") == "partial out"
    assert (run_dir / "stderr.log").read_text(encoding="utf-8") == "partial err"

def test_generate_report_run_gracefully_handles_dex_aux_429(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", tmp_path / "mirror")
    monkeypatch.setattr(lm.time, "time", lambda: 1777000005)

    def fake_fetch_json(session, url):
        if "token-pairs" in url:
            response = requests.Response()
            response.status_code = 429
            response.url = url
            raise requests.HTTPError(f"429 Client Error: Too Many Requests for url: {url}", response=response)
        return {}

    monkeypatch.setattr(lm, "fetch_json", fake_fetch_json)
    monkeypatch.setattr(lm, "prefetch_x_ca_evidence", lambda row, summary: {"status": "disabled", "results": []})

    def fake_run(cmd, *, cwd, env, capture_output, text, timeout=None):
        last_message = Path(cmd[cmd.index("--output-last-message") + 1])
        last_message.write_text("# report\nok", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(lm.subprocess, "run", fake_run)

    result = lm.generate_report_run(
        {
            "token_address": "0x3333333333333333333333333333333333333333",
            "pair_address": "",
            "symbol": "FIRE",
            "name": "Fire",
            "latest_event_time": "2026-04-24T16:45:41+00:00",
            "report_eligible": True,
            "report_gate_source": "dex_ignition",
            "source_tags": ["ignition"],
        }
    )

    assert result["report_url"] == "/reports/1777000005-FIRE-0x33333333/report.md"
    context_json = tmp_path / "runs" / "1777000005-FIRE-0x33333333" / "context.json"
    context = json.loads(context_json.read_text(encoding="utf-8"))
    assert context["aux_fetch_warnings"]
    assert "token-pairs" in context["aux_fetch_warnings"][0]

def test_generate_report_run_falls_back_to_prefetch_report_on_timeout(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", tmp_path / "mirror")
    monkeypatch.setattr(lm.time, "time", lambda: 1777000002)
    monkeypatch.setattr(
        lm,
        "fetch_json",
        lambda session, url: (
            [
                {
                    "pairAddress": "0xpair",
                    "liquidity": {"usd": 56_000},
                    "marketCap": 300_000,
                    "priceChange": {"m5": 25, "h1": 80},
                    "volume": {"m5": 12_000},
                }
            ]
            if "token-pairs" in url
            else {
                "pair": {
                    "liquidity": {"usd": 56_000},
                    "marketCap": 300_000,
                    "priceChange": {"m5": 25, "h1": 80},
                }
            }
        ),
    )
    monkeypatch.setattr(
        lm,
        "prefetch_x_ca_evidence",
        lambda row, summary: {
            "status": "ok",
            "results": [
                    {
                        "classification_hint": "CA_call/distribution_candidate",
                        "status_url": "https://x.com/memecola_x/status/2047833696728969538",
                        "article_time": "2026-04-25T00:22:54.000Z",
                        "handle": "memecola_x",
                        "author_followers": 342,
                        "text": "0x3333333333333333333333333333333333333333 $ERC 这好像是个ETH主网新的发射协议？ ERC-69 实验性 meme token 标准",
                    }
                ],
            },
    )

    def fake_run(cmd, *, cwd, env, capture_output, text, timeout=None):
        raise subprocess.TimeoutExpired(cmd, timeout=timeout, output="partial out", stderr="partial err")

    monkeypatch.setattr(lm.subprocess, "run", fake_run)

    result = lm.generate_report_run(
        {
            "token_address": "0x3333333333333333333333333333333333333333",
            "pair_address": "0xpair",
            "symbol": "ERC",
            "name": "Expansive Rectal Coin",
            "latest_event_time": "2026-04-25T01:50:00+00:00",
            "report_eligible": True,
            "report_gate_source": "dex_ignition",
            "source_tags": ["ignition"],
        }
    )

    report = Path(result["report_path"]).read_text(encoding="utf-8")
    assert report.startswith("ALERT: ENTER_SMALL")
    assert "agent_status: `codex_timeout_720s`" in report
    assert "ERC-69" in report
    assert "CA_call/distribution" in report

def test_prefetch_fallback_report_does_not_enter_on_ai_summary_bot_posts() -> None:
    import dexscreen.live_monitor as lm

    row = {
        "symbol": "PP",
        "name": "PEACE PRESIDENT",
        "token_address": "0xc08a59890ecd5583169f61322db70417943b3468",
    }
    summary = {
        "alert_time_utc": "2026-04-25T08:10:57+00:00",
        "report_gate_source": "dex_ignition",
    }
    pair_payload = {
        "pair": {
            "liquidity": {"usd": 8_800},
            "marketCap": 19_300,
            "priceChange": {"m5": 27.18, "h1": 45.0},
        }
    }
    prefetch = {
        "status": "ok",
        "results": [
            {
                "classification_hint": "CA_call/distribution_candidate",
                "article_time": "2026-04-25T08:29:55.000Z",
                "handle": "Movebitcna",
                "text": "AI - $PP - 0xc08a59890ecd5583169f61322db70417943b3468 AI Summary：$PP soaring high! Check https://OKAI.HK/ALpha",
            },
            {
                "classification_hint": "CA_call/distribution_candidate",
                "article_time": "2026-04-25T08:24:24.000Z",
                "handle": "BscKOLScanner",
                "text": "Quick Swap gmgn.ai Swapped 0.10 WETH for #PP Age: 34m Token: 0xc08a59890ecd5583169f61322db70417943b3468",
            },
        ],
    }

    report = lm.build_prefetch_fallback_report(row, summary, pair_payload, prefetch, reason="test")

    assert report.startswith("ALERT: WATCH")
    assert "未能在预取文本中抽出真实叙事" in report
