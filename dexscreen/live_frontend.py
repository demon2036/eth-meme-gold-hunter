from __future__ import annotations


def render_live_index(*, api_port: int = 18081) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Kobe Harbor · ETH Live Board</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Serif+JP:wght@400;500;700&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
  <style>
    :root {{
      --page-bg: linear-gradient(180deg, #f0ece4 0%, #e6e0d6 55%, #d9d2c6 100%);
      --panel: rgba(251, 248, 242, 0.92);
      --panel-strong: rgba(254, 251, 246, 0.98);
      --line: rgba(36, 28, 20, 0.08);
      --line-strong: rgba(36, 28, 20, 0.16);
      --ink: #1c1814;
      --muted: #807870;
      --accent: #7c4535;
      --accent-soft: rgba(124, 69, 53, 0.07);
      --ok: #4e6e50;
      --warn: #9a7230;
      --danger: #8a4040;
      --shadow: 0 16px 48px rgba(28, 22, 16, 0.09), 0 2px 6px rgba(28, 22, 16, 0.05);
      --radius: 4px;
      --mono: "IBM Plex Mono", monospace;
      --display: "Noto Serif JP", serif;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      color: var(--ink);
      font: 13px/1.45 var(--display);
      background-image:
        url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.82' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='180' height='180' filter='url(%23n)' opacity='0.022'/%3E%3C/svg%3E"),
        var(--page-bg);
    }}
    .shell {{ max-width: 1560px; margin: 0 auto; padding: 10px 16px 18px; }}
    .topbar {{
      display: grid; gap: 6px; margin-bottom: 8px; padding: 7px 10px;
      border-bottom: 1px solid var(--line-strong); background: rgba(250,247,241,0.82);
      box-shadow: 0 1px 0 rgba(36,28,20,0.06); backdrop-filter: blur(10px);
    }}
    .top-grid {{ display:flex; gap:10px; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; }}
    .brand {{ flex:1 1 520px; min-width:0; }}
    .brand small {{ display:inline-block; color: var(--accent); letter-spacing:.18em; text-transform:uppercase; font: 8px/1 var(--mono); margin-bottom:3px; }}
    .brand h1 {{ margin:0; font-size: 22px; font-weight:700; letter-spacing:-0.03em; line-height:1; }}
    .brand p {{ margin: 3px 0 0; color: var(--muted); font-size: 10px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .summary {{ display:flex; gap:4px; flex-wrap:wrap; justify-content:flex-end; }}
    .chip {{
      display:inline-flex; align-items:center; min-height:22px; padding: 0 7px;
      border:1px solid var(--line); background: var(--panel); box-shadow: inset 0 1px 0 rgba(255,255,255,0.45);
      border-radius: 999px; font: 9px/1 var(--mono); color: var(--ink);
    }}
    .chip.live-ok {{ color: var(--ok); border-color: rgba(78,110,80,0.28); background: rgba(78,110,80,0.08); }}
    .chip.live-error {{ color: var(--danger); border-color: rgba(138,64,64,0.24); background: rgba(138,64,64,0.08); }}
    .actions {{ display:flex; gap:6px; flex-wrap:wrap; align-items:center; }}
    .actions input {{
      min-width: 280px; max-width: 390px; width: 28vw; padding: 6px 8px; border-radius: var(--radius);
      border:1px solid rgba(124,69,53,0.18); background: rgba(255,251,246,0.96); color: var(--ink); font: 10px/1.2 var(--mono);
      box-shadow: inset 0 1px 0 rgba(255,255,255,.55);
    }}
    .btn {{
      cursor:pointer; padding: 6px 8px; border-radius: var(--radius); border:1px solid rgba(124,69,53,0.2);
      background: linear-gradient(180deg, rgba(254,251,246,0.98), rgba(244,236,225,0.98)); color: var(--ink);
      font: 9px/1 var(--mono); letter-spacing:.04em; text-transform:uppercase;
      box-shadow: 0 8px 24px rgba(28, 22, 16, 0.07), 0 1px 4px rgba(28, 22, 16, 0.05);
    }}
    .btn.primary {{ background: linear-gradient(180deg, rgba(124,69,53,0.95), rgba(98,52,39,0.97)); color: #f7f0e8; }}
    .grid {{ display:grid; grid-template-columns: minmax(0, 1fr); gap: 18px; align-items:start; }}
    .panel {{
      background: var(--panel); border:1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow);
      overflow:hidden; position:relative;
    }}
    .panel::before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:2px; background: linear-gradient(180deg, transparent, var(--accent), transparent); opacity:.38; }}
    .panel-head {{ display:flex; justify-content:space-between; gap:10px; padding:12px 14px 10px; border-bottom:1px solid var(--line); background: rgba(250,247,241,0.55); }}
    .panel-head h2 {{ margin:0; font-size: 15px; }}
    .panel-head p {{ margin:4px 0 0; color: var(--muted); font-size: 11px; }}
    .table-wrap {{ overflow:auto; max-height: calc(100vh - 142px); }}
    .bench-grid {{ display:grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap:10px; padding:12px; }}
    .bench-card {{
      border:1px solid var(--line); border-radius: var(--radius); background: rgba(255,255,255,0.34);
      padding:10px 11px; min-height: 132px; box-shadow: inset 0 1px 0 rgba(255,255,255,0.35);
    }}
    .bench-card.wide {{ grid-column: 1 / -1; min-height: 96px; background: rgba(124,69,53,0.05); }}
    .bench-card h3 {{ margin:0 0 6px; font-size: 12px; letter-spacing: .02em; }}
    .bench-card pre {{
      margin:0; white-space:pre-wrap; word-break:break-word; color: var(--muted);
      font: 10px/1.5 var(--mono);
    }}
    table {{ width:100%; border-collapse:collapse; font-size:12px; }}
    th, td {{ padding:8px 10px; vertical-align:top; border-bottom:1px solid var(--line); }}
    th {{ position:sticky; top:0; z-index:2; background: rgba(245,241,234,0.98); text-align:left; font: 10px/1 var(--mono); text-transform:uppercase; letter-spacing:.08em; color: var(--muted); }}
    tbody tr:hover {{ background: rgba(124,69,53,0.035); }}
    .token-link {{ color: var(--ink); text-decoration:none; font-weight:700; }}
    .token-sub {{ display:block; margin-top:4px; color: var(--muted); font: 10px/1.35 var(--mono); word-break: break-all; }}
    .source-tags, .meta-tags {{ display:flex; flex-wrap:wrap; gap:4px; margin-top:4px; }}
    .tag {{ padding:3px 6px; border-radius:999px; font: 10px/1 var(--mono); border:1px solid var(--line); background: rgba(255,255,255,0.4); color: var(--muted); }}
    .tag.promo {{ background: rgba(124,69,53,0.08); color: var(--accent); border-color: rgba(124,69,53,0.18); }}
    .tag.ignition {{ background: rgba(154,114,48,0.08); color: var(--warn); border-color: rgba(154,114,48,0.18); }}
    .tag.movers {{ background: rgba(78,110,80,0.08); color: var(--ok); border-color: rgba(78,110,80,0.18); }}
    .stat-strong {{ font-weight:700; color: var(--ink); }}
    .muted {{ color: var(--muted); }}
    .mono {{ font-family: var(--mono); }}
    .metric {{ font-family: var(--mono); font-size: 11px; white-space: nowrap; }}
    .metric .strong {{ font-weight:700; color: var(--ink); display:block; }}
    .metric .accent {{ color: var(--accent); }}
    .metric .ok {{ color: var(--ok); }}
    .metric .warn {{ color: var(--warn); }}
    .status {{ display:inline-flex; align-items:center; gap:6px; padding:5px 8px; border-radius:999px; font:10px/1 var(--mono); border:1px solid var(--line); }}
    .status.queued {{ color: var(--warn); background: rgba(154,114,48,0.09); border-color: rgba(154,114,48,0.18); }}
    .status.running {{ color: var(--accent); background: rgba(124,69,53,0.09); border-color: rgba(124,69,53,0.18); }}
    .status.done {{ color: var(--ok); background: rgba(78,110,80,0.09); border-color: rgba(78,110,80,0.18); }}
    .status.failed {{ color: var(--danger); background: rgba(138,64,64,0.09); border-color: rgba(138,64,64,0.18); }}
    .status.idle {{ color: var(--muted); background: rgba(255,255,255,0.45); }}
    body.modal-open {{ overflow:hidden; }}
    .report-modal {{ position:fixed; inset:0; z-index:50; display:grid; place-items:stretch; padding:14px; background: rgba(28, 22, 16, 0.36); backdrop-filter: blur(7px); }}
    .report-modal.is-hidden {{ display:none; }}
    .report-modal-backdrop {{ position:absolute; inset:0; }}
    .report-modal-card {{
      position:relative; z-index:1; width:min(1560px, 100%); height:calc(100vh - 28px); margin:auto;
      display:flex; flex-direction:column; overflow:hidden; background: var(--panel); border:1px solid rgba(36,28,20,0.2);
      border-radius: var(--radius); box-shadow: 0 26px 80px rgba(20, 16, 12, 0.28);
    }}
    .modal-head-actions {{ display:flex; align-items:center; gap:8px; justify-content:flex-end; flex-wrap:wrap; }}
    .report-shell {{ flex:1; min-height:0; display:flex; flex-direction:column; padding:12px 14px 14px; }}
    .report-title {{ margin:0 0 5px; font-size: 20px; }}
    .report-sub {{ margin:0 0 10px; color: var(--muted); font-size: 11px; }}
    .report-actions {{ display:flex; gap:7px; flex-wrap:wrap; margin-bottom:10px; }}
    .report-body {{
      flex:1; min-height:0; padding: 14px; border:1px solid var(--line); border-radius: var(--radius);
      background: var(--panel-strong); overflow:auto; white-space:pre-wrap; word-break:break-word; font-size:13px; line-height:1.55;
    }}
    .empty {{ color: var(--muted); padding: 26px 0; font-size: 13px; }}
    .flash {{ min-height:12px; color: var(--accent); font: 9px/1.2 var(--mono); }}
    @media (max-width: 1120px) {{ .grid {{ grid-template-columns: 1fr; }} .bench-grid {{ grid-template-columns: 1fr; }} .table-wrap {{ max-height: none; }} .actions input {{ width: 100%; min-width: 0; max-width: none; }} .report-modal {{ padding:8px; }} .report-modal-card {{ height:calc(100vh - 16px); }} }}
  </style>
</head>
<body>
  <main class="shell">
    <section class="topbar panel">
      <div class="top-grid">
        <div class="brand">
          <small>Regional Japan · Kobe Harbor</small>
          <h1>ETH Live Board</h1>
          <p>日本建筑 · 漆喰 / 弁柄 / 清水コンクリート · DexScreener ETH 5m Ignition Gate · Promo/Movers Context · Debot KOL/Smart Priority</p>
        </div>
        <div class="summary">
          <span class="chip" id="liveStatusChip">Live · booting</span>
          <span class="chip" id="nextRefreshChip">Next · --</span>
          <span class="chip" id="queueDepthChip">Queue 0</span>
          <span class="chip" id="queueQueuedChip">Queued 0</span>
          <span class="chip" id="queueRunningChip">Running 0</span>
          <span class="chip" id="queueDoneChip">Done 0</span>
          <span class="chip" id="queueFailedChip">Failed 0</span>
          <span class="chip" id="outcomeHitRateChip">1h Hit 0.00%</span>
          <span class="chip" id="outcomeCompletedChip">1h Done 0</span>
          <span class="chip" id="outcomeHitsChip">1h Hits 0</span>
        </div>
      </div>
      <div class="actions">
        <input id="manualInput" type="text" placeholder="合约 / Debot URL / DexScreener URL" />
        <button class="btn primary" id="generateVisibleButton">Generate Eligible</button>
        <button class="btn" id="manualEnqueueButton">Manual Enqueue</button>
        <button class="btn" id="refreshButton">Refresh</button>
        <button class="btn" id="toggleReportModalButton">Report Fullscreen</button>
        <span class="flash" id="flash"></span>
      </div>
    </section>

    <section id="candidateGrid" class="grid">
      <article class="panel">
        <div class="panel-head">
          <div>
            <h2>Live Candidate Board</h2>
              <p>仅 Dex ignition hard-gate 命中的行会自动排队；promo/movers 只作为上下文；报告并发上限 5。</p>
          </div>
          <div class="muted mono" id="boardMeta">loading…</div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Token</th>
                <th>Trigger</th>
                <th>MC / Liq</th>
                <th>m5 / h1 / 1m</th>
                <th>Debot KOL</th>
                <th>Report</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody id="tableBody"></tbody>
          </table>
        </div>
      </article>

      <article class="panel">
        <div class="panel-head">
          <div>
            <h2>Outcome Bench</h2>
            <p>把 1h 内翻倍结果按 detector、1m、5m、KOL 分桶，直接看哪类 cohort 更容易 hit。</p>
          </div>
          <div class="muted mono">1h review surface</div>
        </div>
        <div class="bench-grid" id="outcomeBench">
          <section class="bench-card wide">
            <h3>Suggested Floors</h3>
            <pre id="outcomeSuggestionStats">loading…</pre>
          </section>
          <section class="bench-card">
            <h3>Detector</h3>
            <pre id="outcomeDetectorStats">loading…</pre>
          </section>
          <section class="bench-card">
            <h3>1m Diff Buckets</h3>
            <pre id="outcomeOneMinuteStats">loading…</pre>
          </section>
          <section class="bench-card">
            <h3>5m Change Buckets</h3>
            <pre id="outcomeM5Stats">loading…</pre>
          </section>
          <section class="bench-card">
            <h3>KOL / Wallet Buckets</h3>
            <pre id="outcomeKolStats">loading…</pre>
          </section>
          <section class="bench-card wide">
            <h3>Precision Ignition</h3>
            <pre id="outcomeIgnitionComparisonStats">loading…</pre>
          </section>
        </div>
      </article>

    </section>

    <section id="reportModal" class="report-modal is-hidden" role="dialog" aria-modal="true" aria-labelledby="reportTitle">
      <div id="reportModalBackdrop" class="report-modal-backdrop"></div>
      <article class="report-modal-card">
        <div class="panel-head">
          <div>
            <h2>Report Fullscreen</h2>
            <p>点击候选行「查看」后在这里全屏阅读；done 状态可直接打开 Markdown。</p>
          </div>
          <div class="modal-head-actions">
            <div class="muted mono" id="modalToken">未选择</div>
            <button class="btn" id="closeReportModalButton">关闭</button>
          </div>
        </div>
        <div class="report-shell">
          <h3 class="report-title" id="reportTitle">等待选择</h3>
          <p class="report-sub" id="reportSub">报告生成完成后会显示在这里。</p>
          <div class="report-actions" id="reportActions"></div>
          <div class="report-body" id="reportBody">请选择左侧币种。</div>
        </div>
      </article>
    </section>
  </main>

  <script>
    const API_BASE = `${{location.protocol}}//${{location.hostname}}:{api_port}`;
    const state = {{ live: null, selectedToken: null, countdownTimer: null, reportRefreshToken: 0, reportModalOpen: false }};

    const $ = (id) => document.getElementById(id);
    const fmtMoney = (value) => {{
      const num = Number(value || 0);
      if (!Number.isFinite(num)) return '$0';
      return new Intl.NumberFormat('en-US', {{ maximumFractionDigits: 0 }}).format(num).replace(/^/, '$');
    }};
    const fmtPct = (value) => {{
      const num = Number(value || 0);
      return `${{num >= 0 ? '' : ''}}${{num.toFixed(2)}}%`;
    }};
    const fmtWhen = (value) => value ? String(value).replace('T', ' ').replace('+00:00', ' UTC') : '--';
    const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({{ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }})[ch]);
    const fmtBench = (groups, labels={{}}) => {{
      const entries = Object.entries(groups || {{}})
        .sort((a, b) => {{
          const left = a[1] || {{}};
          const right = b[1] || {{}};
          return (
            Number(right.hit_rate_pct || 0) - Number(left.hit_rate_pct || 0) ||
            Number(right.completed_alerts || 0) - Number(left.completed_alerts || 0) ||
            Number(right.total_alerts || 0) - Number(left.total_alerts || 0) ||
            String(a[0]).localeCompare(String(b[0]))
          );
        }});
      if (!entries.length) return 'no completed cohorts yet';
      return entries.map(([key, stats]) => {{
        const label = labels[key] || key;
        return `${{label}} · hit ${{fmtPct(stats.hit_rate_pct || 0)}} · done ${{Number(stats.completed_alerts || 0)}} · hits ${{Number(stats.hit_alerts || 0)}} / total ${{Number(stats.total_alerts || 0)}}`;
      }}).join('\\n');
    }};
    const fmtSuggestion = (suggestions) => {{
      const rows = [
        ['1m diff floor', suggestions?.one_minute_diff_pct_min, '%'],
        ['5m change floor', suggestions?.m5_change_pct_min, '%'],
        ['KOL floor', suggestions?.kols_min, ''],
        ['MC max', suggestions?.market_cap_max_usd, '$'],
      ];
      return rows.map(([label, item, unit]) => {{
        const raw = item?.value;
        let value = '--';
        if (raw !== null && raw !== undefined && raw !== '') {{
          value = unit === '$' ? fmtMoney(raw) : `${{raw}}${{unit}}`;
        }}
        const bucket = item?.bucket ? ` bucket=${{item.bucket}}` : '';
        const hitRate = fmtPct(item?.hit_rate_pct || 0);
        const done = Number(item?.completed_alerts || 0);
        return `${{label}} → ${{value}} · hit ${{hitRate}} · done ${{done}}${{bucket}}`;
      }}).join('\\n');
    }};

    function fmtIgnitionComparison(comparison, profile) {{
      const runtimeGate = arguments[2] || {{}};
      const aggressivePreview = arguments[3] || {{}};
      const momentumOverlay = arguments[4] || {{}};
      const nextStepPreview = arguments[5] || {{}};
      const runtimeNextStepPreview = arguments[6] || {{}};
      const runtimeExpansion = arguments[7] || {{}};
      const runtimeExpansionMode = String(arguments[8] || 'recommended');
      const captureComparison = arguments[9] || {{}};
      const captureGate = arguments[10] || {{}};
      const successCoverage = arguments[11] || {{}};
      const uncoveredShadowCandidate = arguments[12] || {{}};
      const uncoveredShadowMode = String(arguments[13] || 'recommended');
      const enter100Promotion = arguments[14] || {{}};
      const enter100Recommended = enter100Promotion.recommended || {{}};
      const legacy = comparison?.legacy || {{}};
      const precision = comparison?.precision || {{}};
      const delta = comparison?.precision_vs_legacy || {{}};
      const capture = captureComparison?.capture || {{}};
      const combinedCapture = captureComparison?.precision_plus_capture || {{}};
      const captureDelta = captureComparison?.capture_vs_precision || {{}};
      const uncoveredTop = Array.isArray(successCoverage?.uncovered_top) ? successCoverage.uncovered_top : [];
      if (!Object.keys(legacy).length && !Object.keys(precision).length) {{
        return 'run real report-run backtest to populate precision ignition bench';
      }}
      const fmtPrecisionThresholds = (row, runtimeMode=false) => {{
        const m5 = Number((runtimeMode ? row.m5_change_pct_min : row.m5_min) || 0);
        const oneMin = Number((runtimeMode ? row.one_minute_diff_pct_min : row.one_minute_diff_min) || 0);
        const logic = String(row.gate_logic || '');
        if (logic === 'm5_or_one_minute_diff' || (runtimeMode && oneMin > 0)) {{
          return `m5>=${{m5}}% OR 1m>=${{oneMin}}%`;
        }}
        if (oneMin > 0) {{
          return `m5>=${{m5}}% · 1m>=${{oneMin}}%`;
        }}
        return `m5>=${{m5}}%`;
      }};
      const fmtCaptureThresholds = (row) => {{
        const m5Min = Number(row.m5_change_pct_min || 0);
        const m5Max = Number(row.m5_change_pct_max_exclusive || 0);
        return `${{m5Min}}<=m5<${{m5Max}}%`;
      }};
      const lines = [
        `legacy dex_ignition · hit ${{fmtPct(legacy.hit_rate_pct || 0)}} · done ${{Number(legacy.completed || 0)}} · hits ${{Number(legacy.hits || 0)}} / total ${{Number(legacy.total || 0)}}`,
        `precision dex_ignition_precision · hit ${{fmtPct(precision.hit_rate_pct || 0)}} · done ${{Number(precision.completed || 0)}} · hits ${{Number(precision.hits || 0)}} / total ${{Number(precision.total || 0)}}`,
        `candidate cut ${{fmtPct(delta.candidate_reduction_pct || 0)}} · completed cut ${{fmtPct(delta.completed_reduction_pct || 0)}} · hit lift ${{fmtPct(delta.hit_rate_pct_delta || 0)}}`,
      ];
      if (capture && Object.keys(capture).length) {{
        lines.push(`capture rail dex_ignition_precision_capture → hit ${{fmtPct(capture.hit_rate_pct || 0)}} · done ${{Number(capture.completed || 0)}} · hits ${{Number(capture.hits || 0)}} / total ${{Number(capture.total || 0)}}`);
      }}
      if (combinedCapture && Object.keys(combinedCapture).length) {{
        lines.push(`combined precision+capture → hit ${{fmtPct(combinedCapture.hit_rate_pct || 0)}} · done ${{Number(combinedCapture.completed || 0)}} · hits ${{Number(combinedCapture.hits || 0)}} / total ${{Number(combinedCapture.total || 0)}}`);
      }}
      if (captureDelta && Object.keys(captureDelta).length) {{
        lines.push(`capture delta → +done ${{Number(captureDelta.added_completed || 0)}} · +hits ${{Number(captureDelta.added_hits || 0)}} · +misses ${{Number(captureDelta.added_misses || 0)}} · added hit ${{fmtPct(captureDelta.added_hit_rate_pct || 0)}}`);
      }}
      if (successCoverage && Object.keys(successCoverage).length) {{
        lines.push(`runtime success coverage → covered ${{Number(successCoverage.covered_successes || 0)}} / ${{Number(successCoverage.total_ignition_successes || 0)}} · cover ${{fmtPct(successCoverage.cover_rate_pct || 0)}} · uncovered ${{Number(successCoverage.uncovered_successes || 0)}}`);
        lines.push(`coverage mix → precision ${{Number(successCoverage.precision_successes || 0)}} · capture ${{Number(successCoverage.capture_successes || 0)}} · fast ${{Number(successCoverage.fast_mover_successes || 0)}}`);
        if (uncoveredTop.length) {{
          lines.push(`uncovered winners top → ${{uncoveredTop.slice(0, 3).map((row) => String(row?.symbol || '?')).join(', ')}}`);
        }}
      }}
      if (uncoveredShadowCandidate && Object.keys(uncoveredShadowCandidate).length) {{
        const shadowLabel = uncoveredShadowMode === 'shadow'
          ? 'uncovered shadow candidate runtime_uncovered_shadow_candidates_top[0]'
          : 'uncovered shadow candidate recommended_runtime_uncovered_shadow_candidate';
        const featureLabels = Array.isArray(uncoveredShadowCandidate.feature_labels)
          ? uncoveredShadowCandidate.feature_labels.join(' + ')
          : '';
        const recent20 = uncoveredShadowCandidate.window_stats?.recent_20 || {{}};
        lines.push(`${{shadowLabel}} → hit ${{fmtPct(uncoveredShadowCandidate.hit_rate_pct || 0)}} · done ${{Number(uncoveredShadowCandidate.completed || 0)}} · hits ${{Number(uncoveredShadowCandidate.hits || 0)}} · misses ${{Number(uncoveredShadowCandidate.misses || 0)}} · recent20 shadow hit ${{fmtPct(recent20.hit_rate_pct || 0)}} · recent20 done ${{Number(recent20.completed || 0)}} · ${{featureLabels}}`);
      }}
      if (profile && Object.keys(profile).length) {{
        lines.push(`recommended_precision_profile → ${{fmtPrecisionThresholds(profile)}} · MC<=${{fmtMoney(profile.mc_max || 0)}} · buys>=${{Number(profile.m5_buys_min || 0)}} · KOL>=${{Number(profile.kols_min || 0)}}`);
      }}
      if (nextStepPreview && Object.keys(nextStepPreview).length) {{
        lines.push(`next step preview recommended_precision_next_step → ${{fmtPrecisionThresholds(nextStepPreview)}} · MC<=${{fmtMoney(nextStepPreview.mc_max || 0)}} · buys>=${{Number(nextStepPreview.m5_buys_min || 0)}} · KOL>=${{Number(nextStepPreview.kols_min || 0)}} · hit ${{fmtPct(nextStepPreview.hit_rate_pct || 0)}} · done ${{Number(nextStepPreview.completed || 0)}}`);
      }}
      if (runtimeNextStepPreview && Object.keys(runtimeNextStepPreview).length) {{
        lines.push(`runtime next step preview recommended_precision_runtime_next_step → ${{fmtPrecisionThresholds(runtimeNextStepPreview)}} · MC<=${{fmtMoney(runtimeNextStepPreview.mc_max || 0)}} · buys>=${{Number(runtimeNextStepPreview.m5_buys_min || 0)}} · KOL>=${{Number(runtimeNextStepPreview.kols_min || 0)}} · hit ${{fmtPct(runtimeNextStepPreview.hit_rate_pct || 0)}} · done ${{Number(runtimeNextStepPreview.completed || 0)}}`);
      }}
      if (runtimeGate && Object.keys(runtimeGate).length) {{
        lines.push(`runtime gate → ${{fmtPrecisionThresholds(runtimeGate, true)}} · liq>=${{fmtMoney(runtimeGate.liquidity_usd_min || 0)}} · MC<=${{fmtMoney(runtimeGate.market_cap_usd_max || 0)}} · buys>=${{Number(runtimeGate.m5_buys_min || 0)}} · KOL>=${{Number(runtimeGate.kols_min || 0)}}`);
      }}
      if (captureGate && Object.keys(captureGate).length) {{
        lines.push(`runtime capture gate → ${{fmtCaptureThresholds(captureGate)}} · liq>=${{fmtMoney(captureGate.liquidity_usd_min || 0)}} · MC<=${{fmtMoney(captureGate.market_cap_usd_max || 0)}} · buys>=${{Number(captureGate.m5_buys_min || 0)}} · KOL>=${{Number(captureGate.kols_min || 0)}}`);
      }}
      if (aggressivePreview && Object.keys(aggressivePreview).length) {{
        lines.push(`aggressive preview precision_profile_sweep_top[0] → hit ${{fmtPct(aggressivePreview.hit_rate_pct || 0)}} · done ${{Number(aggressivePreview.completed || 0)}} · MC<=${{fmtMoney(aggressivePreview.mc_max || 0)}} · ${{fmtPrecisionThresholds(aggressivePreview)}} · buys>=${{Number(aggressivePreview.m5_buys_min || 0)}} · KOL>=${{Number(aggressivePreview.kols_min || 0)}}`);
      }}
      if (momentumOverlay && Object.keys(momentumOverlay).length) {{
        lines.push(`momentum overlay recommended_precision_momentum_overlay → hit ${{fmtPct(momentumOverlay.hit_rate_pct || 0)}} · done ${{Number(momentumOverlay.completed || 0)}} · 1m>=${{Number(momentumOverlay.one_minute_diff_min || 0)}}% · m5>=${{Number(momentumOverlay.m5_min || 0)}}% · buys>=${{Number(momentumOverlay.m5_buys_min || 0)}}`);
      }}
      if (enter100Recommended && Object.keys(enter100Recommended).length) {{
        lines.push(`ENTER_100 promotion enter_100_promotion.recommended → source ${{String(enter100Recommended.source_system || '')}} · hit ${{fmtPct(enter100Recommended.hit_rate_pct || 0)}} · done ${{Number(enter100Recommended.completed || 0)}} · hits ${{Number(enter100Recommended.hits || 0)}} · misses ${{Number(enter100Recommended.misses || 0)}} · ${{fmtPrecisionThresholds(enter100Recommended)}}`);
      }}
      if (runtimeExpansion && Object.keys(runtimeExpansion).length) {{
        const recent20 = runtimeExpansion.window_stats?.recent_20 || {{}};
        const expansionLabel = runtimeExpansionMode === 'shadow'
          ? 'runtime expansion shadow precision_runtime_expansion_top[0]'
          : 'runtime expansion recommended_precision_runtime_expansion';
        lines.push(`${{expansionLabel}} → hit ${{fmtPct(runtimeExpansion.hit_rate_pct || 0)}} · done ${{Number(runtimeExpansion.completed || 0)}} · +hits ${{Number(runtimeExpansion.added_hits || 0)}} · +misses ${{Number(runtimeExpansion.added_misses || 0)}} · recent20 +hits ${{Number(recent20.added_hits || 0)}} · recent20 hit ${{fmtPct(recent20.hit_rate_pct || 0)}} · branch ${{String(runtimeExpansion.branch_label || runtimeExpansion.branch_key || '')}}`);
      }}
      return lines.join('\n');
    }}

    function flash(message, isError=false) {{
      const node = $('flash');
      node.textContent = message || '';
      node.style.color = isError ? 'var(--danger)' : 'var(--accent)';
    }}

    function setReportModalOpen(isOpen) {{
      state.reportModalOpen = Boolean(isOpen);
      $('reportModal').classList.toggle('is-hidden', !state.reportModalOpen);
      document.body.classList.toggle('modal-open', state.reportModalOpen);
      $('toggleReportModalButton').textContent = state.reportModalOpen ? 'Hide Report' : 'Report Fullscreen';
    }}

    function openReportModal() {{
      setReportModalOpen(true);
    }}

    function closeReportModal() {{
      setReportModalOpen(false);
    }}

    function toggleReportModal() {{
      if (state.reportModalOpen) {{
        closeReportModal();
        return;
      }}
      openReportModal();
      if (state.selectedToken) {{
        viewReport(state.selectedToken, {{ keepQuiet: true, preserveBody: true }});
      }}
    }}

    function renderCountdown() {{
      const runtimeStatus = state.live?.runtime_status || 'unknown';
      const scanStartedAt = Number(state.live?.scan_started_at || 0);
      if (runtimeStatus === 'scanning' && scanStartedAt > 0) {{
        const elapsed = Math.max(0, Math.floor(Date.now() / 1000 - scanStartedAt));
        $('nextRefreshChip').textContent = `Scan · ${{elapsed}}s`;
        return;
      }}
      const nextRefreshAt = Number(state.live?.next_refresh_at || 0);
      const seconds = nextRefreshAt ? Math.max(0, Math.floor(nextRefreshAt - Date.now() / 1000)) : '--';
      $('nextRefreshChip').textContent = `Next · ${{seconds}}${{Number.isFinite(seconds) ? 's' : ''}}`;
    }}

    function updateSummary(payload) {{
      const queue = payload.queue || {{}};
      const outcomes = payload.outcomes || {{}};
      const liveChip = $('liveStatusChip');
      liveChip.textContent = `Live · ${{payload.runtime_status || 'unknown'}}`;
      liveChip.className = `chip ${{payload.runtime_status === 'ok' ? 'live-ok' : payload.runtime_status === 'error' ? 'live-error' : ''}}`;
      renderCountdown();
      $('queueDepthChip').textContent = `Queue ${{queue.depth || 0}}`;
      $('queueQueuedChip').textContent = `Queued ${{queue.queued || 0}}`;
      $('queueRunningChip').textContent = `Running ${{queue.running || 0}}`;
      $('queueDoneChip').textContent = `Done ${{queue.done || 0}}`;
      $('queueFailedChip').textContent = `Failed ${{queue.failed || 0}}`;
      $('outcomeHitRateChip').textContent = `1h Hit ${{fmtPct(outcomes.hit_rate_pct || 0)}}`;
      $('outcomeCompletedChip').textContent = `1h Done ${{Number(outcomes.completed_alerts || 0)}}`;
      $('outcomeHitsChip').textContent = `1h Hits ${{Number(outcomes.hit_alerts || 0)}}`;
      $('boardMeta').textContent = `promo ${{payload.sources?.promo?.match_count || 0}} · ignition ${{payload.sources?.ignition?.match_count || 0}} · movers ${{payload.sources?.movers?.count || 0}} · refreshed ${{fmtWhen(new Date((payload.last_refresh_at || 0) * 1000).toISOString())}}`;
      renderOutcomeBench(outcomes, payload.backtests || {{}});
    }}

    function renderOutcomeBench(outcomes, backtests={{}}) {{
      $('outcomeSuggestionStats').textContent = fmtSuggestion(outcomes.threshold_suggestions);
      $('outcomeDetectorStats').textContent = fmtBench(outcomes.by_detector, {{
        dex_mover_1m: 'dex_mover_1m',
        dex_ignition: 'dex_ignition',
        old_coin_revival: 'old_coin_revival',
      }});
      $('outcomeOneMinuteStats').textContent = fmtBench(outcomes.by_one_minute_diff_bucket, {{
        lt_20: '<20%',
        20_to_50: '20-50%',
        50_to_100: '50-100%',
        100_plus: '100%+',
      }});
      $('outcomeM5Stats').textContent = fmtBench(outcomes.by_m5_change_bucket, {{
        lt_15: '<15%',
        15_to_30: '15-30%',
        30_to_60: '30-60%',
        60_plus: '60%+',
      }});
      $('outcomeKolStats').textContent = fmtBench(outcomes.by_kol_bucket, {{
        0: '0',
        1_to_2: '1-2',
        3_to_5: '3-5',
        6_plus: '6+',
      }});
      const recommendedExpansion = backtests.recommended_precision_runtime_expansion || {{}};
      const topExpansion = (backtests.precision_runtime_expansion_top || [])[0] || {{}};
      const runtimeExpansionValue = Object.keys(recommendedExpansion).length ? recommendedExpansion : topExpansion;
      const runtimeExpansionMode = Object.keys(recommendedExpansion).length ? 'recommended' : 'shadow';
      const recommendedUncoveredShadow = backtests.recommended_runtime_uncovered_shadow_candidate || {{}};
      const topUncoveredShadow = (backtests.runtime_uncovered_shadow_candidates_top || [])[0] || {{}};
      const uncoveredShadowValue = Object.keys(recommendedUncoveredShadow).length ? recommendedUncoveredShadow : topUncoveredShadow;
      const uncoveredShadowMode = Object.keys(recommendedUncoveredShadow).length ? 'recommended' : 'shadow';
      $('outcomeIgnitionComparisonStats').textContent = fmtIgnitionComparison(
        backtests.ignition_gate_comparison,
        backtests.recommended_precision_profile || backtests.recommended_ignition_profile,
        backtests.runtime_precision_ignition_gate,
        (backtests.precision_profile_sweep_top || [])[0] || {{}},
        backtests.recommended_precision_momentum_overlay || (backtests.precision_momentum_overlay_top || [])[0] || {{}},
        backtests.recommended_precision_next_step || {{}},
        backtests.recommended_precision_runtime_next_step || {{}},
        runtimeExpansionValue,
        runtimeExpansionMode,
        backtests.precision_capture_gate_comparison || {{}},
        backtests.runtime_precision_capture_gate || {{}},
        backtests.runtime_success_coverage_audit || {{}},
        uncoveredShadowValue,
        uncoveredShadowMode,
        backtests.enter_100_promotion || {{}},
      );
    }}

    function renderRows(payload) {{
      const rows = payload.board || [];
      $('tableBody').innerHTML = rows.map((row, index) => {{
        const report = row.report || {{ status: 'idle' }};
        const status = report.status || 'idle';
        const sourceTags = (row.source_tags || []).map((tag) => `<span class="tag ${{esc(tag)}}">${{esc(tag)}}</span>`).join('');
        const reportLabel = status === 'done' ? 'done' : status === 'running' ? 'running' : status === 'queued' ? 'queued' : status === 'failed' ? 'failed' : 'idle';
        const capturedM5 = Number(row.initial_m5_change_pct || 0);
        const capturedLine = capturedM5 ? `<span class="muted">captured ${{fmtPct(capturedM5)}} · buys ${{Number(row.initial_m5_buys || 0)}}</span>` : '';
        const outcomeStatus = String(row.alert_outcome_status_1h || '').trim();
        const outcomeLabel = outcomeStatus === 'hit_100'
          ? '1h outcome HIT'
          : outcomeStatus === 'miss_100'
            ? '1h outcome MISS'
            : outcomeStatus === 'pending_1h'
              ? '1h outcome PENDING'
              : '1h outcome --';
        const outcome6Status = String(row.alert_outcome_status_6h || '').trim();
        const outcome6Label = outcome6Status === 'hit_100'
          ? '6h outcome HIT'
          : outcome6Status === 'miss_100'
            ? '6h outcome MISS'
            : outcome6Status === 'pending_6h'
              ? '6h outcome PENDING'
              : '6h outcome --';
        const outcomeLine = `<span class="muted">${{outcomeLabel}} ${{outcomeStatus ? fmtPct(row.alert_gain_pct_1h) : '--'}}</span><span class="muted">Alert MC ${{fmtMoney(row.alert_market_cap_usd)}} · Peak 1h MC ${{fmtMoney(row.alert_peak_market_cap_usd_1h)}}</span><span class="muted">${{outcome6Label}} ${{outcome6Status ? fmtPct(row.alert_gain_pct_6h) : '--'}} · Peak 6h MC ${{fmtMoney(row.alert_peak_market_cap_usd_6h)}}</span>`;
        const coverageWatch = String(row.forward_audit_action || '').trim()
          ? `<span class="tag warn">coverage watch ${{esc(row.forward_audit_action)}} ${{esc(row.forward_audit_reason || '')}}</span><span class="token-sub">forward_audit_action=${{esc(row.forward_audit_action || '')}}</span>`
          : '';
        return `
          <tr>
            <td class="metric">${{index + 1}}</td>
            <td>
              <a class="token-link" href="${{esc(row.url || row.debot_url || '#')}}" target="_blank" rel="noreferrer">${{esc(row.symbol || '?')}}</a>
              <span class="token-sub">${{esc(row.token_address || '')}}</span>
              <div class="source-tags">${{sourceTags}}</div>
              ${{coverageWatch}}
            </td>
            <td>
              <div class="metric"><span class="strong">${{esc(row.latest_event_type || row.primary_source || '--')}}</span>${{esc(fmtWhen(row.latest_event_time))}}</div>
              <div class="meta-tags"><span class="tag">${{esc(row.name || '')}}</span></div>
            </td>
            <td class="metric">
              <span class="strong">${{fmtMoney(row.market_cap_usd)}}</span>
              <span class="muted">${{fmtMoney(row.liquidity_usd)}}</span>
              ${{outcomeLine}}
            </td>
            <td class="metric">
              <span class="strong">m5 live ${{fmtPct(row.m5_change_pct)}}</span>
              ${{capturedLine}}
              <span class="muted">h1 ${{fmtPct(row.h1_change_pct)}}</span>
              <span class="muted">h6 ${{fmtPct(row.h6_change_pct)}}</span>
              <span class="muted">1m ${{fmtPct(row.one_minute_diff_pct)}}</span>
            </td>
            <td class="metric">
              <span class="strong">Debot KOL ${{Number(row.kols || 0)}}</span>
              <span class="muted">Priority ${{Number(row.report_priority_score || 0)}} · Smart ${{Number(row.smart_wallet_count || 0)}}</span>
              <span class="muted">KOL holders ${{Number(row.kol_hold_count || 0)}}</span>
            </td>
            <td>
              <span class="status ${{esc(reportLabel)}}">${{esc(reportLabel)}}</span>
              <div class="token-sub">${{esc(report.last_error || report.report_excerpt || '')}}</div>
            </td>
            <td>
              <button class="btn" onclick="viewReport('${{esc(row.token_address)}}')">查看</button>
            </td>
          </tr>
        `;
      }}).join('');
    }}

    async function fetchLive(silent=false) {{
      const res = await fetch(`${{API_BASE}}/api/live`);
      const payload = await res.json();
      state.live = payload;
      updateSummary(payload);
      renderRows(payload);
      if (state.selectedToken && state.reportModalOpen) {{
        await viewReport(state.selectedToken, {{ keepQuiet: true, preserveBody: true }});
      }}
      if (!silent) flash(payload.last_error || 'Live board refreshed');
      return payload;
    }}

    async function viewReport(token, options={{}}) {{
      const keepQuiet = Boolean(options.keepQuiet);
      const preserveBody = Boolean(options.preserveBody);
      const requestId = ++state.reportRefreshToken;
      state.selectedToken = token;
      openReportModal();
      $('modalToken').textContent = token;
      if (!preserveBody) {{
        $('reportTitle').textContent = token;
        $('reportSub').textContent = 'Loading report…';
        $('reportActions').innerHTML = '';
        $('reportBody').textContent = 'Loading report…';
      }}
      try {{
        const res = await fetch(`${{API_BASE}}/api/report?token=${{encodeURIComponent(token)}}`);
        const payload = await res.json();
        if (requestId !== state.reportRefreshToken || token !== state.selectedToken) return;
        const status = payload.status || 'idle';
        const row = (state.live?.board || []).find((item) => item.token_address === token) || {{}};
        $('reportTitle').textContent = `${{row.symbol || token}} · ${{status}}`;
        $('reportSub').textContent = `Trigger ${{row.latest_event_type || '--'}} · ${{fmtWhen(row.latest_event_time)}}`;
        const actions = [];
        if (payload.report_url) actions.push(`<a class="btn" href="${{esc(payload.report_url)}}" target="_blank" rel="noreferrer">Open Markdown</a>`);
        actions.push(`<button class="btn" onclick="enqueueManual('${{esc(token)}}')">Enqueue</button>`);
        $('reportActions').innerHTML = actions.join('');
        $('reportBody').textContent = payload.markdown || payload.last_error || payload.report_excerpt || (status === 'running' ? '报告生成中，前端会自动刷新。' : status === 'queued' ? '已进入队列，等待 worker 拉起。' : '该 token 还没有完成报告。');
      }} catch (error) {{
        if (requestId !== state.reportRefreshToken || token !== state.selectedToken) return;
        $('reportSub').textContent = 'Report fetch failed';
        $('reportBody').textContent = `报告请求失败：${{error?.message || error}}`;
        if (!keepQuiet) flash(`Report fetch failed: ${{error?.message || error}}`, true);
      }}
    }}

    async function enqueueVisible() {{
      const res = await fetch(`${{API_BASE}}/api/enqueue-visible`);
      const payload = await res.json();
      flash(`Eligible queued: ${{payload.queued || 0}}, skipped/not Dex eligible/already queued: ${{payload.skipped || 0}}`);
      await fetchLive(true);
    }}

    async function enqueueManual(raw) {{
      const value = raw || $('manualInput').value.trim();
      if (!value) return;
      const res = await fetch(`${{API_BASE}}/api/enqueue?token=${{encodeURIComponent(value)}}`);
      const payload = await res.json();
      flash(payload.ok ? `Queued ${{payload.token_address}}` : `Manual enqueue failed: ${{payload.error || 'unknown'}}`, !payload.ok);
      await fetchLive(true);
      if (payload.ok) viewReport(payload.token_address, {{ keepQuiet: true }});
    }}

    $('refreshButton').addEventListener('click', () => fetchLive());
    $('generateVisibleButton').addEventListener('click', enqueueVisible);
    $('manualEnqueueButton').addEventListener('click', () => enqueueManual());
    $('toggleReportModalButton').addEventListener('click', toggleReportModal);
    $('closeReportModalButton').addEventListener('click', closeReportModal);
    $('reportModalBackdrop').addEventListener('click', closeReportModal);
    document.addEventListener('keydown', (event) => {{ if (event.key === 'Escape' && state.reportModalOpen) closeReportModal(); }});
    $('manualInput').addEventListener('keydown', (event) => {{ if (event.key === 'Enter') enqueueManual(); }});

    closeReportModal();
    fetchLive().catch((error) => flash(`初始化失败：${{error.message || error}}`, true));
    setInterval(renderCountdown, 1000);
    setInterval(() => fetchLive(true).catch(() => null), 5000);
  </script>
</body>
</html>
"""
