# Engineering Showcase — Will Peterson

How I build production software with AI agents, shown through case studies and runnable examples. Product code stays private; walkthroughs of the real repositories are available on request.

## Runnable examples

Both run in CI on every push.

| Example | What it shows |
|---------|---------------|
| [qc-orchestrator](examples/qc-orchestrator/) | A deterministic QC engine with a bounded agentic orchestrator over it: schema-validated model output, scope rules, a golden-case test gate, no-progress and attempt limits. TypeScript strict, fully tested. |
| [rls-tenant-walls](examples/rls-tenant-walls/) | Tenant isolation enforced by Postgres row-level security, proven by 17 checks run as the real app role. |
| [content-pipeline](examples/content-pipeline/) | One brief in, finished videos out: Claude script with rule checks, ElevenLabs narration, Seedream + Kling visuals, FFmpeg assembly per aspect, automated QC that regenerates only the failed scene, and a ledger that never pays twice. Python, strict mypy, runs offline at $0. |

## Case studies

| Track | Start here |
|-------|-----------|
| Agentic / applied AI engineering | [Deterministic engine, agentic orchestrator](case-studies/agentic-qc-orchestrator.md) · [runnable example](examples/qc-orchestrator/) |
| Platform & data engineering | [Tenant walls with Postgres RLS](case-studies/tenant-isolation-rls.md) ([example](examples/rls-tenant-walls/)) · [Multi-tenant SaaS on Azure](case-studies/multi-tenant-saas-azure.md) |
| Generative media / AI content systems | [Content pipeline](examples/content-pipeline/) (brief to QC-gated video, cost-controlled) |
| Product / forward deployed | [Discovery to adoption](case-studies/discovery-to-adoption.md) · [Example charter](method/charter-example.md) |
| How I work with Claude Code | [Method](method/how-i-build.md) |

_Last updated: 2026-12_
