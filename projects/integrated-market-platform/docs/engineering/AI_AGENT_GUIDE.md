# AI Agent Guide

**Status:** Workflow guide for Cursor/Composer sessions.

## First reads (new session)

2. [AGENT_OPERATING_SYSTEM.md](AGENT_OPERATING_SYSTEM.md)
3. [DEVELOPER_OPERATING_SYSTEM.md](DEVELOPER_OPERATING_SYSTEM.md)
4. [MODE_AUTHORITY.md](../architecture/MODE_AUTHORITY.md) if touching Paper/Live

## Establish baseline

```powershell
python tools/imp.py env
python tools/imp.py test affected
```

Inspect relevant code before editing — search for existing patterns.

## Inspect before creating

- Mode pages: find existing `Mode*Route` / `Demo|Paper|Live*Page`
- APIs: `ui/src/api/`, `ui_api/`, `manifests/ui1/schemas/`
- Paper: `paper/`, `paper-workspace/`, `paperOrderDraft.ts`
- Query keys: `hooks.ts` `queryKeys`

## Never assume completion reports are current

Verify repository state. Completion records are historical snapshots.

## Never invent APIs or data

Read schemas. No fabricated market prices or authority.

## Never weaken tests to pass

Fix root cause. Add regression test for bugs.

## Safe autonomous changes

- Clear bugs with tests
- Docs aligned to actual code
- Consistency fixes following existing patterns
- Low-risk refactors with test coverage

## Requires explicit user/product direction

- Live production execution authority
- Destructive migrations
- Security model changes
- New external providers
- Trading semantics changes
- Removing safety gates

## Documentation

Substantive work → update the authoritative architecture doc. A limit that is not already in a spec, ADR, or operations page goes to [Preserved constraints](../../../../docs/history/PRESERVED-CONSTRAINTS.md).

## Validation reporting

Report exact commands and results — never claim tests you did not run.

## Large tasks

1. Audit relevant docs and code
2. Use the cheapest relevant validation-pyramid stage
3. Implement in coherent increments
4. Run changed validation before closure and full validation once at closure
5. Update authoritative docs (not only completion record)
6. Update the authoritative doc for that increment

## Avoid duplicate architecture

Link to [ARCHITECTURE.md](../architecture/ARCHITECTURE.md) and handbooks — do not create parallel spec files.

## Model selection

Start on Composer. Escalate only per
[AGENT_OPERATING_SYSTEM.md](AGENT_OPERATING_SYSTEM.md) and
[AI_MODEL_STRATEGY.md](AI_MODEL_STRATEGY.md). Never Fast variants.

## Handoff

Long sessions: skill `imp-handoff` and
[templates/AGENT_HANDOFF.md](templates/AGENT_HANDOFF.md)
