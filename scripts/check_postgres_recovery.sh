#!/usr/bin/env bash
# Exercise a clean, isolated upgrade and restore. No existing DB connection is used.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=services/api
password="$(.venv/bin/python -c 'import secrets;print(secrets.token_hex(24))')"
container="$(docker run --rm -d -e POSTGRES_USER=grove -e POSTGRES_PASSWORD="$password" -p 127.0.0.1::5432 postgres:17-alpine)"
trap 'docker stop "$container" >/dev/null' EXIT
port="$(docker port "$container" 5432/tcp | cut -d: -f2)"
export DATABASE_URL="postgresql+psycopg://grove:$password@127.0.0.1:$port/recovery_source"
for attempt in {1..60}; do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U grove >/dev/null; then break; fi
    sleep 1
done
docker exec "$container" createdb -U grove recovery_source
docker exec "$container" createdb -U grove recovery_restored
.venv/bin/alembic upgrade 0009
SEED_PASSWORD="$(.venv/bin/python -c 'import secrets;print(secrets.token_urlsafe(24))')" .venv/bin/python scripts/seed.py
.venv/bin/alembic upgrade head
.venv/bin/python - <<'PY'
from fastapi.testclient import TestClient
from grove.main import app
import secrets
with TestClient(app) as client:
    password=secrets.token_urlsafe(24)
    response=client.post("/api/v1/auth/register",json={"name":"Test","email":"demo@example.test","business":"Recovery","password":password})
    h={"Authorization":"Bearer "+response.json()["access_token"]}
    store=client.get("/api/v1/stores",headers=h).json()[0]["id"]
    tenant=client.get("/api/v1/tenants",headers=h).json()[0]["tenant_id"]
    enrollment=client.post("/api/v1/devices",json={"label":"Counter A","store_id":store},
        headers={**h,"X-Tenant":tenant,"Idempotency-Key":"test-restore-01"})
    assert enrollment.status_code==201
    grant=client.post("/api/v1/auth/device",headers={"Authorization":"Bearer "+enrollment.json()["pairing_token"]})
    assert grant.status_code==200
    machine={"Authorization":"Bearer "+grant.json()["access_token"]}
    assert client.get("/api/v1/device/store",headers=machine).json()["store_id"]==store
    def post(path,**body):
        request=client.post("/api/v1/"+path,headers=h,json=body)
        assert request.is_success,request.text
        return request.json()
    from grove.lots import today
    offer=client.post("/api/v1/sponsored",headers={**h,"Idempotency-Key":"test-offer-restore"},json={"sponsor":"Market","terms":"Review this synthetic sample","through":today()})
    assert offer.status_code==201
    cid=post("customers",name="Test")["id"]
    post("directory/profiles/"+cid+"/channels",address="test@example.test")
    post("directory/profiles/"+cid+"/notes",note="Recovery test")
    post("directory/inbox",customer_id=cid,channel="counter",subject="Example")
    post("rewards/issue/"+cid,verified_in_person=True)
    post("engagement/settings",action="configure",version=0)
    post("engagement/settings",action="authorize",version=1)
    post("consents",customer_id=cid,purpose="marketing",granted=True,policy_version="test-v1")
    campaign=post("campaigns",title="Test",message="Local only")["id"]
    post("engagement/campaigns/"+campaign+"/review",budget_minor=5,unit_minor=1)
    post("engagement/campaigns/"+campaign+"/action",action="schedule")
    p=client.post("/api/v1/products",headers=h,json={"sku":"DEMO","name":"Test","price_minor":10000,"tax_bps":300,"cess_bps":200}).json()["id"]
    assert client.post("/api/v1/inventory/adjust",headers=h,json={"quantity":"2","product_id":p,"store_id":store,"reason":"Opening"}).status_code==201
    inv=client.post("/api/v1/pos/checkout",headers={**h,"Idempotency-Key":"recovery-001"},json={"store_id":store,"tender":"external_pending","lines":[{"product_id":p,"quantity":"1","serial_numbers":["DRILL-0001"],"warranty_months":12}]}).json()
    assert inv["total_minor"] == 10500 and inv["snapshot"]["lines"][0]["cess_minor"] == 200
    bank=client.post("/api/v1/accounting/bank-entries",headers={**h,"Idempotency-Key":"recovery-002"},json={"invoice_id":inv["id"],"reference":"bank-test","kind":"collection","amount_minor":10500,"fee_minor":10,"currency":"INR","confirmed":True})
    assert bank.status_code==201,bank.text
    assert client.get("/api/v1/accounting/trial-balance",headers=h).json()["balanced"]
    assert client.post("/api/v1/auth/recovery-key",headers=h,json={"current_password":password}).is_success
    receipt=client.post("/api/v1/wallet/claim",headers=h,json={"token":inv["receipt_token"]}).json()
    item=receipt["warranty_items"][0]
    assert item["serial_numbers"] == ["DRILL-0001"] and item["warranty_months"] == 12
    assert item["warranty_until"] == receipt["warranty_until"]
    url="/api/v1/wallet/"+receipt["id"]
    assert client.patch(url,headers=h,json={"return_until":"2030-12-01"}).is_success
    assert client.put(url+"/reminders/return",headers=h,json={"days_before":5,"timezone":"Asia/Kolkata"}).is_success
    assert client.put(url+"/personal",headers=h,json={"revision":0,"tags":["Demo"]}).is_success
    tracker=client.post("/api/v1/wallet/care",headers={**h,"Idempotency-Key":"sample-005"},
        json={"kind":"warranty","receipt_id":receipt["id"],"line":0,"confirmed":True,
              "source":"user","confidence":"reported","end":"2035-12-31",
              "reminder":{"timezone":"Asia/Kolkata","days_before":2}})
    assert tracker.status_code==201,tracker.text
    plan=client.post(url+"/plan",headers={**h,"Idempotency-Key":"recovery-003"},
        json={"expected_minor":10500,"people":[{"name":"A"},{"name":"B"}]}).json()
    assert client.post(url+"/plan/"+plan["id"]+"/events",headers={**h,"Idempotency-Key":"recovery-004"},
        json={"participant":"A","action":"settled"}).is_success
    client.cookies.clear()
    recipient="recovery-wallet@example.test"
    guest=client.post("/api/v1/auth/register",json={"name":"Recovery reader","email":recipient,"password":secrets.token_urlsafe(24)}).json()
    gh={"Authorization":"Bearer "+guest["access_token"]}
    assert client.put("/api/v1/expenses/rules",headers=h,json={"merchant":"Recovery","currency":"INR","category":"Test"}).is_success
    assert client.put("/api/v1/expenses/allocations/"+receipt["id"],headers=h,json={"expected_minor":10500,"currency":"INR","mode":"basis_points","parts":[{"category":"Goods","units":6000},{"category":"Other","units":4000}]}).is_success
    member=post("wallet-groups/invitations",email=recipient,group_name="Family",label="Guest")
    assert client.post("/api/v1/wallet-groups/accept",headers=gh,json={"code":member["code"]}).is_success
    assert client.put("/api/v1/wallet-groups/members/"+member["id"]+"/receipts/"+receipt["id"],headers=h,json={"fields":["merchant"]}).is_success
    assert client.get("/api/v1/wallet-groups",headers=gh).json()["incoming"][0]["snapshot"]=={"merchant":"Recovery"}

