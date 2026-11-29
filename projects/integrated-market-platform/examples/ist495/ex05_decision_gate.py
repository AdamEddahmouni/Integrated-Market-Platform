"""Example 5 - structured AI decision validation.

Code: src/market_platform_foundation/intelligence/inference/action_decision.py
      -> build_conditions, parse_proposal, gate_proposal
Shows: (a) the model's answer must match a strict schema and may only cite evidence the server
supplied; free-form amounts or executable instructions are refused. (b) A valid proposal still
passes through the server's gate, which turns a stale quote into REVALIDATION_REQUIRED.
"""
import json

from _common import title

from market_platform_foundation.intelligence.inference.action_decision import (
    build_conditions, gate_proposal, parse_proposal,
)

NOW, QUOTE_UNTIL, CANDIDATE_UNTIL = "2026-10-05T14:00:00Z", "2026-10-05T14:01:00Z", "2026-10-05T15:00:00Z"
LATER = "2026-10-05T14:05:00Z"  # quote has expired, candidate has not


def candidate():
    ev = lambda eid, cap, facts: dict(evidence_id=eid, capability=cap, as_of=NOW, valid_until=QUOTE_UNTIL,
                                      role="CURRENT_MARKET", decision_admissibility="ADMISSIBLE",
                                      weak_reasons=[], facts=facts)
    return dict(instrument=dict(instrument_id="US:NVDA", symbol="NVDA", universe="US_EQUITIES"),
                current_market_evidence=[ev("q", "QUOTE", dict(price=150)), ev("t", "TECHNICALS", dict(change_pct=2))],
                reference_evidence=[], blocked=[], weak=[], missing=[], alignments=[])


def context(now):
    return dict(position=dict(state="FLAT", quantity=0, snapshot_at=now, pending=False),
                candidate_valid_until=CANDIDATE_UNTIL, opportunity=None, authority=True,
                allow_short=False, ai_direct=True)


def proposal(**overrides):
    body = dict(schema_version="action-proposal/1.0.0", proposal_state="ENTER", direction="LONG",
                rationale="Observed positive price change supports this assessment.",
                supporting_refs=["q", "t"], conflicting_refs=[], weak_refs=[], missing_capabilities=[],
                uncertainties=[], entry_conditions=["CURRENT_QUOTE", "DIRECTION_SUPPORTED"],
                hold_conditions=["THESIS_CONTINUES"], exit_conditions=["THESIS_REVERSED", "DECISION_EXPIRED"])
    body.update(overrides)
    return body


title("Example 5 - Action Decision schema and gate")
c = candidate()
conditions = build_conditions(c, context(NOW), NOW)
print("Server-provided condition IDs (the only ones a model may use):")
for cond in conditions:
    print(f"  {cond['condition_id']:<22} status={cond['status']}")

print("\n(a) Parsing model output")
tests = {
    "valid proposal": proposal(),
    "cites evidence the server never sent": proposal(supporting_refs=["q", "made-up"]),
    "puts a dollar amount in the rationale": proposal(rationale="Buy about $15,000 worth now."),
    "invents a state": proposal(proposal_state="BUY_NOW"),
}
for name, body in tests.items():
    value, error = parse_proposal(json.dumps(body), c, conditions)
    print(f"  {name:<40} -> {'ACCEPTED' if value else 'REFUSED ' + error}")

print("\n(b) Gating the valid proposal")
for label, now in (("fresh quote (14:00:00)", NOW), ("stale quote (14:05:00)", LATER)):
    result = gate_proposal(proposal(), c, context(now), now=now)
    print(f"  {label:<24} action_state={result['action_state']:<22} readiness={result['execution_readiness']:<16} "
          f"blockers={result['blocker_codes']}")
