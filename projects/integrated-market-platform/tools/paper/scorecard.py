"""Daily Paper scorecard for the active experiment, from read-only GET endpoints only (no POST, no state).

Reads /paper/trades, /paper/fills, /paper/journal, /paper/equity-history, /paper/automation/status and
/paper/automation/history, plus the paper-performance runs list for a SPY benchmark when one is enrolled.
/paper/automation/report is deliberately not used: it timed out or returned nothing on 2026-11-18 (the N+1 behind
that is fixed in the same batch, but this tool must also work against builds that still have it).

    python tools/paper/scorecard.py --date 2026-11-18 --out-md report.md --out-json report.json
    python tools/paper/scorecard.py --raw raw.json            # offline, from a saved collection

Simulated fills only: nothing here is market truth or a performance claim.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
NS = 1_000_000_000
SCHEMA = "paper-scorecard/1.0.0"
DEFAULT_API = "http://127.0.0.1:8766"
MAX_PAGES = 50
AI_PREFIX = "AI_REJECTED:"

Fetch = Callable[[str, dict], Any]


def http_fetcher(base: str, *, timeout: float = 30.0) -> Fetch:
    """A GET-only fetcher. There is no other method on purpose."""

    def fetch(path: str, params: dict) -> Any:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        request = urllib.request.Request(base.rstrip("/") + path + ("?" + query if query else ""), method="GET")
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - local operator API
            return json.loads(response.read().decode("utf-8"))

    return fetch


def _try(errors: dict, name: str, call: Callable[[], Any]) -> Any:
    try:
        return call()
    except Exception as exc:  # noqa: BLE001 - an unreachable source is reported, never fatal
        errors[name] = f"{type(exc).__name__}: {str(exc)[:200]}"
        return None


def day_bounds_ns(day: date) -> tuple[int, int]:
    start = datetime.combine(day, time(0, 0), ET)
    return int(start.timestamp()) * NS, int((start + timedelta(days=1)).timestamp()) * NS


def collect(fetch: Fetch, *, day: date) -> dict:
    """Every page the report needs, from GETs only. Failures are recorded per source."""
    start_ns, _ = day_bounds_ns(day)
    errors: dict[str, str] = {}
    raw: dict[str, Any] = dict(schema_version=SCHEMA, day=day.isoformat(), errors=errors)
    raw["status"] = _try(errors, "automation_status", lambda: fetch("/paper/automation/status", {}))
    experiment_id = (raw["status"] or {}).get("experiment_id")

    def trades():
        rows, cursor = [], None
        for _ in range(MAX_PAGES):
            page = fetch("/paper/trades", dict(experiment_id=experiment_id, cursor=cursor, limit=100))
            rows.extend(page.get("trades") or [])
            cursor = page.get("next_cursor")
            if not cursor:
                return dict(experiment_id=page.get("experiment_id"), total_count=page.get("total_count"), trades=rows)
        raise RuntimeError("TRADES_PAGE_LIMIT")

    def equity():
        rows, before = [], None
        for _ in range(MAX_PAGES):
            page = fetch("/paper/equity-history", dict(experiment_id=experiment_id, before=before, limit=100))
            snapshots = page.get("snapshots") or []
            rows.extend(snapshots)
            before = page.get("next_before")
            # Newest first: one snapshot older than the day is the opening baseline.
            if not before or not snapshots or min(s["captured_at_ns"] for s in snapshots) < start_ns:
                return dict(initial_capital_minor=page.get("initial_capital_minor"), snapshots=rows)
        raise RuntimeError("EQUITY_PAGE_LIMIT")

    def history():
        rows, before = [], None
        for _ in range(MAX_PAGES):
            page = fetch("/paper/automation/history", dict(kind="UNIVERSE_RUN_FINISHED", before=before, limit=200))
            events = page.get("events") or []
            rows.extend(events)
            before = page.get("next_before")
            if not before or not events or min(e.get("at", 0) for e in events) * NS < start_ns:
                return rows
        raise RuntimeError("HISTORY_PAGE_LIMIT")

    def journal():
        page = fetch("/paper/journal", dict(experiment_id=experiment_id, limit=1))
        return {k: page.get(k) for k in ("experiment_id", "total_count", "borrow_total_minor", "projected_total_borrow_fees_minor")}

    def fills():
        return dict(count=len(fetch("/paper/fills", {}).get("fills") or []))

    def benchmark():
        runs = fetch("/evaluation/paper-performance/runs", {}).get("runs") or []
        run = next((r for r in runs if r.get("experiment_id") == experiment_id), None)
        if run is None:
            return dict(state="UNAVAILABLE", reason="NO_PAPER_PERFORMANCE_RUN_FOR_EXPERIMENT")
        report = fetch(f"/evaluation/paper-performance/runs/{urllib.parse.quote(str(run['run_id']))}", {})
        return dict(state="AVAILABLE", run_id=run["run_id"], sessions=(report.get("report") or report).get("sessions") or [])

    raw["trades"] = _try(errors, "trades", trades)
    raw["equity"] = _try(errors, "equity_history", equity)
    raw["history"] = _try(errors, "automation_history", history)
    raw["journal"] = _try(errors, "journal", journal)
    raw["fills"] = _try(errors, "fills", fills)
    raw["benchmark"] = _try(errors, "spy_benchmark", benchmark)
    return raw


def _qty(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def round_trips(trades: list[dict]) -> list[dict]:
    """Flat-to-flat episodes per instrument from the ledger's own fills; a sign flip closes one and opens the next."""
    open_: dict[str, dict] = {}
    done = []
    for t in sorted(trades, key=lambda t: (int(t.get("sequence") or 0), int(t.get("fill_time_ns") or 0))):
        iid = str(t["instrument_id"])
        before, after = _qty(t.get("position_before")), _qty(t.get("position_after"))
        at = int(t.get("fill_time_ns") or 0)
        costs = int(t.get("costs_minor") or 0) or int(t.get("commission_minor") or 0) + int(t.get("fees_minor") or 0)
        episode = open_.get(iid)
        if episode is None and before != 0:
            # Opened before the first fill this report can see: holding time is unknown.
            episode = open_[iid] = dict(instrument_id=iid, symbol=t.get("symbol") or iid, side="LONG" if before > 0 else "SHORT",
                                        opened_ns=None, pnl_minor=0, costs_minor=0, fills=0)
        if episode is not None:
            episode["pnl_minor"] += int(t.get("realized_pnl_delta_minor") or 0)
            episode["costs_minor"] += costs
            episode["fills"] += 1
            if after == 0 or after * before < 0:
                episode.update(closed_ns=at, holding_seconds=(at - episode["opened_ns"]) / NS if episode["opened_ns"] else None)
                done.append(open_.pop(iid))
                costs = 0
        if after != 0 and iid not in open_ and (before == 0 or after * before < 0):
            open_[iid] = dict(instrument_id=iid, symbol=t.get("symbol") or iid, side="LONG" if after > 0 else "SHORT",
                              opened_ns=at, pnl_minor=0, costs_minor=costs, fills=0 if before else 1)
    return done


