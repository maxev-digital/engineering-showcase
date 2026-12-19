# Tenant walls in the database: Postgres row-level security, proven in CI

**Track:** platform & data · **Product:** multi-tenant core + CRM for accounting and advisory firms (pre-production) · **Code:** private

## Problem
Firm data must never cross between firms, and "every query remembers the WHERE clause" is not a control. A single missed filter in a new endpoint leaks a client list.

## Design
- **Isolation lives in Postgres, not the app.** 18 tables have row-level security enabled *and forced* (so even the table owner is subject to it); 13 carry a `tenant_isolation` policy keyed on `current_setting('app.tenant_id')`.
- **Context is transaction-local.** Each request runs inside a transaction that sets `app.tenant_id` / `app.user_id` with `set_config(..., true)`. Never a session-level `SET`, so a pooled connection can't carry one firm's context into the next request.
- **App roles can't bypass it.** Every application role is `NOBYPASSRLS`; migrations run as a separate owner role.
- **Separate roles per service** (core API, auth, CRM, outbox relay, event reader), each granted only what it needs.

## Proof, on every CI run
The CI script runs prisma validation, typecheck, lint, the test suites, then a **firm-wall check**: it builds a throwaway database from every migration in order, seeds two firms, and runs each check with `SET ROLE` as the real app roles. Exit 0 only if firm A can see none of firm B's rows. The database is dropped afterward.

Migrations are also replayed into a scratch database and diffed against production before any migration is marked applied, so drift is caught instead of resolved on trust.

## Numbers
107 commits, 42 test files, strict TypeScript, CI on every push.

## What I learned
Test the wall as the role that will actually hit it. A test that connects as a superuser passes every time, because superusers bypass RLS.
