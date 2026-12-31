# Businesses and store devices

## Start from Settings

With an active account, choose **Settings → Account & privacy → Create a separate business**. Enter the organization, business display name and first location. Select the new business from the Business menu if you belong to more than one. This creates a separate owner membership and store. It does not move staff, issued invoices, stock or wallet data.

An owner can change the organization and display names under **Business profile**. Reload if a different owner has changed the profile. Issued invoices keep their original merchant snapshot. Organization names are supplied by the operator. This step does not verify the entity or change tax registration.

Under **Store devices**, select **Manage devices**, give the device a label and choose one location. Transfer the pairing code to the intended integration through a private channel. The page clears the code when hidden or closed and after five minutes. A displayed code can still be used until it expires, is exchanged or the owner rotates or revokes it. If delivery fails, choose **Issue new code**. The old code or credential immediately stops working once the operation commits. **Revoke device** permanently ends this registration. A replacement needs a new registration.

The only service scope is `store:read`. A device receives its own identifier, tenant ID, store ID and store name. This does not sign a user in or allow checkout. The [paired file agent](../../services/pos-agent/README.md) needs a separate signed-in operator for sales. Its checkout endpoint verifies the device again under the tenant write lock. Revoking the device blocks that route even if a staff session is still active. Separately revoke compromised staff access. Keep the credential in protected device storage, never in a URL, log, shell history or support ticket. No physical terminal or external service is provisioned by this exercise.

## Contract for integrations

Use the [OpenAPI definition](../../packages/api-client/openapi.json). All paths below are relative to `/api/v1`. Use TLS. Pass account authorization or an origin-checked session cookie for user operations. A consumer can create a new business. Creating or changing a membership on a different business still requires its existing invitation or ownership controls.

| Operation | Input and result |
|---|---|
| GET /tenants | Return only memberships of the signed-in account. A listed membership can have no assigned stores. Selection still requires an eligible assignment. |
| POST /tenants | Omit X-Tenant. Send organization, business and a store with a name and optional address. The caller becomes owner of the new tenant. |
| GET /tenants/{tenant_id} | Select the same business in X-Tenant. Return its current names, opaque IDs, role and revision. |
| PATCH /tenants/{tenant_id} | Owner supplies both names and current revision. A stale edit returns 409. |
| GET /devices and GET /devices/{device_id} | Require the owner's X-Tenant. Filter the list with store_id. No hashes or secrets in these views. |
| POST /devices | Owner supplies label and store_id in the selected business. The response includes a one-use pairing_token. |
| POST /devices/{device_id}/rotate | Owner invalidates the previous generation and receives a new five-minute pairing token. |
| DELETE /devices/{device_id} | Owner disables both exchange and store access. The audit and revoked registration remain. |
| POST /auth/device | Send the pairing bearer without X-Tenant. One successful exchange returns a 30-day access_token, expiry in epoch seconds and scope. No user cookie is issued. |
| POST /devices/{device_id}/checkout | Supply an operator bearer, X-Tenant, X-Checkout-Actor, X-Device-Credential and a stable pos-agent idempotency key. Requires checkout permission for the assigned store. Only confirmation identifiers and replay status are returned. |
| GET /device/store | Send only the service bearer. Requests with X-Tenant are rejected. An expired or revoked credential returns 401. |

List endpoints support offset from zero and limit from 1 through 100. The audit endpoint also accepts a request ID. The API validates role and business before accessing selected records. Browser writes check the configured origin. Errors omit the submitted values. Bad input, invalid authorization, forbidden operations, absent objects and conflicts are distinguished by status.

Send a fresh **Idempotency-Key** on owner writes to tenants and devices. Use 8 to 100 letters, digits, dots, underscores, colons or hyphens. Existing clients can also supply keys on store creation, store assignments, consent events and privacy requests. Without a key these older routes keep their original behavior. One account and selected business share a key space. Account-level provisioning and privacy requests use a separate key space without a business. The server binds the operation and payload to the key. Changed payloads return 409. Exact retries return the resource in its current state, with no extra side effect and no second copy of a secret. A late retry cannot restore revoked staff assignments. A pairing exchange intentionally consumes its token once. A lost exchange needs a new code.

## Verification

Run the [provisioning tests](../../tests/test_provisioning.py) with `PYTHONPATH=services/api .venv/bin/pytest -q tests/test_provisioning.py`. For restricted-policy tests set TEST_DATABASE_URL only to a disposable PostgreSQL database. The suite replaces its contents. Use `npx playwright test tests/e2e/provisioning.spec.ts` on the local test stack for the two-business browser flow. See [migration and rollback](deploy.md) for operator steps.
