from __future__ import annotations


def render_strategy_dashboard_index(*, api_port: int = 39083) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ETH Strategy Atlas</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #090d11;
      --bg-soft: #10161d;
      --panel: rgba(12, 18, 25, 0.88);
      --panel-strong: rgba(16, 24, 34, 0.96);
      --line: rgba(146, 173, 201, 0.16);
      --line-strong: rgba(146, 173, 201, 0.28);
      --ink: #eef5ff;
      --muted: #8fa2b8;
      --teal: #78e0d8;
      --amber: #f1c27a;
      --rose: #ff8f9b;
      --violet: #af9cff;
      --ok: #83f0b7;
      --warn: #ffd27b;
      --danger: #ff8f9b;
      --shadow: 0 32px 70px rgba(0,0,0,.35);
      --radius-lg: 28px;
      --radius-md: 18px;
      --radius-sm: 12px;
      --display: "Fraunces", serif;
      --mono: "IBM Plex Mono", monospace;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(120,224,216,0.12), transparent 30%),
        radial-gradient(circle at top right, rgba(175,156,255,0.12), transparent 24%),
        linear-gradient(180deg, #0a1015 0%, #070b0f 100%);
      font: 13px/1.55 var(--mono);
    }}
    body::before {{
      content: "";
      position: fixed;
      inset: 0;
      pointer-events: none;
      background-image:
        linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px);
      background-size: 28px 28px;
      mask-image: radial-gradient(circle at center, black 56%, transparent 100%);
      opacity: .45;
    }}
    .shell {{ max-width: 1660px; margin: 0 auto; padding: 24px; position: relative; z-index: 1; }}
    .hero {{
      display: grid;
      grid-template-columns: minmax(0, 1.4fr) minmax(320px, .9fr);
      gap: 18px;
      margin-bottom: 18px;
    }}
    .hero-card, .matrix-card, .detail-card, .status-card {{
      border: 1px solid var(--line);
      background: linear-gradient(180deg, rgba(12,18,25,.92), rgba(10,14,20,.86));
      box-shadow: var(--shadow);
      border-radius: var(--radius-lg);
      backdrop-filter: blur(20px);
    }}
    .hero-card {{ padding: 28px 30px; position: relative; overflow: hidden; }}
    .hero-card::after {{
      content: "";
      position: absolute;
      inset: 0;
      background: linear-gradient(125deg, rgba(120,224,216,.09), transparent 30%, rgba(241,194,122,.04) 70%, transparent 100%);
      pointer-events: none;
    }}
    .eyebrow {{ color: var(--teal); letter-spacing: .24em; text-transform: uppercase; font-size: 11px; margin-bottom: 14px; }}
    h1 {{ margin: 0; font: 700 46px/1.02 var(--display); letter-spacing: -.04em; }}
    .hero-copy {{ margin: 14px 0 0; max-width: 760px; color: #c7d7ea; font-size: 14px; line-height: 1.75; }}
    .hero-meta {{ margin-top: 22px; display:flex; flex-wrap: wrap; gap: 10px; }}
    .chip {{
      display: inline-flex; align-items: center; gap: 8px;
      padding: 9px 12px; border-radius: 999px; border: 1px solid var(--line);
      background: rgba(255,255,255,.03); color: var(--muted); font-size: 12px;
    }}
    .chip strong {{ color: var(--ink); font-weight: 600; }}
    .hero-stats {{ display:grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 14px; padding: 22px; }}
    .stat-card {{ padding: 18px; border: 1px solid var(--line); border-radius: var(--radius-md); background: rgba(255,255,255,.03); }}
    .stat-card small {{ display:block; color: var(--muted); text-transform: uppercase; letter-spacing: .14em; font-size: 10px; margin-bottom: 10px; }}
    .stat-card strong {{ display:block; font: 700 28px/1 var(--display); letter-spacing: -.04em; }}
    .stat-card span {{ display:block; margin-top: 10px; color: #c7d7ea; line-height: 1.7; }}
    .layout {{ display:grid; grid-template-columns: minmax(320px, 420px) minmax(0, 1fr); gap: 18px; }}
    .matrix-card {{ padding: 18px; }}
    .detail-card {{ padding: 18px; min-height: 960px; }}
    .section-head {{ display:flex; justify-content:space-between; align-items:flex-end; gap: 12px; margin-bottom: 14px; }}
    .section-head h2 {{ margin:0; font:700 26px/1.05 var(--display); letter-spacing:-.03em; }}
    .section-head p {{ margin:8px 0 0; color: var(--muted); max-width: 520px; line-height: 1.6; }}
    .section-pill {{ color: var(--teal); text-transform: uppercase; letter-spacing: .16em; font-size: 10px; }}
    .strategy-grid {{ display:grid; gap: 12px; }}
    .strategy-tile {{
      border: 1px solid var(--line); border-radius: 20px; background: rgba(255,255,255,.025);
      padding: 16px; cursor: pointer; transition: transform .18s ease, border-color .18s ease, background .18s ease;
      box-shadow: inset 0 1px 0 rgba(255,255,255,.03);
    }}
    .strategy-tile:hover {{ transform: translateY(-2px); border-color: rgba(255,255,255,.25); background: rgba(255,255,255,.045); }}
    .strategy-tile.active {{ border-color: var(--accent, var(--teal)); background: linear-gradient(180deg, rgba(255,255,255,.05), rgba(255,255,255,.02)); box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent) 45%, transparent); }}
    .tile-top {{ display:flex; justify-content:space-between; gap:10px; align-items:flex-start; }}
    .tile-title {{ font: 700 22px/1 var(--display); letter-spacing: -.03em; }}
    .tile-sub {{ margin-top: 8px; color: var(--muted); font-size: 12px; line-height: 1.65; }}
    .badge {{ display:inline-flex; align-items:center; gap:6px; border-radius:999px; padding:6px 9px; border:1px solid var(--line); font-size:11px; color: var(--muted); }}
    .badge.ok {{ color: var(--ok); background: rgba(131,240,183,.08); border-color: rgba(131,240,183,.18); }}
    .badge.warn {{ color: var(--warn); background: rgba(255,210,123,.08); border-color: rgba(255,210,123,.18); }}
    .badge.danger {{ color: var(--danger); background: rgba(255,143,155,.08); border-color: rgba(255,143,155,.18); }}
    .tile-metrics {{ display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 10px; margin-top: 14px; }}
    .mini {{ padding: 10px 11px; border-radius: 14px; background: rgba(255,255,255,.025); border: 1px solid rgba(255,255,255,.05); }}
    .mini small {{ display:block; color: var(--muted); font-size: 10px; text-transform: uppercase; letter-spacing: .14em; margin-bottom: 8px; }}
    .mini strong {{ display:block; font-size: 14px; color: var(--ink); }}
    .detail-hero {{
      border: 1px solid var(--line);
      border-radius: 24px;
      padding: 20px;
      background: linear-gradient(160deg, rgba(255,255,255,.04), rgba(255,255,255,.02));
      margin-bottom: 16px;
    }}
    .detail-meta {{ display:flex; flex-wrap:wrap; gap: 10px; margin-top: 12px; }}
    .kpi-grid {{ display:grid; grid-template-columns: repeat(5, minmax(0,1fr)); gap: 12px; margin: 18px 0; }}
    .kpi {{ padding: 14px; border-radius: 16px; border:1px solid var(--line); background: rgba(255,255,255,.03); }}
    .kpi small {{ display:block; color: var(--muted); text-transform: uppercase; letter-spacing: .12em; font-size: 10px; margin-bottom: 10px; }}
    .kpi strong {{ display:block; font:700 22px/1 var(--display); letter-spacing:-.03em; }}
    .process-grid {{ display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 12px; margin-bottom: 18px; }}
    .status-card {{ padding: 14px; border-radius: 18px; }}
    .status-card small {{ display:block; color: var(--muted); text-transform: uppercase; letter-spacing: .12em; font-size: 10px; margin-bottom: 10px; }}
    .status-card strong {{ display:block; font-size: 14px; }}
    .toolbar {{ display:flex; justify-content:space-between; gap: 12px; align-items:center; margin-bottom: 14px; flex-wrap:wrap; }}
    .toolbar .filters {{ display:flex; gap: 8px; flex-wrap: wrap; }}
    .filter-btn {{
      border:1px solid var(--line); background: rgba(255,255,255,.03); color: var(--muted);
      border-radius: 999px; padding: 8px 12px; cursor:pointer; font: 12px/1 var(--mono);
    }}
    .filter-btn.active {{ color: var(--ink); border-color: var(--teal); box-shadow: 0 0 0 1px rgba(120,224,216,.16); }}
    .table-wrap {{ border:1px solid var(--line); border-radius: 18px; overflow:auto; max-height: 640px; background: rgba(0,0,0,.12); }}
    table {{ width:100%; border-collapse: collapse; min-width: 1320px; }}
    th, td {{ padding: 12px 12px; border-bottom: 1px solid rgba(255,255,255,.06); vertical-align: top; }}
    th {{ position: sticky; top: 0; z-index: 1; background: rgba(9,13,18,.95); color: var(--muted); font-size: 10px; letter-spacing: .14em; text-transform: uppercase; text-align:left; }}
    tbody tr:hover {{ background: rgba(255,255,255,.025); }}
    .token {{ display:grid; gap: 6px; }}
    .token a {{ color: var(--ink); text-decoration: none; font-weight: 600; }}
    .subline {{ color: var(--muted); font-size: 11px; line-height: 1.55; word-break: break-all; }}
    .metric-stack {{ display:grid; gap: 4px; }}
    .metric-stack strong {{ color: var(--ink); }}
    .metric-stack span {{ color: var(--muted); font-size: 11px; }}
    .pill-row {{ display:flex; gap: 6px; flex-wrap: wrap; }}
    .pill {{ padding: 5px 8px; border-radius: 999px; background: rgba(255,255,255,.03); border:1px solid rgba(255,255,255,.07); color: var(--muted); font-size: 10px; }}
    .empty {{ display:grid; place-items:center; min-height: 360px; color: var(--muted); text-align:center; padding: 24px; border:1px dashed var(--line); border-radius: 22px; }}
    .empty strong {{ display:block; color: var(--ink); font:700 28px/1.05 var(--display); margin-bottom: 12px; }}
    .flash {{ color: var(--muted); font-size: 11px; }}
    .anchor-link {{ color: var(--teal); text-decoration: none; }}
    @media (max-width: 1360px) {{
      .hero, .layout {{ grid-template-columns: 1fr; }}
      .kpi-grid {{ grid-template-columns: repeat(2, minmax(0,1fr)); }}
      .process-grid {{ grid-template-columns: 1fr; }}
    }}
    @media (max-width: 820px) {{
      .shell {{ padding: 14px; }}
      h1 {{ font-size: 34px; }}
      .hero-stats, .tile-metrics, .kpi-grid {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <main class="shell">
    <section class="hero">
      <article class="hero-card">
        <div class="eyebrow">quant command · live observability</div>
        <h1>ETH Strategy Atlas</h1>
        <p class="hero-copy">把 baseline、evidence、time-bucket、KOL veto 等实时策略拉到同一块指挥台上：看清谁在跑、跑了多久、报了多少、成熟了多少、命中了多少真金狗，以及每一笔正式报警的真实战果。</p>
        <div class="hero-meta">
          <span class="chip"><strong id="generatedAt">--</strong> latest refresh</span>
          <span class="chip"><strong id="runningCount">0</strong> strategies online</span>
          <span class="chip"><strong id="totalStrategies">0</strong> tracked lanes</span>
        </div>
      </article>
      <article class="hero-card hero-stats">
        <section class="stat-card">
          <small>Primary Mission</small>
          <strong>Formal ACC</strong>
          <span>所有策略统一看真正式报警 ACC，而不是只看报警热闹不热闹。</span>
        </section>
        <section class="stat-card">
          <small>Drill Down</small>
          <strong>1h Gold / 6h Gold</strong>
          <span>点进单策略直接看每笔报警的 Alert MC、Peak MC、1h/6h 成熟状态与历史最高。</span>
        </section>
        <section class="stat-card">
          <small>Runtime</small>
          <strong>Process Uptime</strong>
          <span>监控 monitor / observer / audit 三条进程的存活和运行时长，避免“策略挂了还以为在跑”。</span>
        </section>
        <section class="stat-card">
          <small>Decision Quality</small>
          <strong>Live Provenance</strong>
          <span>保留 strategy branch、adjudicator mode、decision path，后续优化不会混账。</span>
        </section>
      </article>
    </section>

    <section class="layout">
      <article class="matrix-card">
        <div class="section-head">
          <div>
            <div class="section-pill">strategy matrix</div>
            <h2>Strategies</h2>
            <p>横向比较每条策略的正式报警、已成熟数、1h/6h 命中、真 ACC、运行状态与 uptime。</p>
          </div>
          <div class="flash" id="matrixFlash">booting…</div>
        </div>
        <div id="strategyGrid" class="strategy-grid"></div>
      </article>

      <article class="detail-card">
        <div id="strategyDetail" class="empty">
          <div>
            <strong>Pick a strategy</strong>
            <span>左侧选择一条策略后，这里会展开量化管理详情、进程状态和报警战绩。</span>
          </div>
        </div>
      </article>
    </section>
  </main>

  <script>
    const API_BASE = `http://127.0.0.1:{api_port}`;
    const state = {{
      dashboard: null,
      selectedId: null,
      selectedDetail: null,
      alertFilter: 'all',
    }};

    const strategyGridEl = document.getElementById('strategyGrid');
    const strategyDetailEl = document.getElementById('strategyDetail');
    const generatedAtEl = document.getElementById('generatedAt');
    const runningCountEl = document.getElementById('runningCount');
    const totalStrategiesEl = document.getElementById('totalStrategies');
    const matrixFlashEl = document.getElementById('matrixFlash');

    function fmtNumber(value) {{
      const n = Number(value || 0);
      if (!Number.isFinite(n)) return '--';
      if (Math.abs(n) >= 1_000_000_000) return `${{(n / 1_000_000_000).toFixed(2)}}B`;
      if (Math.abs(n) >= 1_000_000) return `${{(n / 1_000_000).toFixed(2)}}M`;
      if (Math.abs(n) >= 1_000) return `${{(n / 1_000).toFixed(1)}}K`;
      return n.toFixed(0);
    }}

    function fmtPct(value) {{
      const n = Number(value || 0);
      return Number.isFinite(n) ? `${{n.toFixed(2)}}%` : '--';
    }}

    function fmtDate(ts) {{
      const n = Number(ts || 0);
      if (!n) return '--';
      return new Date(n * 1000).toLocaleString('en-US', {{ hour12: false }});
    }}

    function fmtDuration(sec) {{
      const n = Number(sec || 0);
      if (!Number.isFinite(n) || n <= 0) return '--';
      const d = Math.floor(n / 86400);
      const h = Math.floor((n % 86400) / 3600);
      const m = Math.floor((n % 3600) / 60);
      const s = Math.floor(n % 60);
      if (d) return `${{d}}d ${{h}}h ${{m}}m`;
      if (h) return `${{h}}h ${{m}}m`;
      if (m) return `${{m}}m ${{s}}s`;
      return `${{s}}s`;
    }}

    function statusClass(status) {{
      const s = String(status || '').toLowerCase();
      if (['ok', 'up', 'scanning'].includes(s)) return 'ok';
      if (s.includes('pending') || s.includes('queue')) return 'warn';
      return s ? 'danger' : 'warn';
    }}

    function alertTone(row) {{
      if (Number(row.gold_dog_success_1h || 0) === 1) return 'ok';
      if (String(row.status || '').startsWith('miss')) return 'danger';
      if (String(row.status || '').startsWith('pending')) return 'warn';
      return '';
    }}

    async function fetchJSON(path) {{
      const res = await fetch(`${{API_BASE}}${{path}}`);
      if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
      return await res.json();
    }}

    function renderStrategyGrid(strategies) {{
      strategyGridEl.innerHTML = '';
      for (const strategy of strategies) {{
        const tile = document.createElement('button');
        tile.className = 'strategy-tile' + (state.selectedId === strategy.id ? ' active' : '');
        tile.type = 'button';
        tile.style.setProperty('--accent', strategy.accent || '#78e0d8');
        tile.innerHTML = `
          <div class="tile-top">
            <div>
              <div class="tile-title">${{strategy.label}}</div>
              <div class="tile-sub">${{strategy.description || ''}}</div>
            </div>
            <span class="badge ${{statusClass(strategy.runtime?.status)}}">${{strategy.runtime?.status || 'unknown'}}</span>
          </div>
          <div class="tile-metrics">
            <div class="mini"><small>Formal ACC</small><strong>${{fmtPct(strategy.true_acc_pct)}}</strong></div>
            <div class="mini"><small>Completed</small><strong>${{fmtNumber(strategy.completed_alerts)}}</strong></div>
            <div class="mini"><small>1h Gold</small><strong>${{fmtNumber(strategy.gold_hits)}}</strong></div>
            <div class="mini"><small>6h Gold</small><strong>${{fmtNumber(strategy.gold_hits_6h)}}</strong></div>
            <div class="mini"><small>Uptime</small><strong>${{fmtDuration(strategy.runtime?.uptime_sec)}}</strong></div>
            <div class="mini"><small>Queue</small><strong>${{fmtNumber(strategy.runtime?.queue?.depth)}}</strong></div>
          </div>
          <div class="detail-meta" style="margin-top:12px;">
            <span class="chip"><strong>${{strategy.port}}</strong> port</span>
            <span class="chip"><strong>${{strategy.total_alerts}}</strong> formal alerts</span>
            <span class="chip"><strong>${{strategy.pending_alerts}}</strong> pending</span>
          </div>
        `;
        tile.addEventListener('click', () => selectStrategy(strategy.id));
        strategyGridEl.appendChild(tile);
      }}
    }}

    function renderProcessCards(processes) {{
      const items = (processes || []).map((proc) => `
        <section class="status-card">
          <small>${{proc.name}}</small>
          <strong>${{proc.running ? 'running' : 'down'}}</strong>
          <div class="detail-meta">
            <span class="chip"><strong>${{proc.pid || '--'}}</strong> pid</span>
            <span class="chip"><strong>${{fmtDuration(proc.uptime_sec)}}</strong> uptime</span>
          </div>
        </section>
      `);
      return `<div class="process-grid">${{items.join('')}}</div>`;
    }}

    function renderAlertRows(rows) {{
      const filtered = (rows || []).filter((row) => {{
        if (state.alertFilter === 'gold') return Number(row.gold_dog_success_1h || 0) === 1;
        if (state.alertFilter === 'miss') return String(row.status || '').startsWith('miss');
        if (state.alertFilter === 'pending') return String(row.status || '').startsWith('pending');
        return true;
      }});
      if (!filtered.length) {{
        return `<tr><td colspan="9" class="subline">No alerts in this filter.</td></tr>`;
      }}
      return filtered.map((row) => `
        <tr>
          <td>
            <div class="token">
              <a href="${{row.debot_url || '#'}}" class="anchor-link" target="_blank" rel="noreferrer">${{row.symbol || '—'}}</a>
              <span class="subline">${{row.token_address || '—'}}</span>
              <div class="pill-row">
                <span class="pill">${{row.candidate_class || '—'}}</span>
                <span class="pill">${{row.kols || 0}} KOL</span>
                <span class="pill">${{row.holder_count || 0}} holders</span>
              </div>
            </div>
          </td>
          <td class="metric-stack"><strong>${{fmtDate(row.trigger_ts)}}</strong><span>${{row.strategy_branch || row.strategy_experiment_id || '--'}}</span></td>
          <td class="metric-stack"><strong>${{fmtNumber(row.alert_market_cap_usd)}}</strong><span>alert MC</span></td>
          <td class="metric-stack"><strong>${{fmtNumber(row.peak_market_cap_usd_1h)}}</strong><span>${{fmtPct(row.gain_pct_1h)}} · 1h peak</span></td>
          <td class="metric-stack"><strong>${{fmtNumber(row.peak_market_cap_usd_6h)}}</strong><span>${{fmtPct(row.gain_pct_6h)}} · 6h peak</span></td>
          <td><span class="badge ${{alertTone(row)}}">${{row.status || '--'}}</span></td>
          <td><span class="badge ${{Number(row.gold_dog_success_1h || 0) ? 'ok' : statusClass(row.status)}}">${{Number(row.gold_dog_success_1h || 0) ? 'gold' : 'no'}}</span></td>
          <td><span class="badge ${{Number(row.gold_dog_success_6h || 0) ? 'ok' : statusClass(row.status_6h)}}">${{Number(row.gold_dog_success_6h || 0) ? 'gold' : 'no'}}</span></td>
          <td>
            <div class="metric-stack">
              <strong>${{fmtPct(row.m5_change_pct)}}</strong>
              <span>1m ${{fmtPct(row.one_minute_diff_pct)}} · ${{row.adjudicator_result || '--'}}</span>
              <span>${{row.decision_path || '--'}}</span>
            </div>
          </td>
        </tr>
      `).join('');
    }}

    function renderStrategyDetail(detail) {{
      const strategy = detail.strategy || {{}};
      const summary = detail.summary || {{}};
      const runtime = detail.runtime || {{}};
      strategyDetailEl.innerHTML = `
        <section class="detail-hero" style="--accent:${{strategy.accent || '#78e0d8'}};">
          <div class="section-pill">strategy detail</div>
          <div class="section-head" style="margin-bottom:0;">
            <div>
              <h2>${{strategy.label || 'Unknown strategy'}}</h2>
              <p>${{strategy.description || ''}}</p>
            </div>
            <span class="badge ${{statusClass(runtime.status)}}">${{runtime.status || 'unknown'}}</span>
          </div>
          <div class="detail-meta">
            <span class="chip"><strong>${{strategy.port || '--'}}</strong> port</span>
            <span class="chip"><strong>${{fmtDuration(runtime.uptime_sec)}}</strong> runtime</span>
            <span class="chip"><strong>${{fmtDate(runtime.last_refresh_at)}}</strong> last refresh</span>
            <span class="chip"><strong>${{strategy.adjudicator_mode || 'n/a'}}</strong> mode</span>
          </div>
        </section>

        <div class="kpi-grid">
          <section class="kpi"><small>Formal ACC</small><strong>${{fmtPct(summary.true_acc_pct)}}</strong></section>
          <section class="kpi"><small>Completed</small><strong>${{fmtNumber(summary.completed_alerts)}}</strong></section>
          <section class="kpi"><small>Pending</small><strong>${{fmtNumber(summary.pending_alerts)}}</strong></section>
          <section class="kpi"><small>1h Gold</small><strong>${{fmtNumber(summary.gold_hits)}}</strong></section>
          <section class="kpi"><small>6h Gold</small><strong>${{fmtNumber(summary.gold_hits_6h)}}</strong></section>
        </div>

        ${{renderProcessCards(runtime.processes)}}

        <div class="toolbar">
          <div>
            <div class="section-pill">alert ledger</div>
            <div class="flash">showing latest ${{detail.alerts?.length || 0}} rows · 6h ACC ${{fmtPct(summary.true_acc_6h_pct)}}</div>
          </div>
          <div class="filters">
            <button class="filter-btn ${{state.alertFilter === 'all' ? 'active' : ''}}" data-filter="all">All</button>
            <button class="filter-btn ${{state.alertFilter === 'gold' ? 'active' : ''}}" data-filter="gold">Gold</button>
            <button class="filter-btn ${{state.alertFilter === 'miss' ? 'active' : ''}}" data-filter="miss">Miss</button>
            <button class="filter-btn ${{state.alertFilter === 'pending' ? 'active' : ''}}" data-filter="pending">Pending</button>
          </div>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Token</th>
                <th>Trigger</th>
                <th>Alert MC</th>
                <th>Peak 1h MC</th>
                <th>Peak 6h MC</th>
                <th>1h Status</th>
                <th>1h Gold</th>
                <th>6h Gold</th>
                <th>Provenance / Tape</th>
              </tr>
            </thead>
            <tbody id="strategyAlertRows">${{renderAlertRows(detail.alerts || [])}}</tbody>
          </table>
        </div>
      `;
      strategyDetailEl.querySelectorAll('.filter-btn').forEach((btn) => {{
        btn.addEventListener('click', () => {{
          state.alertFilter = btn.dataset.filter;
          renderStrategyDetail(detail);
        }});
      }});
    }}

    async function selectStrategy(id) {{
      state.selectedId = id;
      matrixFlashEl.textContent = `loading ${{id}}…`;
      renderStrategyGrid(state.dashboard?.strategies || []);
      const detail = await fetchJSON(`/api/dashboard/strategy?id=${{encodeURIComponent(id)}}&limit=250`);
      state.selectedDetail = detail;
      renderStrategyDetail(detail);
      matrixFlashEl.textContent = `watching ${{detail.strategy?.label || id}}`;
    }}

    async function boot() {{
      try {{
        const payload = await fetchJSON('/api/dashboard');
        state.dashboard = payload;
        generatedAtEl.textContent = payload.generated_at_utc || '--';
        runningCountEl.textContent = String(payload.running_count || 0);
        totalStrategiesEl.textContent = String(payload.total_strategies || 0);
        renderStrategyGrid(payload.strategies || []);
        const strategyFromUrl = new URLSearchParams(window.location.search).get('strategy');
        const firstId = strategyFromUrl || payload.strategies?.[0]?.id;
        if (firstId) await selectStrategy(firstId);
      }} catch (error) {{
        matrixFlashEl.textContent = `dashboard error · ${{error.message}}`;
        strategyDetailEl.innerHTML = `<div class="empty"><div><strong>Dashboard offline</strong><span>${{error.message}}</span></div></div>`;
      }}
    }}

    boot();
    window.setInterval(boot, 30000);
  </script>
</body>
</html>
"""
