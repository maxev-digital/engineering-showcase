# Multi-tenant SaaS for commercial real estate, CI/CD to Azure

**Track:** full stack & platform · **Client:** a Dallas commercial real estate brokerage · **Code:** private

## Problem
Brokers ran deals across spreadsheets, email and listing sites. The brokerage needed one system for deals, documents and outreach, with each brokerage's data isolated and auditable.

## Build
- **Stack:** Node.js 20, TypeScript (strict), Express, Prisma, PostgreSQL + pgvector; React 19, Vite, TanStack Query; Claude for document extraction.
- **Tenancy:** a brokerage key on every model, enforced in auth middleware, with every database call going through repositories (no ORM calls in controllers or services).
- **Auth:** 15-minute JWTs, 7-day refresh tokens in httpOnly cookies, role-based access on every route.
- **Validation:** a Zod schema on every route before a controller runs; all routes versioned under `/api/v1/`.
- **Delivery:** GitHub Actions runs CI on every push and deploys to Azure (App Service, PostgreSQL Flexible Server, Key Vault).

## Numbers
190 commits, 24 test files, two workflows (CI and Azure deploy), strict TypeScript across six projects.

## What I learned
Write the standards down before the first line of code (file-size limits, repository pattern, no magic strings) and have a reviewer agent enforce them at every phase. Agents follow written rules far better than implied ones.
