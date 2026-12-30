"use client";

import { useEffect, useState } from "react";
import { api, money } from "./api";
import { Panel } from "./ui";

type Item = {
  product_id: string;
  name: string;
  sku: string;
  unit: string;
  quantity: string;
  value_minor: number | null;
};

export type Valuation = {
  costed_value_minor: number;
  unvalued_products: number;
  lines: Item[];
};

type Movement = {
  id: string;
  created_at: string;
  reason: string;
  quantity_text: string;
  value_minor: number | null;
};

type Branch = { tenant: string; store: string };
const pageSize = 10;
const cost = (value: number | null) =>
  value === null ? "Uncosted" : money(value);

function History({ tenant, store, item }: Branch & { item: Item }) {
  const [cursors, setCursors] = useState<string[]>([]);
  const [retry, setRetry] = useState(0);
  const [rows, setRows] = useState<Movement[] | null>(null);
  const [failed, setFailed] = useState(false);
  const cursor = cursors.at(-1);
  useEffect(() => {
    const c = new AbortController();
    const params = new URLSearchParams({
      store_id: store,
      product_id: item.product_id,
      limit: String(pageSize + 1),
    });
    if (cursor) params.set("before_id", cursor);
    setRows(null);
    setFailed(false);
    api<Movement[]>(
      "/inventory/history?" + params,
      { signal: c.signal },
      tenant,
    )
      .then((data) => {
        if (!c.signal.aborted) setRows(data);
      })
      .catch(() => {
        if (!c.signal.aborted) setFailed(true);
      });
    return () => c.abort();
  }, [tenant, store, item, cursor, retry]);
  if (failed)
    return (
      <div role="alert">
        Could not load movements.{" "}
        <button type="button" onClick={() => setRetry(retry + 1)}>
          Retry history
        </button>
      </div>
    );
  if (!rows) return <p role="status">Loading movements…</p>;
  return (
    <div className="stack">
      <div
        className="table-scroll"
        role="region"
        aria-label="Stock movements"
        tabIndex={0}
      >
        <table>
          <caption>{item.sku} · Newest movements first · India time</caption>
          <thead>
            <tr>
              <th scope="col">Recorded</th>
              <th scope="col">Reason</th>
              <th scope="col">Quantity change</th>
              <th scope="col">Value change</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, pageSize).map((row) => (
              <tr key={row.id}>
                <td>
                  <time dateTime={row.created_at}>
                    {new Date(row.created_at).toLocaleString("en-IN", {
                      timeZone: "Asia/Kolkata",
                    })}
                  </time>
                </td>
                <td>{row.reason}</td>
                <td>
                  {row.quantity_text} {item.unit}
                </td>
                <td>{cost(row.value_minor)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && <p>No movements to show.</p>}
      <div className="row">
        <button
          type="button"
          disabled={!cursor}
          onClick={() => setCursors(cursors.slice(0, -1))}
        >
          Newer movements
        </button>
        <span role="status">Page {cursors.length + 1}</span>
        <button
          type="button"
          disabled={rows.length <= pageSize}
          onClick={() => setCursors([...cursors, rows[pageSize - 1].id])}
        >
          Older movements
        </button>
      </div>
    </div>
  );
}

export function StockReport({
  tenant,
  store,
  name,
  valuation,
}: Branch & { name: string; valuation: Valuation }) {
  const [text, setText] = useState("");
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState("");
  const search = text.trim().toLowerCase();
  const matches = valuation.lines.filter(
    (item) =>
      item.sku.toLowerCase().includes(search) ||
      item.name.toLowerCase().includes(search),
  );
  const pages = Math.max(1, Math.ceil(matches.length / pageSize));
  const current = Math.min(page, pages - 1);
  const visible = matches.slice(current * pageSize, (current + 1) * pageSize);
  const item = visible.find((row) => row.product_id === selected);
  function changePage(index: number) {
    setPage(index);
    setSelected("");
  }
  return (
    <Panel title="Stock at cost">
      <div className="stack">
        <div>
          <strong>
            {name} · {money(valuation.costed_value_minor)}
          </strong>
          <p>
            Store total at moving average cost. Products with stock but no
            recorded cost are excluded ({valuation.unvalued_products}).
          </p>
        </div>
        <details className="report-options">
          <summary>Review product balances and movements</summary>
          <div className="stack">
            <label className="field">
              Find by name or SKU
              <input
                type="search"
                value={text}
                onChange={(e) => {
                  setText(e.target.value);
                  changePage(0);
                }}
              />
            </label>
            {visible.length === 0 ? (
              <p role="status">
                {search
                  ? "No matching products with movements."
                  : "No stock movements recorded at this store."}
              </p>
            ) : (
              <>
                <div
                  className="table-scroll"
                  role="region"
                  aria-label="Stock by product"
                  tabIndex={0}
                >
                  <table>
                    <caption>{name} · Products with recorded movements</caption>
                    <thead>
                      <tr>
                        <th scope="col">Product</th>
                        <th scope="col">On hand</th>
                        <th scope="col">Stock value</th>
                        <th scope="col">History</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visible.map((row) => (
                        <tr key={row.product_id}>
                          <th scope="row">
                            <strong>{row.name}</strong>
                            <br />
                            {row.sku}
                          </th>
                          <td>
                            {row.quantity} {row.unit}
                          </td>
                          <td>{cost(row.value_minor)}</td>
                          <td>
                            <button
                              type="button"
                              className="text-button"
                              aria-expanded={row.product_id === selected}
                              aria-label={"Movements for " + row.sku}
                              onClick={() =>
                                setSelected(
                                  selected === row.product_id
                                    ? ""
                                    : row.product_id,
                                )
                              }
                            >
                              {row.product_id === selected
                                ? "Hide"
                                : "Movements"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {pages > 1 && (
                  <div className="row">
                    <button
                      type="button"
                      disabled={current === 0}
                      onClick={() => changePage(current - 1)}
                    >
                      Previous products
                    </button>
                    <span role="status">
                      {current + 1} of {pages}
                    </span>
                    <button
                      type="button"
                      disabled={current === pages - 1}
                      onClick={() => changePage(current + 1)}
                    >
                      Next products
                    </button>
                  </div>
                )}
                {item && (
                  <History
                    key={item.product_id}
                    item={item}
                    tenant={tenant}
                    store={store}
                  />
                )}
              </>
            )}
          </div>
        </details>
      </div>
    </Panel>
  );
}
