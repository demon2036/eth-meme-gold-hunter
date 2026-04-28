from dexscreen.live_frontend import render_live_index


def test_report_viewer_is_fullscreen_modal_and_board_is_compact() -> None:
    html = render_live_index(api_port=18081)

    assert 'id="candidateGrid" class="grid"' in html
    assert 'id="reportModal" class="report-modal is-hidden" role="dialog" aria-modal="true"' in html
    assert 'id="reportModalBackdrop"' in html
    assert 'id="toggleReportModalButton"' in html
    assert 'id="closeReportModalButton"' in html
    assert "function openReportModal()" in html
    assert "function closeReportModal()" in html
    assert "function toggleReportModal()" in html
    assert "Report Drawer" not in html
    assert "report-drawer" not in html
    assert "drawer-open" not in html
    assert "Debot KOL" in html
    assert "captured" in html
    assert "font: 13px/1.45 var(--display)" in html
    assert "viewReport(rows[0].token_address" not in html


def test_live_frontend_includes_alert_outcome_copy() -> None:
    html = render_live_index(api_port=18081)

    assert "1h outcome" in html
    assert "6h outcome" in html
    assert "Alert MC" in html
    assert "Peak 1h MC" in html
    assert "Peak 6h MC" in html
    assert "coverage watch" in html
    assert "forward_audit_action" in html
    assert "id=\"outcomeHitRateChip\"" in html
    assert "id=\"outcomeCompletedChip\"" in html
    assert "id=\"outcomeHitsChip\"" in html
    assert "Outcome Bench" in html
    assert "id=\"outcomeDetectorStats\"" in html
    assert "id=\"outcomeOneMinuteStats\"" in html
    assert "id=\"outcomeM5Stats\"" in html
    assert "id=\"outcomeKolStats\"" in html
    assert "Suggested Floors" in html
    assert "id=\"outcomeSuggestionStats\"" in html
    assert "function renderOutcomeBench(outcomes, backtests={})" in html


def test_live_frontend_includes_precision_backtest_bench() -> None:
    html = render_live_index(api_port=18081)

    assert "Precision Ignition" in html
    assert 'id="outcomeIgnitionComparisonStats"' in html
    assert "function fmtIgnitionComparison(comparison, profile)" in html
    assert "dex_ignition_precision" in html
    assert "dex_ignition_precision_capture" in html
    assert "candidate cut" in html
    assert "capture rail" in html
    assert "combined precision+capture" in html
    assert "runtime success coverage" in html
    assert "uncovered shadow candidate" in html
    assert "runtime_uncovered_shadow_candidates_top[0]" in html
    assert "recent20 shadow hit" in html
    assert "runtime capture gate" in html
    assert "runtime gate" in html
    assert "recommended_precision_profile" in html
    assert "aggressive preview" in html
    assert "precision_profile_sweep_top" in html
    assert "momentum overlay" in html
    assert "recommended_precision_momentum_overlay" in html
    assert "ENTER_100 promotion" in html
    assert "enter_100_promotion" in html
    assert "runtime expansion" in html
    assert "runtime expansion shadow" in html
    assert "precision_runtime_expansion_top[0]" in html
    assert "recommended_precision_runtime_expansion" in html
    assert "recent20 +hits" in html
    assert "runtime next step preview" in html
    assert "recommended_precision_runtime_next_step" in html
    assert "next step preview" in html
    assert "recommended_precision_next_step" in html
