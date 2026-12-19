# Example charter (synthetic feature)

**Feature:** flag bank-statement transactions that need an accountant's review before month-end close.

**Problem:** staff scan every transaction by eye; most need no action. Misses are costly, false alarms are cheap.

**Users:** staff accountant (works the list), reviewing manager (signs off).

**Human / AI / hybrid**
| Step | Owner | Why |
|------|-------|-----|
| Import statement, match to ledger | Code | Deterministic; must be exact |
| Classify unmatched lines | AI, with reason shown | Fuzzy; a wrong guess is caught at review |
| Decide the adjustment | Person | Judgment; changes the books |

**Acceptance criteria**
- Every unmatched line appears on the list with a reason; no line is silently dropped.
- The model never writes to the ledger.
- On a labelled test month, recall of lines needing review is at least 95%; precision is reported, not gated.
- Each AI call is logged with cost and latency; monthly cost stays under the set budget.

**Out of scope:** auto-posting adjustments; multi-currency.

**Done when:** the criteria pass on two real (anonymised) months and the reviewing manager signs off.