def trade_stats(trips: list[dict]) -> dict:
    pnl = [t["pnl_minor"] for t in trips]
    wins, losses = [p for p in pnl if p > 0], [p for p in pnl if p < 0]
    holds = sorted(t["holding_seconds"] for t in trips if t.get("holding_seconds") is not None)
    return dict(
        closed_trades=len(trips), wins=len(wins), losses=len(losses), flat=len(pnl) - len(wins) - len(losses),
        hit_rate=round(len(wins) / len(pnl), 4) if pnl else None,
        realized_pnl_minor=sum(pnl), costs_minor=sum(t["costs_minor"] for t in trips),
        average_win_minor=round(sum(wins) / len(wins)) if wins else None,
        average_loss_minor=round(sum(losses) / len(losses)) if losses else None,
        profit_factor=round(sum(wins) / -sum(losses), 3) if losses else None,
        holding_minutes=dict(count=len(holds), median=round(holds[len(holds) // 2] / 60, 1) if holds else None,
                             mean=round(sum(holds) / len(holds) / 60, 1) if holds else None,
                             min=round(holds[0] / 60, 1) if holds else None, max=round(holds[-1] / 60, 1) if holds else None))


def _group(trips: list[dict], key: str) -> dict:
    groups: dict[str, list] = {}
    for t in trips:
        groups.setdefault(str(t[key]), []).append(t)
    return {name: dict(closed_trades=len(rows), wins=sum(r["pnl_minor"] > 0 for r in rows), realized_pnl_minor=sum(r["pnl_minor"] for r in rows))
            for name, rows in sorted(groups.items(), key=lambda kv: sum(r["pnl_minor"] for r in kv[1]))}


def equity_window(equity: dict | None, *, start_ns: int, end_ns: int) -> dict:
    snapshots = sorted((equity or {}).get("snapshots") or [], key=lambda s: s["captured_at_ns"])
    before = [s for s in snapshots if s["captured_at_ns"] < start_ns]
    inside = [s for s in snapshots if start_ns <= s["captured_at_ns"] < end_ns]
    if not inside:
        return dict(state="NO_SNAPSHOTS_IN_WINDOW")
    first = before[-1] if before else inside[0]
    last = inside[-1]
    open_, close = first["equity_minor"], last["equity_minor"]
    return dict(state="AVAILABLE", basis="PREVIOUS_SNAPSHOT" if before else "FIRST_SNAPSHOT_IN_WINDOW",
                start_equity_minor=open_, end_equity_minor=close, change_minor=close - open_,
                return_bps=round((close - open_) * 10000 / open_, 1) if open_ else None,
                snapshots=len(inside), end_quality=last.get("quality"))


def spy_window(benchmark: dict | None, day: date) -> dict:
    if not benchmark:
        return dict(state="UNAVAILABLE", reason="BENCHMARK_SOURCE_UNREACHABLE")
    if benchmark.get("state") != "AVAILABLE":
        return dict(state="UNAVAILABLE", reason=benchmark.get("reason"))
    sessions = sorted((s for s in benchmark.get("sessions") or [] if s.get("spy_return")), key=lambda s: s["session_date"])

    def ratio(s):
        value = s["spy_return"]
        return Decimal(int(value[0])) / Decimal(int(value[1])) if isinstance(value, list) else Decimal(str(value))

    today = next((s for s in sessions if s["session_date"] == day.isoformat()), None)
    if today is None:
        return dict(state="UNAVAILABLE", reason="NO_SPY_SESSION_FOR_DATE", run_id=benchmark.get("run_id"))
    prior = [s for s in sessions if s["session_date"] < day.isoformat()]
    base = ratio(prior[-1]) if prior else Decimal(0)
    return dict(state="AVAILABLE", run_id=benchmark.get("run_id"),
                return_bps=round(float(((1 + ratio(today)) / (1 + base) - 1) * 10000), 1),
                cumulative_return_bps=round(float(ratio(today) * 10000), 1))


def ai_rejections(history: list[dict] | None, *, start_ns: int, end_ns: int) -> dict:
    runs = []
    for e in history or []:
        if e.get("kind") != "UNIVERSE_RUN_FINISHED" or not start_ns <= float(e.get("at") or 0) * NS < end_ns:
            continue
        counts = ((e.get("stock_liquidity") or {}).get("reason_counts")) or {}
        runs.append(dict(at=e.get("at_iso"), run_id=e.get("run_id"), ai_evaluated=e.get("ai_evaluated_count"),
                         ai_rejected=e.get("ai_rejected_count"),
                         reasons={k[len(AI_PREFIX):]: v for k, v in sorted(counts.items()) if k.startswith(AI_PREFIX)}))
    totals: dict[str, int] = {}
    for run in runs:
        for reason, count in run["reasons"].items():
            totals[reason] = totals.get(reason, 0) + int(count)
    runs.sort(key=lambda r: r["at"] or "")
    return dict(runs=len(runs), totals=dict(sorted(totals.items(), key=lambda kv: -kv[1])),
                evaluated=sum(int(r["ai_evaluated"] or 0) for r in runs), rejected=sum(int(r["ai_rejected"] or 0) for r in runs),
                per_run=runs,
                note="Each run's own end-of-run reason_counts, summed over runs; a row carried between runs can repeat.")


def build_scorecard(raw: dict, *, generated_at: str | None = None) -> dict:
    day = date.fromisoformat(raw["day"])
    start_ns, end_ns = day_bounds_ns(day)
    status = raw.get("status") or {}
    trips = round_trips((raw.get("trades") or {}).get("trades") or [])
    today = [t for t in trips if start_ns <= t["closed_ns"] < end_ns]
    risk = (status.get("last_cycle") or {}).get("risk") or {}
    return dict(
        schema_version=SCHEMA, day=day.isoformat(), timezone="America/New_York",
        generated_at=generated_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        experiment_id=status.get("experiment_id") or (raw.get("trades") or {}).get("experiment_id"),
        policy_id=(status.get("policy") or {}).get("policy_id"), armed=status.get("armed"), status=status.get("status"),
        model_id=(status.get("engine") or {}).get("model_id"),
        day_stats=trade_stats(today), experiment_stats=trade_stats(trips),
        per_symbol=_group(today, "symbol"), per_side=_group(today, "side"),
        experiment_per_side=_group(trips, "side"),
        closed_today=[dict(symbol=t["symbol"], side=t["side"], pnl_minor=t["pnl_minor"],
                           holding_minutes=round(t["holding_seconds"] / 60, 1) if t.get("holding_seconds") is not None else None,
                           closed_at=datetime.fromtimestamp(t["closed_ns"] / NS, ET).strftime("%H:%M ET")) for t in today],
        open_positions=[dict(instrument_id=p.get("instrument_id"), side=p.get("side"), quantity=p.get("quantity"), mark_minor=p.get("mark_minor"))
                        for p in status.get("positions") or []],
        equity=equity_window(raw.get("equity"), start_ns=start_ns, end_ns=end_ns), spy=spy_window(raw.get("benchmark"), day),
        account=dict(equity_minor=risk.get("equity_minor"), realized_pnl_minor=risk.get("realized_pnl_minor"),
                     unrealized_pnl_minor=risk.get("unrealized_pnl_minor"), exposure_minor=risk.get("exposure_minor"),
                     borrow_total_minor=(raw.get("journal") or {}).get("borrow_total_minor")),
        ai_rejections=ai_rejections(raw.get("history"), start_ns=start_ns, end_ns=end_ns),
        cross_checks=dict(trade_rows=len((raw.get("trades") or {}).get("trades") or []), trades_total_count=(raw.get("trades") or {}).get("total_count"),
                          fills=(raw.get("fills") or {}).get("count")),
        sources_unavailable=dict(raw.get("errors") or {}),
        not_used={"/paper/automation/report": "timed out or returned nothing on 2026-11-18; the scorecard does not depend on it"},
        boundary="INTERNAL_PAPER_SIMULATION_ONLY: simulated fills, not market truth, not a performance claim")


def _usd(minor: Any) -> str:
    if minor is None:
        return "n/a"
    return ("-" if minor < 0 else "") + f"${abs(minor) / 100:,.2f}"


def _pct(value: Any) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def render_markdown(card: dict) -> str:
    d, x = card["day_stats"], card["experiment_stats"]
    lines = [f"# Paper scorecard {card['day']} (ET)", "",
             f"Experiment `{card['experiment_id']}`, policy `{card['policy_id']}`, armed {card['armed']}, status {card['status']}, model `{card['model_id']}`.",
             f"Generated {card['generated_at']}. {card['boundary']}.", "",
             "## Closed trades", "", "| | Day | Experiment to date |", "|---|---|---|"]
    for label, key, fmt in (("Closed trades", "closed_trades", str), ("Wins / losses / flat", None, None), ("Hit rate", "hit_rate", _pct),
                            ("Realized P&L", "realized_pnl_minor", _usd), ("Average win", "average_win_minor", _usd),
                            ("Average loss", "average_loss_minor", _usd), ("Profit factor", "profit_factor", lambda v: "n/a" if v is None else f"{v:.2f}"),
                            ("Costs", "costs_minor", _usd)):
        if key is None:
            lines.append(f"| {label} | {d['wins']} / {d['losses']} / {d['flat']} | {x['wins']} / {x['losses']} / {x['flat']} |")
        else:
            lines.append(f"| {label} | {fmt(d[key])} | {fmt(x[key])} |")
    for label, stats in (("Day", d), ("Experiment", x)):
        h = stats["holding_minutes"]
        lines.append(f"\nHolding time ({label}, minutes, {h['count']} known): median {h['median']}, mean {h['mean']}, min {h['min']}, max {h['max']}.")
    lines += ["", "## P&L per symbol (day)", "", "| Symbol | Trades | Wins | Realized |", "|---|---|---|---|"]
    lines += [f"| {k} | {v['closed_trades']} | {v['wins']} | {_usd(v['realized_pnl_minor'])} |" for k, v in card["per_symbol"].items()] or ["| none | | | |"]
    lines += ["", "## P&L per side", "", "| Side | Day trades | Day realized | Experiment trades | Experiment realized |", "|---|---|---|---|---|"]
    for side in ("LONG", "SHORT"):
        a, b = card["per_side"].get(side, {}), card["experiment_per_side"].get(side, {})
        lines.append(f"| {side} | {a.get('closed_trades', 0)} | {_usd(a.get('realized_pnl_minor', 0))} | {b.get('closed_trades', 0)} | {_usd(b.get('realized_pnl_minor', 0))} |")
    if card["closed_today"]:
        lines += ["", "| Closed today | Side | P&L | Held (min) | Closed |", "|---|---|---|---|---|"]
        lines += [f"| {t['symbol']} | {t['side']} | {_usd(t['pnl_minor'])} | {t['holding_minutes']} | {t['closed_at']} |" for t in card["closed_today"]]
    e, s = card["equity"], card["spy"]
    lines += ["", "## Equity vs SPY", ""]
    if e["state"] == "AVAILABLE":
        lines.append(f"Equity {_usd(e['start_equity_minor'])} to {_usd(e['end_equity_minor'])} ({_usd(e['change_minor'])}, {e['return_bps']} bps; "
                     f"baseline {e['basis']}, {e['snapshots']} snapshots, end quality {e['end_quality']}).")
    else:
        lines.append(f"Equity: {e['state']}.")
    lines.append(f"SPY: {s['return_bps']} bps over the session." if s["state"] == "AVAILABLE" else f"SPY: unavailable ({s.get('reason')}).")
    a = card["account"]
    lines.append(f"\nAccount now: equity {_usd(a['equity_minor'])}, realized {_usd(a['realized_pnl_minor'])}, unrealized {_usd(a['unrealized_pnl_minor'])}, "
                 f"exposure {_usd(a['exposure_minor'])}, borrow fees {_usd(a['borrow_total_minor'])}.")
    lines += ["", "## Open positions", ""]
    lines += [f"- {p['instrument_id']} {p['side']} {p['quantity']} (mark {_usd(p['mark_minor'])})" for p in card["open_positions"]] or ["- none"]
    r = card["ai_rejections"]
    lines += ["", "## AI rejection reasons", "", f"{r['runs']} finished universe runs; AI evaluated {r['evaluated']}, rejected {r['rejected']}. {r['note']}", "",
              "| Reason | Count |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in r["totals"].items()] or ["| none | 0 |"]
    c = card["cross_checks"]
    lines += ["", "## Sources", "", f"Trade rows read {c['trade_rows']} of {c['trades_total_count']}; /paper/fills rows {c['fills']}."]
    lines += [f"- Unavailable: {k}: {v}" for k, v in card["sources_unavailable"].items()]
    lines += [f"- Not used: {k}: {v}" for k, v in card["not_used"].items()]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default=DEFAULT_API, help=f"Operator API base (default {DEFAULT_API}); GET only")
    parser.add_argument("--date", help="Session date in ET, YYYY-MM-DD (default: today in ET)")
    parser.add_argument("--raw", type=Path, help="Build from a saved collection instead of the API")
    parser.add_argument("--save-raw", type=Path, help="Also write the raw GET collection here")
    parser.add_argument("--out-md", type=Path)
    parser.add_argument("--out-json", type=Path)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)
    if args.raw:
        raw = json.loads(args.raw.read_text(encoding="utf-8"))
    else:
        day = date.fromisoformat(args.date) if args.date else datetime.now(ET).date()
        raw = collect(http_fetcher(args.api, timeout=args.timeout), day=day)
    if args.save_raw:
        args.save_raw.write_text(json.dumps(raw, indent=1, sort_keys=True), encoding="utf-8")
    card = build_scorecard(raw)
    markdown = render_markdown(card)
    if args.out_json:
        args.out_json.write_text(json.dumps(card, indent=1, sort_keys=True), encoding="utf-8")
    if args.out_md:
        args.out_md.write_text(markdown, encoding="utf-8")
    if not args.out_md and not args.out_json:
        sys.stdout.write(markdown)
    return 1 if raw.get("errors", {}).get("automation_status") else 0


if __name__ == "__main__":
    raise SystemExit(main())