PY
docker exec "$container" pg_dump -U grove -Fc recovery_source | docker exec -i "$container" pg_restore --exit-on-error -U grove -d recovery_restored
for table in products invoices journals stock_movements bank_entries account_security wallet_receipts reminders split_plans split_events audit_events outbox wallet_profiles care_records delivery_clock wallet_alerts private_actions customers contact_channels customer_events consents conversations reward_links integration_status campaigns campaign_reviews local_deliveries work_ticks expense_rules expense_allocations wallet_members wallet_grants organizations devices service_credentials provision_actions sponsored_offers; do

  snapshot() {
    docker exec "$container" psql -U grove -d "$1" -At -v ON_ERROR_STOP=1 -c \
       "SELECT count(*),md5(string_agg(to_jsonb(t)::text,'' ORDER BY id)) FROM $table t"
  }
  before="$(snapshot recovery_source)"
  after="$(snapshot recovery_restored)"
  [[ "$before" == "$after" && "$before" != '0|' ]]
  echo "$table ${before%%|*} rows matched"
done
# The row comparisons above cover values. Also check the upgraded schema and
# relationship between a restored invoice and its claimed device coverage.
actual="$(docker exec -i "$container" psql -XAt -U grove -d recovery_restored -v ON_ERROR_STOP=1 <<'SQL'
SELECT 'Migration ' || version_num FROM alembic_version;
SELECT count(*) || ' public schema policies' FROM pg_policies WHERE schemaname='public';
SELECT 'Restored invoice cess and device warranty verified'
FROM invoices i JOIN wallet_receipts w ON w.invoice_id = i.id
WHERE i.total_minor = 10500 AND i.snapshot #>> '{lines,0,cess_minor}' = '200'
  AND i.snapshot #>> '{lines,0,serial_numbers,0}' = 'DRILL-0001'
  AND w.warranty_items #>> '{0,serial_numbers,0}' = 'DRILL-0001'
  AND w.warranty_items #>> '{0,warranty_months}' = '12'
  AND w.warranty_items #>> '{0,warranty_until}' = w.warranty_until;
SELECT 'Restored OCR retry schema verified'
WHERE to_regclass('public.ix_documents_retry') IS NOT NULL
  AND (SELECT count(*) FROM information_schema.columns
       WHERE table_schema='public' AND table_name='documents'
       AND column_name IN ('attempts','next_retry_at')) = 2;
SQL
)"
printf '%s\n' "$actual"
[[ "$actual" == 'Migration 0023
93 public schema policies
Restored invoice cess and device warranty verified
Restored OCR retry schema verified' ]]
