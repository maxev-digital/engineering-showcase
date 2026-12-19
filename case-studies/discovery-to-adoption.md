# From the operator's workflow to an adopted feature

**Track:** product / forward deployed

## Where the habit comes from
Before software I ran a four-division construction and home-services company to seven-figure revenue, on systems I designed for estimating, scheduling, crew dispatch, contracts and billing. I learned to map where time and margin leak before buying or building anything.

## How I run a feature today
1. **Discovery with the people doing the work.** As a forward deployed engineer I sit with firm staff, map each step of a workflow, and label it human, AI or hybrid. A step stays human or deterministic when a silent error would be expensive.
2. **A charter, not a long spec.** A scoping session questions the idea until the unknowns are answered. The output is a one-page charter with acceptance criteria (see `../method/charter-example.md`): a PRD engineering can build from and a definition of done anyone can check.
3. **Thin slices, walked like a user.** Each slice is built, reviewed by an independent agent and by me, and walked in a real browser before it merges.
4. **Measure adoption and cost.** Every AI call is logged with cost and latency against a budget; usage and misses feed the next slice.
5. **Field findings go back to the roadmap** as written requirements, not hallway comments.

## Example
Tax-return QC (see `agentic-qc-orchestrator.md`): discovery showed reviewers didn't distrust software, they distrusted software that might overwrite a computed figure. That single finding set the design rule (computed fields are never written) and made the tool adoptable.
