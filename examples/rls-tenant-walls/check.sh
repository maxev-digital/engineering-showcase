#!/usr/bin/env bash
# Proves the tenant walls in a throwaway database, acting as the app role.
# Creates rls_demo_check, applies schema.sql as the owner role, seeds two tenants as a superuser,
# then runs every check with SET ROLE inside a transaction that sets the tenant. Exit 0 only if all pass.
#   PGURL=postgresql://postgres@localhost:5432/postgres PGPASSWORD=postgres bash check.sh
set -euo pipefail
PGURL=${PGURL:-postgresql://localhost:5432/postgres}
DB=rls_demo_check
HERE=$(cd "$(dirname "$0")" && pwd)
DBURL="${PGURL%/*}/$DB"
q() { psql "$DBURL" -X -q -At -v ON_ERROR_STOP=1 "$@"; }

psql "$PGURL" -X -q -c "DROP DATABASE IF EXISTS $DB" -c "CREATE DATABASE $DB"
# Roles are cluster-wide: drop them after the database so the run leaves nothing behind.
trap 'psql "$PGURL" -X -q -c "DROP DATABASE IF EXISTS '"$DB"'" -c "DROP ROLE IF EXISTS rls_demo_app" -c "DROP ROLE IF EXISTS rls_demo_owner" >/dev/null' EXIT
for r in rls_demo_owner rls_demo_app; do
  psql "$PGURL" -X -q -c "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='$r') THEN CREATE ROLE $r NOLOGIN; END IF; END \$\$"
done
psql "$PGURL" -X -q -c "ALTER ROLE rls_demo_app NOBYPASSRLS" -c "ALTER ROLE rls_demo_owner NOBYPASSRLS"
q -c "GRANT CREATE ON DATABASE $DB TO rls_demo_owner"
q -c "SET ROLE rls_demo_owner" -f "$HERE/schema.sql" >/dev/null

A=00000000-0000-0000-0000-00000000000a; B=00000000-0000-0000-0000-00000000000b
CA=00000000-0000-0000-0000-0000000000ca; CB=00000000-0000-0000-0000-0000000000cb
q <<SQL
SET search_path = app;
INSERT INTO tenants (id, slug, name) VALUES ('$A', 'firm-a', 'Firm A'), ('$B', 'firm-b', 'Firm B');
INSERT INTO contacts (tenant_id, id, first_name, email) VALUES
  ('$A', '$CA', 'Ann', 'same@example.test'), ('$B', '$CB', 'Bob', 'same@example.test'),
  ('$A', gen_random_uuid(), 'Tess', 'tess@example.test');
INSERT INTO accounts (tenant_id, name) VALUES ('$A', 'A household'), ('$B', 'B household');
INSERT INTO audit_log (tenant_id, action) VALUES ('$A', 'contact.create');
SQL

pass=0; fail=0
check() { # name, expected (glob), role, tenant, sql
  local name=$1 want=$2 role=$3 tenant=$4 sql=$5 got
  got=$(printf "BEGIN;\nSET LOCAL ROLE %s;\nSELECT set_config('app.tenant_id', '%s', true) \\g /dev/null\n%s\nROLLBACK;\n" \
        "$role" "$tenant" "$sql" | psql "$DBURL" -X -q -At 2>&1 | grep -v '^ROLLBACK$' \
        | awk '/ERROR:/ && !e { e = $0 } { last = $0 } END { print (e ? e : last) }') || true
  if [[ "$got" == $want ]]; then pass=$((pass+1)); echo "PASS  $name"; else fail=$((fail+1)); echo "FAIL  $name (want $want, got $got)"; fi
}
APP=rls_demo_app OWNER=rls_demo_owner
check "no tenant context sees zero contacts"        "0"        $APP ""  "SELECT count(*) FROM app.contacts;"
check "firm A sees only its contacts"               "Ann,Tess" $APP $A  "SELECT string_agg(first_name, ',' ORDER BY first_name) FROM app.contacts;"
check "same email never matches across firms"       "1"        $APP $A  "SELECT count(*) FROM app.contacts WHERE email = 'same@example.test';"
check "firm A cannot read firm B by id"             "0"        $APP $A  "SELECT count(*) FROM app.contacts WHERE id = '$CB';"
check "firm A cannot insert a row for firm B"       "*row-level security*" $APP $A "INSERT INTO app.accounts (tenant_id, name) VALUES ('$B', 'x');"
check "firm A cannot move its row to firm B"        "*row-level security*" $APP $A "UPDATE app.contacts SET tenant_id = '$B' WHERE id = '$CA';"
check "firm A update of firm B row touches nothing" "0"        $APP $A  "WITH u AS (UPDATE app.contacts SET first_name = 'x' WHERE id = '$CB' RETURNING 1) SELECT count(*) FROM u;"
check "firm A delete of firm B row touches nothing" "0"        $APP $A  "WITH d AS (DELETE FROM app.contacts WHERE id = '$CB' RETURNING 1) SELECT count(*) FROM d;"
check "firm A cannot link firm B's contact"         "*account_contacts_tenant_id_contact_id_fkey*" $APP $A \
      "INSERT INTO app.account_contacts (tenant_id, account_id, contact_id) SELECT '$A', id, '$CB' FROM app.accounts LIMIT 1;"
check "firm A sees only its own tenant row"         "Firm A"   $APP $A  "SELECT string_agg(name, ',') FROM app.tenants;"
check "app role cannot create tenants"              "*permission denied*" $APP $A "INSERT INTO app.tenants (slug, name) VALUES ('evil', 'Evil');"
check "audit log accepts a new entry"              "1"        $APP $A  "WITH i AS (INSERT INTO app.audit_log (tenant_id, action) VALUES ('$A', 'contact.update') RETURNING 1) SELECT count(*) FROM i;"
check "audit log cannot be updated"                 "*permission denied*" $APP $A "UPDATE app.audit_log SET action = 'x';"
check "audit log cannot be deleted"                 "*permission denied*" $APP $A "DELETE FROM app.audit_log;"
check "table owner is bound too (FORCE)"            "0"        $OWNER "" "SELECT count(*) FROM app.contacts;"
check "app role cannot switch off RLS"              "*must be owner*" $APP $A "ALTER TABLE app.contacts DISABLE ROW LEVEL SECURITY;"
check "app role has no BYPASSRLS"                   "f"        $APP $A  "SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user;"

echo; echo "$pass passed, $fail failed"
[[ $fail -eq 0 ]]
