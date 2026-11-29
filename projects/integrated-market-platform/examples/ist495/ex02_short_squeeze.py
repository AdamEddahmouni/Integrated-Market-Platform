"""Example 2 - short-squeeze classification.

Code: src/market_platform_foundation/short_intelligence/squeeze_state.py -> evaluate_snapshot
Shows: the same rule cascade the Screener uses, on four hand-made snapshots. The model returns a
lifecycle state plus the rules that passed or failed. It never returns a probability or score.
"""
from _common import title

from market_platform_foundation.short_intelligence.squeeze_state import SqueezeInputs, evaluate_snapshot

title("Example 2 - short-squeeze snapshot classifier")
cases = {
    "Ordinary large cap": SqueezeInputs(short_float_pct=3, short_ratio_days=1, float_shares=9e8,
                                        change_pct=0.4, rel_volume=0.9),
    "Crowded short, quiet tape": SqueezeInputs(short_float_pct=28, short_ratio_days=3.1, change_pct=1, rel_volume=2),
    "Crowded short + price/volume ignition": SqueezeInputs(short_float_pct=30, short_ratio_days=3,
                                                           change_pct=14, rel_volume=6),
    "Only one field known": SqueezeInputs(short_float_pct=80),
}
for name, inputs in cases.items():
    result = evaluate_snapshot(inputs).to_dict()
    print(f"\n{name}")
    print(f"  state      : {result['state']}   (probability={result['probability']}, score={result['score']})")
    print(f"  trigger    : {result['trigger']}")
    passed = [r["rule_id"] for r in result["rules"] if r["outcome"] == "PASS"]
    print(f"  rules PASS : {passed or '-'}")
    print(f"  supporting : {[e['code'] for e in result['supporting']] or '-'}")
    print(f"  against    : {[e['code'] for e in result['contradicting']] or '-'}")
    if result["missing"]:
        print(f"  missing    : {result['missing']}")
