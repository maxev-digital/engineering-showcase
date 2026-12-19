-- Tenant walls enforced by Postgres, not by application code.
-- Run as the owner role. Every tenant table has RLS ENABLED and FORCED (so the owner is bound too),
-- and the app role cannot bypass it. The tenant comes from a transaction-local setting.

CREATE SCHEMA app;
-- gen_random_uuid() is built in since Postgres 13; no extension needed.

-- NULL when unset, so "no tenant context" matches no rows instead of erroring or matching everything.
CREATE FUNCTION app.current_tenant() RETURNS uuid
  LANGUAGE sql STABLE
  AS $$ SELECT NULLIF(current_setting('app.tenant_id', true), '')::uuid $$;

CREATE TABLE app.tenants (
  id   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  slug text NOT NULL UNIQUE,
  name text NOT NULL
);

CREATE TABLE app.contacts (
  tenant_id  uuid NOT NULL REFERENCES app.tenants(id),
  id         uuid NOT NULL DEFAULT gen_random_uuid(),
  first_name text NOT NULL,
  email      text,
  PRIMARY KEY (tenant_id, id)
);

CREATE TABLE app.accounts (
  tenant_id uuid NOT NULL REFERENCES app.tenants(id),
  id        uuid NOT NULL DEFAULT gen_random_uuid(),
  name      text NOT NULL,
  PRIMARY KEY (tenant_id, id)
);

-- Composite foreign keys carry the tenant: a link row can only join an account and a contact
-- of the SAME tenant, even if a bug passed the wrong id.
CREATE TABLE app.account_contacts (
  tenant_id  uuid NOT NULL,
  account_id uuid NOT NULL,
  contact_id uuid NOT NULL,
  PRIMARY KEY (tenant_id, account_id, contact_id),
  FOREIGN KEY (tenant_id, account_id) REFERENCES app.accounts (tenant_id, id),
  FOREIGN KEY (tenant_id, contact_id) REFERENCES app.contacts (tenant_id, id)
);

CREATE TABLE app.audit_log (
  tenant_id uuid NOT NULL REFERENCES app.tenants(id),
  id        bigint GENERATED ALWAYS AS IDENTITY,
  action    text NOT NULL,
  at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id)
);

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['contacts', 'accounts', 'account_contacts', 'audit_log'] LOOP
    EXECUTE format('ALTER TABLE app.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE app.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format(
      'CREATE POLICY tenant_isolation ON app.%I USING (tenant_id = app.current_tenant()) WITH CHECK (tenant_id = app.current_tenant())', t);
  END LOOP;
END $$;

ALTER TABLE app.tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.tenants FORCE ROW LEVEL SECURITY;
CREATE POLICY own_tenant ON app.tenants FOR SELECT USING (id = app.current_tenant());

-- The app role: read/write tenant data, read its own tenant row, append-only audit log.
GRANT USAGE ON SCHEMA app TO rls_demo_app;
GRANT SELECT ON app.tenants TO rls_demo_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON app.contacts, app.accounts, app.account_contacts TO rls_demo_app;
GRANT SELECT, INSERT ON app.audit_log TO rls_demo_app;
GRANT EXECUTE ON FUNCTION app.current_tenant() TO rls_demo_app;
