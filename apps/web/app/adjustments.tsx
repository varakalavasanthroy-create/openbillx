"use client";
import { useEffect, useState } from "react";
import { api, money } from "./api";
import { Panel, Form, Field, value } from "./ui";
import { requestKey } from "./store-operations";

type Request = {
  id: string;
  sku: string;
  delta: string;
  balance: string;
  unit: string;
  can_review: boolean;
  change: {
    reason: string;
    batch?: string;
    expires_on?: string;
    unit_cost_minor?: number;
  };
};
export async function sendStockOrOfferRequest(
  tenant: string,
  path: string,
  body: object,
) {
  const { key, slot } = await requestKey(tenant, path, body);
  await api(
    path,
    {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Idempotency-Key": key },
    },
    tenant,
  );
  sessionStorage.removeItem(slot);
}

export function AdjustmentReview({
  tenant,
  store,
  refresh,
}: {
  tenant: string;
  store: string;
  refresh: () => Promise<void>;
}) {
  const [rows, setRows] = useState<Request[]>([]);
  const [message, setMessage] = useState("");
  const [version, reload] = useState(0);
  useEffect(() => {
    let active = true;
    api<Request[]>(
      "/inventory/adjustments?store_id=" + encodeURIComponent(store),
      {},
      tenant,
    ).then(
      (result) => {
        if (active) {
          setRows(result);
          setMessage("");
        }
      },
      () => {
        if (active)
          setMessage(
            "Could not load pending adjustments. Retry when connected.",
          );
      },
    );
    return () => {
      active = false;
    };
  }, [version, store, tenant]);
  return (
    <Panel
      title="Pending stock adjustments"
      action={
        <button onClick={() => reload((v) => v + 1)}>Reload requests</button>
      }
    >
      {message ? (
        <p role="alert">{message}</p>
      ) : !rows.length ? (
        <p>No requests awaiting review.</p>
      ) : null}
      {rows.map((r) => (
        <div key={r.id}>
          <h3>
            {r.sku} · {r.delta} {r.unit}
          </h3>
          <p>
            Previous balance {r.balance} · {r.change.reason}
          </p>
          {r.change.batch && (
            <p>
              Batch {r.change.batch} · {r.change.expires_on}
            </p>
          )}
          {r.change.unit_cost_minor != null && (
            <p>Unit cost {money(r.change.unit_cost_minor)}</p>
          )}
          {r.can_review ? (
            <Form
              onSubmit={async (form) => {
                const body = {
                  note: value(form, "note"),
                  approve: value(form, "decision") === "approve",
                };
                await sendStockOrOfferRequest(
                  tenant,
                  "/inventory/adjustments/" + r.id + "/review",
                  body,
                );
                reload((v) => v + 1);
                await refresh();
              }}
            >
              <Field
                label="Decision note"
                name="note"
                minLength={3}
                maxLength={160}
              />
              <label className="field">
                Decision
                <select name="decision" required defaultValue="">
                  <option value="">Select decision</option>
                  <option value="reject">Reject</option>
                  <option value="approve">Approve and adjust stock</option>
                </select>
              </label>
              <button>Record decision</button>
            </Form>
          ) : (
            <p>Another supervisor must review your request.</p>
          )}
        </div>
      ))}
    </Panel>
  );
}
