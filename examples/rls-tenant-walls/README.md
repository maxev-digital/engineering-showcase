# Tenant walls with Postgres row-level security

A runnable version of [the case study](../../case-studies/tenant-isolation-rls.md). The application sets the tenant for each request; the database enforces it on every query, so a forgotten `WHERE tenant_id = ...` can't leak another firm's rows.

What this does **not** stop: code that can run arbitrary SQL as the app role (for example through SQL injection) can call `set_config` itself and switch tenants. The hardening step is to set the tenant through a `SECURITY DEFINER` function that verifies a signed session claim, and revoke direct `set_config` use from the request path.

- RLS is **enabled and forced** on every tenant table, so the table owner is bound too.
- The app role has **no BYPASSRLS** and can't turn RLS off.
- The tenant comes from a **transaction-local** setting (`set_config('app.tenant_id', $1, true)`), so it can't leak to the next request on a pooled connection.
- No tenant set means **zero rows**, not an error and not everything.
- **Composite foreign keys** carry the tenant, so a link row can't join one firm's account to another firm's contact.
- The audit log is **append-only** for the app role: it can insert, never update or delete.

## Run it

```bash
PGURL=postgresql://postgres@localhost:5432/postgres PGPASSWORD=postgres bash check.sh
```

It builds a throwaway database, applies `schema.sql` as the owner, seeds two firms, and runs 17 checks **as the real app role** (`SET ROLE`), then drops the database. Exit code 0 only if every check passes.

```
PASS  no tenant context sees zero contacts
PASS  firm A sees only its contacts
PASS  firm A cannot insert a row for firm B
PASS  firm A cannot move its row to firm B
PASS  firm A cannot link firm B's contact
PASS  table owner is bound too (FORCE)
PASS  app role cannot switch off RLS
...
17 passed, 0 failed
```

## In the application

Every request runs in one transaction that sets the tenant first:

```ts
export async function withTenant<T>(pool: Pool, tenantId: string, fn: (c: PoolClient) => Promise<T>): Promise<T> {
  const client = await pool.connect();
  try {
    await client.query("BEGIN");
    await client.query("SELECT set_config('app.tenant_id', $1, true)", [tenantId]);
    const result = await fn(client);
    await client.query("COMMIT");
    return result;
  } catch (error) {
    await client.query("ROLLBACK");
    throw error;
  } finally {
    client.release();
  }
}
```
