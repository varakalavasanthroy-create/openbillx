import { useEffect, useState } from "react";
import { api } from "./api";
import { Form, Field, Panel, value } from "./ui";

export const states = Array.from({ length: 38 }, (_, i) =>
  String(i + 1).padStart(2, "0"),
)
  .filter((v) => !["25", "28"].includes(v))
  .concat("97");

type Profile = {
  name: string;
  business: string;
  address: string;
  state_code: string;
  gstin: string | null;
  locked: boolean;
};

export function BillingSetup({
  tenant,
  store,
  refresh,
}: {
  tenant: string;
  store: string;
  refresh: () => Promise<void>;
}) {
  const [profile, setProfile] = useState<Profile>();
  const [error, setError] = useState(false);
  const path = "/billing-setup/" + store;
  useEffect(() => {
    const controller = new AbortController();
    api<Profile>(path, { signal: controller.signal }, tenant)
      .then(setProfile)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [path, tenant]);
  return (
    <Panel title="Set up billing">
      {error ? (
        <p role="alert">
          Could not load billing settings. Reopen Settings when online.
        </p>
      ) : !profile ? (
        <p role="status">Checking billing setup…</p>
      ) : (
        <>
          <p>{profile.business} · INR · Asia/Kolkata</p>
          <p>
            All registers share one sequence. The April financial year sets the
            first four digits. The ten-digit counter continues across years.
          </p>
          {profile.locked ? (
            <p role="status">
              Billing identity locked · {profile.name} · state{" "}
              {profile.state_code} · {profile.gstin || "No GSTIN recorded"}
            </p>
          ) : (
            <details>
              <summary>Confirm seller details before the first sale</summary>
              <Form
                onSubmit={async (form) => {
                  const state = value(form, "sellerState");
                  const body = {
                    name: value(form, "sellerName"),
                    address: value(form, "sellerAddress"),
                    gstin:
                      value(form, "sellerGSTIN").trim().toUpperCase() || null,
                    state_code: state,
                    currency: "INR",
                    series: "fiscal_merchant",
                    confirmed: form.has("confirmIdentity"),
                  };
                  const saved = await api<Profile>(
                    path,
                    {
                      method: "PUT",
                      headers: { "Idempotency-Key": "billing-setup-" + store },
                      body: JSON.stringify(body),
                    },
                    tenant,
                  );
                  setProfile(saved);
                  await refresh();
                }}
              >
                <Field
                  name="sellerName"
                  label="Billing location"
                  maxLength={120}
                  defaultValue={profile.name}
                />
                <Field
                  name="sellerAddress"
                  label="Seller address"
                  minLength={3}
                  maxLength={500}
                  defaultValue={profile.address}
                />
                <label className="field">
                  Seller state code
                  <select name="sellerState" defaultValue={profile.state_code}>
                    {states.map((code) => (
                      <option value={code} key={code}>
                        {code}
                      </option>
                    ))}
                  </select>
                </label>
                <Field
                  name="sellerGSTIN"
                  label="Seller GSTIN · if registered"
                  required={false}
                  minLength={15}
                  maxLength={15}
                  defaultValue={profile.gstin || ""}
                />
                <p>
                  Only the checksum and state are checked. Confirm registration
                  separately. Saving locks this identity for the whole business.
                </p>
                <label>
                  <input type="checkbox" name="confirmIdentity" required /> I
                  verified these details and the INR numbering policy.
                </label>
                <button className="button">Save billing identity</button>
              </Form>
            </details>
          )}
          <ol>
            <li>
              Check the business name and location before issuing invoices.
            </li>
            <li>
              Choose a receipt language, paper width and footer in store
              settings below.
            </li>
            <li>
              Pair devices and invite staff with access to the correct stores.
            </li>
          </ol>
        </>
      )}
    </Panel>
  );
}
