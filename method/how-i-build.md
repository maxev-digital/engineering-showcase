# How I build with Claude Code

Agents write most of the code. I own what surrounds it.

1. **Tell the agent what I care about.** Every repo starts with a CLAUDE.md: standards, tenancy rules, traps already found, and deviations accepted in writing.
2. **Grill before building.** A scoping session questions the brief until the unknowns are answered; the answers become acceptance criteria.
3. **Plan in files.** Plans and architecture decisions live in the repo so they survive context resets. Schemas are reviewed before migrations are written.
4. **Build in sessions.** Isolated branch, test-first slices, independent work fanned out to parallel sub-agents, a walk-through in a real browser, then merge.
5. **Independent review, then my hands.** A reviewer agent checks planning, schema, build and pre-deploy and tiers findings BLOCKER / MUST-FIX / DEBT. I then read the diff and fix code by hand. When blocking on everything stalled delivery, I changed the gates to tiers.
6. **Prove it before calling it done.** CI on every push, a pre-push gate on anything that can deploy, and a 9-part production standard (tenant isolation, CI, secrets, AI cost limits, observability, migrations).

Skills improve with use: every correction becomes a permanent rule in the skill or a fix to its script, and each skill defines its own acceptance check.
