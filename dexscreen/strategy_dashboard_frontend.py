from __future__ import annotations


def render_strategy_dashboard_index(*, api_port: int = 39083) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ETH 策略总控台</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #0c1218;
      --bg-soft: #15212d;
      --panel: rgba(22, 31, 42, 0.96);
      --panel-strong: rgba(28, 40, 52, 0.985);
      --line: rgba(150, 168, 186, 0.20);
      --line-strong: rgba(150, 168, 186, 0.34);
      --ink: #eef4fb;
      --muted: #a8b7c6;
      --teal: #93ddd2;
      --amber: #e3c68b;
      --rose: #eea6af;
      --ok: #8fd9cc;
      --warn: #ecd08b;
      --danger: #ee9aa4;
      --shadow: 0 24px 56px rgba(0, 0, 0, .30);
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
        radial-gradient(circle at top left, rgba(147,221,210,0.10), transparent 26%),
        radial-gradient(circle at 86% 0%, rgba(227,198,139,0.08), transparent 18%),
        linear-gradient(180deg, #101922 0%, #0a1016 100%);
      font: 13px/1.55 var(--mono);
      font-variant-numeric: tabular-nums;
    }}
    body::before {{
      content: "";
      position: fixed;
      inset: 0;
      pointer-events: none;
      background-image:
        linear-gradient(rgba(255,255,255,0.024) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.024) 1px, transparent 1px);
      background-size: 28px 28px;
      mask-image: radial-gradient(circle at center, black 56%, transparent 100%);
      opacity: .48;
    }}
    .shell {{ max-width: 1760px; margin: 0 auto; padding: 18px 24px 24px; position: relative; z-index: 1; }}
    .hero {{ display: grid; gap: 14px; margin-bottom: 14px; }}
    .hero-card, .matrix-card, .detail-card, .status-card {{
      border: 1px solid var(--line);
      background: linear-gradient(180deg, rgba(20, 29, 39, .97), rgba(14, 20, 28, .94));
      box-shadow: var(--shadow);
      border-radius: var(--radius-lg);
      backdrop-filter: blur(18px);
    }}
    .hero-card {{ padding: 22px 24px; position: relative; overflow: hidden; }}
    .hero-card::after {{
      content: "";
      position: absolute;
      inset: 0;
      background: linear-gradient(120deg, rgba(147,221,210,.08), transparent 28%, rgba(227,198,139,.05) 72%, transparent 100%);
      pointer-events: none;
    }}
    .hero-top {{ display:flex; justify-content:space-between; gap:16px; align-items:flex-start; flex-wrap:wrap; }}
    .eyebrow {{ color: var(--teal); letter-spacing: .14em; font-size: 10px; margin-bottom: 10px; }}
    h1 {{ margin: 0; font: 700 40px/1 var(--display); letter-spacing: -.045em; }}
    .hero-copy {{ margin: 10px 0 0; max-width: 960px; color: #bcc8d3; font-size: 12px; line-height: 1.7; }}
    .hero-meta {{ display:flex; flex-wrap: wrap; gap: 8px; justify-content:flex-end; align-self:flex-start; }}
    .chip {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 11px;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,.05);
      color: var(--ink);
      font-size: 11px;
      white-space: nowrap;
    }}
    .chip strong {{ color: var(--ink); font-weight: 600; }}
    .layout {{ display:grid; grid-template-columns: minmax(360px, 450px) minmax(0, 1fr); gap: 16px; }}
    .matrix-card {{ padding: 20px; }}
    .detail-card {{ padding: 20px; min-height: 980px; }}
    .section-head {{ display:flex; justify-content:space-between; align-items:flex-end; gap:12px; margin-bottom:14px; }}
    .section-head h2 {{ margin:0; font:700 26px/1.05 var(--display); letter-spacing:-.03em; }}
    .section-head p {{ margin:8px 0 0; color: var(--muted); max-width: 540px; line-height: 1.6; }}
    .section-pill {{ color: var(--teal); letter-spacing: .12em; font-size: 10px; }}
    .strategy-grid {{ display:grid; gap: 14px; }}
    .strategy-tile {{
      border: 1px solid var(--line);
      border-radius: 20px;
      background: rgba(255,255,255,.045);
      padding: 18px;
      cursor: pointer;
      transition: transform .18s ease, border-color .18s ease, background .18s ease;
      box-shadow: inset 0 1px 0 rgba(255,255,255,.03);
      color: var(--ink);
      text-align: left;
    }}
    .strategy-tile:hover {{ transform: translateY(-2px); border-color: rgba(255,255,255,.30); background: rgba(255,255,255,.07); }}
    .strategy-tile.active {{
      border-color: var(--accent, var(--teal));
      background: linear-gradient(180deg, rgba(255,255,255,.085), rgba(255,255,255,.045));
      box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent) 52%, transparent);
    }}
    .tile-top {{ display:flex; justify-content:space-between; gap:10px; align-items:flex-start; }}
    .tile-title {{ font: 700 22px/1 var(--display); letter-spacing: -.03em; }}
    .tile-sub {{ margin-top: 8px; color: var(--muted); font-size: 11px; line-height: 1.65; }}
    .badge {{
      display:inline-flex;
      align-items:center;
      justify-content:center;
      gap:6px;
      min-height: 30px;
      border-radius:999px;
      padding:6px 10px;
      border:1px solid var(--line);
      font-size:11px;
      color: var(--ink);
      background: rgba(255,255,255,.04);
      white-space: nowrap;
    }}
    .badge.ok {{ color: var(--ok); background: rgba(143,217,204,.12); border-color: rgba(143,217,204,.28); }}
    .badge.warn {{ color: var(--warn); background: rgba(236,208,139,.13); border-color: rgba(236,208,139,.30); }}
    .badge.danger {{ color: var(--danger); background: rgba(238,154,164,.13); border-color: rgba(238,154,164,.28); }}
    .tile-metrics {{ display:grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 10px; margin-top: 14px; }}
    .mini, .kpi {{
      padding: 11px 12px;
      border-radius: 14px;
      background: rgba(255,255,255,.05);
      border: 1px solid rgba(255,255,255,.07);
      min-width: 0;
    }}
    .mini small, .kpi small, .status-card small {{
      display:block;
      color: var(--muted);
      font-size: 10px;
      letter-spacing: .06em;
      margin-bottom: 7px;
    }}
    .mini strong {{ display:block; font-size: 14px; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .mini span, .kpi span {{ display:block; margin-top: 6px; color: var(--muted); font-size: 10px; line-height: 1.45; }}
    .detail-hero {{
      border: 1px solid var(--line);
      border-radius: 24px;
      padding: 20px;
      background: linear-gradient(160deg, rgba(255,255,255,.065), rgba(255,255,255,.03));
      margin-bottom: 16px;
    }}
    .detail-meta {{ display:flex; flex-wrap:wrap; gap: 10px; margin-top: 12px; }}
    .kpi-grid {{ display:grid; grid-template-columns: repeat(6, minmax(0,1fr)); gap: 12px; margin: 18px 0; }}
    .kpi strong {{ display:block; font:700 22px/1 var(--display); letter-spacing:-.03em; }}
    .process-grid {{ display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 12px; margin-bottom: 18px; }}
    .status-card {{ padding: 14px; border-radius: 18px; }}
    .status-card strong {{ display:block; font-size: 14px; }}
    .toolbar {{ display:flex; justify-content:space-between; gap: 12px; align-items:center; margin-bottom: 14px; flex-wrap:wrap; }}
    .filters {{ display:flex; gap: 8px; flex-wrap: wrap; }}
    .filter-btn {{
      border:1px solid var(--line);
      background: rgba(255,255,255,.05);
      color: var(--ink);
      border-radius: 999px;
      padding: 8px 12px;
      cursor:pointer;
      font: 12px/1 var(--mono);
    }}
    .filter-btn.active {{ color: var(--ink); border-color: var(--teal); background: rgba(147,221,210,.08); box-shadow: 0 0 0 1px rgba(147,221,210,.18); }}
    .table-wrap {{ border:1px solid var(--line); border-radius: 18px; overflow:auto; max-height: 690px; background: rgba(255,255,255,.03); }}
    table {{ width:100%; border-collapse: collapse; min-width: 1120px; table-layout: fixed; }}
    col.col-token {{ width: 22%; }}
    col.col-trigger {{ width: 14%; }}
    col.col-mc {{ width: 10%; }}
    col.col-peak1 {{ width: 12%; }}
    col.col-peak6 {{ width: 12%; }}
    col.col-status {{ width: 9%; }}
    col.col-gold {{ width: 8%; }}
    col.col-provenance {{ width: 15%; }}
    th, td {{ padding: 12px 12px; border-bottom: 1px solid rgba(255,255,255,.06); vertical-align: top; overflow-wrap: anywhere; }}
    th {{
      position: sticky;
      top: 0;
      z-index: 1;
      background: rgba(17,24,33,.98);
      color: #cad4de;
      font-size: 10px;
      letter-spacing: .08em;
      text-align:left;
      white-space: nowrap;
    }}
    tbody tr:hover {{ background: rgba(255,255,255,.042); }}
    .token {{ display:grid; gap: 6px; min-width: 0; }}
    .token-head {{ display:flex; align-items:center; justify-content:space-between; gap: 8px; min-width: 0; }}
    .token-link {{ color: var(--ink); text-decoration: none; font-weight: 600; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .token-aux {{ color: var(--teal); text-decoration:none; font-size: 10px; white-space: nowrap; }}
    .token-meta {{ display:flex; gap: 6px; flex-wrap: wrap; }}
    .subline {{ color: var(--muted); font-size: 11px; line-height: 1.5; word-break: break-all; }}
    .metric-stack {{ display:grid; gap: 3px; min-width: 0; }}
    .metric-stack strong {{ color: var(--ink); font: 600 13px/1.22 var(--mono); white-space: nowrap; overflow: visible; text-overflow: clip; word-break: normal; }}
    .metric-stack span {{ color: var(--muted); font-size: 10px; line-height: 1.45; }}
    .metric-stack span.sub-quiet {{ color: #8190a0; }}
    .pill-row {{ display:flex; gap: 6px; flex-wrap: wrap; }}
    .pill {{ padding: 5px 8px; border-radius: 999px; background: rgba(255,255,255,.05); border:1px solid rgba(255,255,255,.08); color: #cbd5df; font-size: 10px; white-space: nowrap; }}
    .empty {{ display:grid; place-items:center; min-height: 360px; color: var(--muted); text-align:center; padding: 24px; border:1px dashed var(--line); border-radius: 22px; }}
    .empty strong {{ display:block; color: var(--ink); font:700 28px/1.05 var(--display); margin-bottom: 12px; }}
    .flash {{ color: var(--muted); font-size: 11px; }}
    @media (max-width: 1460px) {{
      .hero, .layout {{ grid-template-columns: 1fr; }}
      .kpi-grid {{ grid-template-columns: repeat(3, minmax(0,1fr)); }}
      .process-grid {{ grid-template-columns: 1fr; }}
    }}
    @media (max-width: 980px) {{
      .shell {{ padding: 14px; }}
      h1 {{ font-size: 34px; }}
      .tile-metrics, .kpi-grid {{ grid-template-columns: repeat(2, minmax(0,1fr)); }}
    }}
    @media (max-width: 700px) {{
      .tile-metrics, .kpi-grid {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <main class="shell">
    <section class="hero">
      <article class="hero-card">
        <div class="hero-top">
          <div>
            <div class="eyebrow">量化指挥台 · 实时观测</div>
            <h1>ETH 策略总控台</h1>
            <p class="hero-copy">统一比较每条策略的已报警、总金狗、真 ACC、成熟进度、运行健康度和单笔报警战果，直接服务实时判断，不再让版式噪音盖住结果。</p>
          </div>
          <div class="hero-meta">
            <span class="chip"><strong id="generatedAt">--</strong> 刷新</span>
            <span class="chip"><strong id="runningCount">0</strong> 在线策略</span>
            <span class="chip"><strong id="totalStrategies">0</strong> 总策略</span>
          </div>
        </div>
      </article>
    </section>

    <section class="layout">
      <article class="matrix-card">
        <div class="section-head">
          <div>
            <div class="section-pill">策略矩阵</div>
            <h2>策略总览</h2>
            <p>先看每条线的已报警、总金狗和真 ACC，再下钻到单笔报警的真实结果。</p>
          </div>
          <div class="flash" id="matrixFlash">正在启动…</div>
        </div>
        <div id="strategyGrid" class="strategy-grid"></div>
      </article>

      <article class="detail-card">
        <div id="strategyDetail" class="empty">
          <div>
            <strong>选择一条策略</strong>
            <span>左侧点开后查看实时详情、正式报警账本和金狗命中情况。</span>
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
      return new Date(n * 1000).toLocaleString('zh-CN', {{ hour12: false }});
    }}

    function fmtDateParts(ts) {{
      const n = Number(ts || 0);
      if (!n) return ['--', '--'];
      const d = new Date(n * 1000);
      const month = String(d.getMonth() + 1).padStart(2, '0');
      const day = String(d.getDate()).padStart(2, '0');
      const time = d.toLocaleTimeString('zh-CN', {{ hour12: false }});
      return [`${{month}}-${{day}}`, time];
    }}

    function renderTriggerCell(ts, poolAddress) {{
      const [datePart, timePart] = fmtDateParts(ts);
      return `
        <div class="metric-stack">
          <strong>${{timePart}}</strong>
          <span>${{datePart}}</span>
          <span class="sub-quiet">池子 ${{shortHex(poolAddress)}}</span>
        </div>
      `;
    }}

    function fmtDuration(sec) {{
      const n = Number(sec || 0);
      if (!Number.isFinite(n) || n <= 0) return '--';
      const d = Math.floor(n / 86400);
      const h = Math.floor((n % 86400) / 3600);
      const m = Math.floor((n % 3600) / 60);
      const s = Math.floor(n % 60);
      if (d) return `${{d}}天 ${{h}}小时`;
      if (h) return `${{h}}小时 ${{m}}分`;
      if (m) return `${{m}}分 ${{s}}秒`;
      return `${{s}}秒`;
    }}

    function shortHex(value) {{
      const s = String(value || '');
      if (!s) return '--';
      if (s.length <= 14) return s;
      return `${{s.slice(0, 8)}}…${{s.slice(-4)}}`;
    }}

    function totalGold(summary) {{
      return Math.max(Number(summary?.gold_hits || 0), Number(summary?.gold_hits_6h || 0));
    }}

    function statusClass(status) {{
      const s = String(status || '').toLowerCase();
      if (['ok', 'up', 'scanning', 'running'].includes(s)) return 'ok';
      if (s.includes('pending') || s.includes('queue')) return 'warn';
      return s ? 'danger' : 'warn';
    }}

    function runtimeLabel(status) {{
      const s = String(status || '').toLowerCase();
      if (['ok', 'up', 'scanning', 'running'].includes(s)) return '运行中';
      if (s.includes('pending') || s.includes('queue')) return '待处理';
      if (s === 'down') return '离线';
      if (s === 'error') return '异常';
      return status || '未知';
    }}

    function outcomeLabel(status, windowName) {{
      const s = String(status || '');
      if (s === 'hit_100') return '命中';
      if (s === 'miss_100') return '失手';
      if (s.startsWith('pending')) return `待${{windowName}}成熟`;
      return s || '--';
    }}

    function goldLabel(flag) {{
      return Number(flag || 0) === 1 ? '是' : '否';
    }}

    function goldClass(flag, status) {{
      if (Number(flag || 0) === 1) return 'ok';
      return statusClass(status);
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
            <span class="badge ${{statusClass(strategy.runtime?.status)}}">${{runtimeLabel(strategy.runtime?.status)}}</span>
          </div>
          <div class="tile-metrics">
            <div class="mini"><small>真 ACC</small><strong>${{fmtPct(strategy.true_acc_pct)}}</strong><span>6h：${{fmtPct(strategy.true_acc_6h_pct)}}</span></div>
            <div class="mini"><small>总金狗</small><strong>${{fmtNumber(totalGold(strategy))}}</strong><span>1h ${{fmtNumber(strategy.gold_hits)}} · 6h ${{fmtNumber(strategy.gold_hits_6h)}}</span></div>
            <div class="mini"><small>已报警</small><strong>${{fmtNumber(strategy.total_alerts)}}</strong><span>覆盖币 ${{fmtNumber(strategy.distinct_tokens)}}</span></div>
            <div class="mini"><small>已成熟</small><strong>${{fmtNumber(strategy.completed_alerts_6h)}}</strong><span>待成熟 ${{fmtNumber(strategy.pending_alerts_6h)}}</span></div>
            <div class="mini"><small>1h 完结</small><strong>${{fmtNumber(strategy.completed_alerts)}}</strong><span>待 1h ${{fmtNumber(strategy.pending_alerts)}}</span></div>
            <div class="mini"><small>运行时长</small><strong>${{fmtDuration(strategy.runtime?.uptime_sec)}}</strong><span>队列 ${{fmtNumber(strategy.runtime?.queue?.depth)}}</span></div>
            <div class="mini"><small>端口</small><strong>${{strategy.port || '--'}}</strong><span>模式 ${{strategy.adjudicator_mode || '默认'}}</span></div>
            <div class="mini"><small>实时监控币数</small><strong>${{fmtNumber(strategy.live_board_count)}}</strong><span>当前 live board 样本</span></div>
          </div>
        `;
        tile.addEventListener('click', () => selectStrategy(strategy.id));
        strategyGridEl.appendChild(tile);
      }}
    }}

    function renderProcessCards(processes) {{
      const items = (processes || []).map((proc) => `
        <section class="status-card">
          <small>${{proc.name === 'monitor' ? '主监控' : proc.name === 'observer' ? '覆盖观察器' : proc.name === 'audit' ? '审计刷新器' : proc.name}}</small>
          <strong>${{proc.running ? '运行中' : '离线'}}</strong>
          <div class="detail-meta">
            <span class="chip"><strong>${{proc.pid || '--'}}</strong> PID</span>
            <span class="chip"><strong>${{fmtDuration(proc.uptime_sec)}}</strong> 存活</span>
          </div>
        </section>
      `);
      return `<div class="process-grid">${{items.join('')}}</div>`;
    }}

    function renderAlertRows(rows) {{
      const filtered = (rows || []).filter((row) => {{
        if (state.alertFilter === 'gold') return Number(row.gold_dog_success_1h || 0) === 1 || Number(row.gold_dog_success_6h || 0) === 1;
        if (state.alertFilter === 'miss') return String(row.status || '').startsWith('miss');
        if (state.alertFilter === 'pending') return String(row.status || '').startsWith('pending') || String(row.status_6h || '').startsWith('pending');
        return true;
      }});
      if (!filtered.length) {{
        return `<tr><td colspan="9" class="subline">当前筛选条件下没有报警记录。</td></tr>`;
      }}
      return filtered.map((row) => `
        <tr>
          <td>
            <div class="token">
              <div class="token-head">
                <a href="${{row.debot_url || '#'}}" class="token-link" target="_blank" rel="noreferrer">${{row.symbol || '—'}}</a>
                ${{row.debot_url ? `<a href="${{row.debot_url}}" class="token-aux" target="_blank" rel="noreferrer">DeBot</a>` : ''}}
              </div>
              <span class="subline">${{row.token_address || '—'}}</span>
              <div class="pill-row">
                <span class="pill">${{row.candidate_class || '—'}}</span>
                <span class="pill">${{row.kols || 0}} KOL</span>
                <span class="pill">${{row.holder_count || 0}} 持有人</span>
              </div>
            </div>
          </td>
          <td>${{renderTriggerCell(row.trigger_ts, row.pool_address)}}</td>
          <td>
            <div class="metric-stack">
              <strong>${{fmtNumber(row.alert_market_cap_usd)}}</strong>
              <span>报警 MC</span>
            </div>
          </td>
          <td>
            <div class="metric-stack">
              <strong>${{fmtNumber(row.peak_market_cap_usd_1h)}}</strong>
              <span>${{fmtPct(row.gain_pct_1h)}} · 1h 峰值</span>
            </div>
          </td>
          <td>
            <div class="metric-stack">
              <strong>${{fmtNumber(row.peak_market_cap_usd_6h)}}</strong>
              <span>${{fmtPct(row.gain_pct_6h)}} · 6h 峰值</span>
            </div>
          </td>
          <td><span class="badge ${{alertTone(row)}}">${{outcomeLabel(row.status, '1h')}}</span></td>
          <td><span class="badge ${{goldClass(row.gold_dog_success_1h, row.status)}}">${{goldLabel(row.gold_dog_success_1h)}}</span></td>
          <td><span class="badge ${{goldClass(row.gold_dog_success_6h, row.status_6h)}}">${{goldLabel(row.gold_dog_success_6h)}}</span></td>
          <td>
            <div class="metric-stack">
              <strong>${{row.adjudicator_result || '未裁决'}}</strong>
              <span>${{row.decision_path || '--'}}</span>
              <span class="sub-quiet">m5 ${{fmtPct(row.m5_change_pct)}} · 1m ${{fmtPct(row.one_minute_diff_pct)}} · 聪明钱 ${{fmtNumber(row.smart_wallet_count)}}</span>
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
          <div class="section-pill">策略详情</div>
          <div class="section-head" style="margin-bottom:0;">
            <div>
              <h2>${{strategy.label || '未知策略'}}</h2>
              <p>${{strategy.description || ''}}</p>
            </div>
            <span class="badge ${{statusClass(runtime.status)}}">${{runtimeLabel(runtime.status)}}</span>
          </div>
          <div class="detail-meta">
            <span class="chip"><strong>${{strategy.port || '--'}}</strong> 端口</span>
            <span class="chip"><strong>${{fmtDuration(runtime.uptime_sec)}}</strong> 运行时长</span>
            <span class="chip"><strong>${{fmtDate(runtime.last_refresh_at)}}</strong> 最近刷新</span>
            <span class="chip"><strong>${{strategy.adjudicator_mode || '默认'}}</strong> 判定模式</span>
            <span class="chip"><strong>${{fmtNumber(runtime.live_board_count)}}</strong> 实时监控币数</span>
            <span class="chip"><strong>${{fmtNumber(summary.distinct_tokens)}}</strong> 覆盖币数</span>
          </div>
        </section>

        <div class="kpi-grid">
          <section class="kpi"><small>真 ACC</small><strong>${{fmtPct(summary.true_acc_pct)}}</strong><span>1h 真正式报警金狗率</span></section>
          <section class="kpi"><small>6h 真 ACC</small><strong>${{fmtPct(summary.true_acc_6h_pct)}}</strong><span>更接近最终成熟口径</span></section>
          <section class="kpi"><small>已报警</small><strong>${{fmtNumber(summary.total_alerts)}}</strong><span>总正式报警数</span></section>
          <section class="kpi"><small>已成熟</small><strong>${{fmtNumber(summary.completed_alerts_6h)}}</strong><span>待成熟 ${{fmtNumber(summary.pending_alerts_6h)}}</span></section>
          <section class="kpi"><small>1h 金狗</small><strong>${{fmtNumber(summary.gold_hits)}}</strong><span>1h 窗口命中</span></section>
          <section class="kpi"><small>总金狗</small><strong>${{fmtNumber(totalGold(summary))}}</strong><span>1h ${{fmtNumber(summary.gold_hits)}} · 6h ${{fmtNumber(summary.gold_hits_6h)}}</span></section>
        </div>

        ${{renderProcessCards(runtime.processes)}}

        <div class="toolbar">
          <div>
            <div class="section-pill">正式报警账本</div>
            <div class="flash">当前展示最近 ${{detail.alerts?.length || 0}} 条 · 6h 真 ACC ${{fmtPct(summary.true_acc_6h_pct)}}</div>
          </div>
          <div class="filters">
            <button class="filter-btn ${{state.alertFilter === 'all' ? 'active' : ''}}" data-filter="all">全部</button>
            <button class="filter-btn ${{state.alertFilter === 'gold' ? 'active' : ''}}" data-filter="gold">金狗</button>
            <button class="filter-btn ${{state.alertFilter === 'miss' ? 'active' : ''}}" data-filter="miss">失手</button>
            <button class="filter-btn ${{state.alertFilter === 'pending' ? 'active' : ''}}" data-filter="pending">待成熟</button>
          </div>
        </div>

        <div class="table-wrap">
          <table>
            <colgroup>
              <col class="col-token">
              <col class="col-trigger">
              <col class="col-mc">
              <col class="col-peak1">
              <col class="col-peak6">
              <col class="col-status">
              <col class="col-gold">
              <col class="col-gold">
              <col class="col-provenance">
            </colgroup>
            <thead>
              <tr>
                <th>代币</th>
                <th>报警时间</th>
                <th>报警 MC</th>
                <th>1h 峰值 MC</th>
                <th>6h 峰值 MC</th>
                <th>1h 状态</th>
                <th>1h 金狗</th>
                <th>6h 金狗</th>
                <th>证据 / 走势</th>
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
      matrixFlashEl.textContent = `正在载入 ${{id}}…`;
      renderStrategyGrid(state.dashboard?.strategies || []);
      const detail = await fetchJSON(`/api/dashboard/strategy?id=${{encodeURIComponent(id)}}&limit=250`);
      state.selectedDetail = detail;
      renderStrategyDetail(detail);
      matrixFlashEl.textContent = `当前观察：${{detail.strategy?.label || id}}`;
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
        matrixFlashEl.textContent = `看板异常 · ${{error.message}}`;
        strategyDetailEl.innerHTML = `<div class="empty"><div><strong>看板离线</strong><span>${{error.message}}</span></div></div>`;
      }}
    }}

    boot();
    window.setInterval(boot, 30000);
  </script>
</body>
</html>
"""
