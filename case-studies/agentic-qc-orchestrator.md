# Deterministic engine, agentic orchestrator: tax-return QC in CCH Axcess

**Track:** agentic / applied AI · **Role:** sole engineer · **Code:** private (built for an employer); described here, not shared

## Problem
Firms moving returns into CCH Axcess need every return checked against its source documents. Done by hand, that is a line-by-line review of every field on every return. Done badly by software, it is worse: a wrong figure on a filed return.

## The split
I divided the system so the model never produces a tax figure.

- **Engine: deterministic code.** It does every read, comparison and write inside CCH: import, calculate, export, compare each field to the source file, write corrections back, recalculate, verify.
- **Orchestrator: agentic.** It runs the engine and watches run telemetry. When a run fails, it traces the error to the engine's code, edits only code (never return data), reships it and reruns until every error is fixed.

The model's job is to repair the pipeline. The numbers come only from code the engine runs.

## Decisions that made it trustworthy
- **Computed fields are never written.** AGI and total tax are compared but never overwritten. The engine fixes inputs and lets CCH compute; overwriting a computed figure would hide the real input error.
- **Re-runs are idempotent.** The first import mode appended a second W-2 on every re-run (three runs gave three W-2s). I switched to replace semantics and proved, live, that repeated imports leave exactly one copy.
- **"Success" is verified, not assumed.** The API can return success while the batch fails later, so every import is followed by a batch-status check.
- **Uncertain fixes stop.** When a correction can't be made safely (for example, two matching grid records), the return ends in a NEEDS_REVIEW state with the reason shown, instead of being marked complete.
- **Rate limits are respected** with spacing between calls and batch sizes the API accepts.

## Result
Reviewers check only the exceptions instead of every field.

## What I'd tell an interviewer
The useful question is never "can the model do it" but "which step can be wrong without anyone noticing." Those steps stay deterministic and verified; the agent works on the code around them.
