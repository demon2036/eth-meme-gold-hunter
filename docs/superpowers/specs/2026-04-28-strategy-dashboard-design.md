# ETH Strategy Atlas Dashboard Design

## Objective
Create a polished multi-strategy observability dashboard that lets us compare live ETH strategy lines by true formal-alert ACC, runtime health, and per-alert outcomes.

## Chosen Approach
Build a standalone dashboard service instead of modifying every live monitor branch. The service reads each strategy's local live API plus branch-local SQLite output and serves a single same-origin frontend.

## Why
- no cross-branch UI duplication
- no need to patch every experiment branch just to expose detail views
- preserves strategy isolation while giving one operator view
- makes it easy to add new experiment lines later

## Primary Screens
1. Strategy matrix overview
   - status
   - uptime
   - total formal alerts
   - completed alerts
   - 1h gold hits
   - 6h gold hits
   - true ACC
2. Strategy detail drill-down
   - runtime/process cards
   - per-alert ledger
   - alert MC
   - peak 1h / 6h MC
   - 1h / 6h gold status
   - decision path / adjudicator result
   - Debot link

## Data Sources
- each strategy `GET /api/live`
- each strategy branch-local `dexscreen.db`
- pid files for monitor / observer / audit refresher uptime

## Non-Goals
- do not replace existing single-strategy live board
- do not add mock data
- do not combine dashboard work with ACC rules in the same branch
