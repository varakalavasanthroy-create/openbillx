"use client";

import { useEffect, useState } from "react";
import { api, money } from "./api";
import { Field, Panel, value } from "./ui";

export function LotFields({ expiry = true }: { expiry?: boolean }) {
  return (
    <details className="batch-input">
      <summary>Batch details</summary>
      <Field label="Batch code" name="batch" required={false} maxLength={64} />
      {expiry && (
        <Field
          label="Expiry date"
          name="expires_on"
          type="date"
          required={false}
        />
      )}
      <small>
        Required for batch-tracked stock. Use the original code on transfers and
        counts.
      </small>
    </details>
  );
}

export function lotData(data: FormData) {
  const batch = value(data, "batch").trim(),
    expires_on = value(data, "expires_on");
  return { ...(batch ? { batch } : {}), ...(expires_on ? { expires_on } : {}) };
}

type Lot = {
  product_id: string;
  sku: string;
  name: string;
  category: string;
  unit: string;
  batch: string | null;
  expires_on: string | null;
  expired: boolean;
  quantity: string;
  value_minor: number | null;
};
type Movement = {
  id: string;
  quantity_text: string;
  reason: string;
  created_at: string;
};
export function LotReport({
  tenant,
  store,
}: {
  tenant: string;
  store: string;
}) {
  const [filters, setFilters] = useState({
    category: "",
    expires_by: "",
    offset: 0,
  });
  const [report, setReport] = useState<{
    lines: Lot[];
    more: boolean;
    as_of: string;
  } | null>(null);
  const [selected, select] = useState<Lot | null>(null),
    [history, setHistory] = useState<Movement[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    const c = new AbortController();
    setError("");
    setReport(null);
    setHistory([]);
    const params = new URLSearchParams({
      store_id: store,
      limit: "20",
      offset: String(filters.offset),
    });
    if (filters.category) params.set("category", filters.category);
    if (filters.expires_by) params.set("expires_by", filters.expires_by);
    async function load() {
      try {
        const r = await api<{ lines: Lot[]; more: boolean; as_of: string }>(
          "/inventory/lots?" + params,
          { signal: c.signal },
          tenant,
        );
        if (!c.signal.aborted) setReport(r);
        if (selected) {
          const q = new URLSearchParams({
            store_id: store,
            product_id: selected.product_id,
            limit: "25",
          });
          if (selected.batch) q.set("batch", selected.batch);
          const rows = await api<Movement[]>(
            "/inventory/history?" + q,
            { signal: c.signal },
            tenant,
          );
          if (!c.signal.aborted) setHistory(rows);
        }
      } catch (e) {
        if (!c.signal.aborted)
          setError(e instanceof Error ? e.message : "Could not read stock.");
      }
    }
    void load();
    return () => c.abort();
  }, [store, tenant, filters, selected]);
  function move(by: number) {
    select(null);
    setFilters({ ...filters, offset: filters.offset + by });
  }
  return (
    <Panel
      title="Stock by category and batch"
      action={<button onClick={() => move(0)}>Refresh batches</button>}
    >
      <div className="register-panel">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const d = new FormData(e.currentTarget);
            select(null);
            setFilters({
              category: value(d, "category").trim(),
              expires_by: value(d, "expires_by"),
              offset: 0,
            });
          }}
        >
          <div className="form-row">
            <Field label="Category" name="category" required={false} />
            <Field
              label="Expiring by"
              type="date"
              name="expires_by"
              required={false}
            />
          </div>
          <button>Filter stock</button>
        </form>
        {error && <p role="alert">{error}</p>}
        {!report && !error && <p role="status">Loading batches…</p>}
        {report && (
          <>
            <p className="fine-print">
              As of {report.as_of} in India. Expired units remain on hand until
              removed. Checkout excludes them.
            </p>
            {!report.lines.length ? (
              <p>No matching stock movements.</p>
            ) : (
              <div
                className="lot-scroll"
                tabIndex={0}
                role="region"
                aria-label="Stock by lot"
              >
                <table>
                  <thead>
                    <tr>
                      {[
                        "Product",
                        "Category",
                        "Batch",
                        "Expiry",
                        "On hand",
                        "Value",
                      ].map((x) => (
                        <th key={x} scope="col">
                          {x}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {report.lines.map((r) => (
                      <tr key={r.product_id + ":" + r.batch}>
                        <td>
                          <button onClick={() => select(r)}>
                            {r.sku} · {r.name}
                          </button>
                        </td>
                        <td>{r.category || "Unassigned"}</td>
                        <td>{r.batch || "Untracked"}</td>
                        <td>
                          {r.expires_on || "—"} {r.expired ? "· Expired" : ""}
                        </td>
                        <td>
                          {r.quantity} {r.unit}
                        </td>
                        <td>
                          {r.value_minor === null
                            ? "Unknown"
                            : money(r.value_minor)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="form-row">
              <button disabled={!filters.offset} onClick={() => move(-20)}>
                Previous batches
              </button>
              <button disabled={!report.more} onClick={() => move(20)}>
                Next batches
              </button>
            </div>
          </>
        )}
        {selected && (
          <section>
            <h3>
              Latest 25 movements · {selected.sku} {selected.batch}
            </h3>
            <ul>
              {history.map((r) => (
                <li key={r.id}>
                  {r.created_at.slice(0, 10)} · {r.reason} · {r.quantity_text}{" "}
                  {selected.unit}
                </li>
              ))}
            </ul>
            <button onClick={() => select(null)}>Hide movements</button>
          </section>
        )}
      </div>
    </Panel>
  );
}
