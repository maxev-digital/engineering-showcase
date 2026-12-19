# Deterministic engine, bounded agentic orchestrator

A small, runnable version of the pattern in [the case study](../../case-studies/agentic-qc-orchestrator.md). Synthetic data only.

- **The engine is deterministic.** It compares each return against its source documents, corrects input fields, and never corrects computed fields (AGI, total tax): those go to a person. It reports problems in *itself* (unmapped source lines, values it can't parse, type disagreements) as telemetry.
- **The orchestrator is the agent.** It reads that telemetry, asks a fixer for a change, and reruns until the engine reports no errors.

## The guardrails (each one has a test)

| Guardrail | How it is enforced |
|---|---|
| Edits config, never data | The proposal schema has no operation that can touch a return. Enforced by the type, not by the prompt. |
| Model output is untrusted | Every proposal is validated with Zod before use, even when the model was asked for structured output. |
| Scope | Patches may only target an allow-list of fields, can't change how a computed field is read, and can't remap a mapped line. |
| Test gate | A candidate config must pass every human-confirmed golden case, or it is discarded and the batch goes to a person. |
| No progress, no retry | If a fix doesn't reduce engine errors, the loop stops. |
| Attempt limit | A fixed number of fix attempts, then a person takes over. |
| Never trusts its own output | A type disagreement is reported, not "corrected". The demo caught exactly that bug in this example's first version. |

## Run it

```bash
npm install
npm run check    # strict typecheck + 17 tests
npm run demo     # offline, deterministic fixer
ANTHROPIC_API_KEY=... npm run demo -- --claude   # same loop with Claude as the fixer
```

Demo output (rule-based fixer):

```
attempt 1  config v1  engine errors 3  patches {"op":"setParser","field":"wages","parser":"currency"}, {"op":"mapSourceLine",...}
attempt 2  config v2  engine errors 1  patches {"op":"setParser","field":"interest_income","parser":"currency"}
attempt 3  config v3  engine errors 0  patches -

orchestrator: CLEAN

DEMO-0001  CORRECTED
  correct wages: 89000 -> 98000
DEMO-0002  NEEDS_REVIEW
  review: agi is computed by the tax system: expected 55430, found 55130
DEMO-0003  CLEAN
```

## Layout

```
src/engine/         types, parsers, the engine (pure functions)
src/orchestrator/   proposal schema, scope rules, test gate, the loop
src/fixers/         rule-based stand-in, Claude (structured output)
src/fixtures.ts     synthetic batch, initial config with two defects, golden cases
test/               engine and orchestrator suites
```
