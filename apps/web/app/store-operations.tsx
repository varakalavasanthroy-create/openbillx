"use client";

import { FormEvent, ReactNode, useCallback, useEffect, useState } from "react";
import { api, Product, Store } from "./api";
import { LotFields, lotData, LotReport } from "./lot-report";
import { StockReport, type Valuation } from "./stock-report";
import { Field, Panel as Card, value, paise } from "./ui";

type Props = {
  tenant: string;
  store: string;
  stores: Store[];
  products: Product[];
  role: string;
  onChange: () => Promise<void>;
};

type Supplier = { id: string; name: string };
type Order = {
  id: string;
  supplier_id: string;
  store_id: string;
  status: string;
};
type Outstanding = {
  product_id: string;
  ordered_quantity: string;
  received_quantity: string;
  remaining_quantity: string;
};
type Transfer = {
  id: string;
  source_store_id: string;
  destination_store_id: string;
  state: string;
  lines: { product_id: string; quantity: string }[];
};
type Count = {
  store_id: string;
  reason: string;
  lines: {
    product_id: string;
    counted_quantity: string;
    expected_quantity: string;
    difference: string;
  }[];
};

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card title={title}>
      <div className="stack">{children}</div>
    </Card>
  );
}

function ProductField({ products }: { products: Product[] }) {
  return (
    <label className="field">
      Product
      <select name="product" defaultValue="" required>
        <option value="" disabled>
          Choose a product
        </option>
        {products.map((product) => (
          <option key={product.id} value={product.id}>
            {product.sku} · {product.name}
            {product.track_cost ? " (costed)" : ""}
          </option>
        ))}
      </select>
    </label>
  );
}

const field = (form: FormData, name: string) => value(form, name).trim();
const notice = (error: unknown) =>
  error instanceof Error ? error.message : "Please try again.";

export async function requestKey(tenant: string, path: string, body?: object) {
  const bytes = new TextEncoder().encode(JSON.stringify([tenant, path, body]));
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const fingerprint = Array.from(digest, (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  const slot = "openbillx-store-operation:" + fingerprint;
  const key = sessionStorage.getItem(slot) || crypto.randomUUID();
  sessionStorage.setItem(slot, key);
  return { slot, key };
}

export function StoreOperations({
  tenant,
  store,
  stores,
  products,
  role,
  onChange,
}: Props) {
  const [valuation, setValuation] = useState<Valuation | null>(null);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [transfers, setTransfers] = useState<Transfer[]>([]);
  const [orderId, setOrderId] = useState("");
  const [outstanding, setOutstanding] = useState<Outstanding[]>([]);
  const [count, setCount] = useState<Count | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const canApprove = role === "owner" || role === "manager";

  const load = useCallback(async () => {
    const [nextSuppliers, nextOrders, nextTransfers, totals, detail] =
      await Promise.all([
        api<Supplier[]>("/suppliers", {}, tenant),
        api<Order[]>("/purchases", {}, tenant),
        api<Transfer[]>("/inventory/transfers", {}, tenant),
        api<Valuation>("/inventory/valuation?store_id=" + store, {}, tenant),
        orderId
          ? api<{ outstanding: Outstanding[] }>(
              `/purchases/${orderId}/receipts`,
              {},
              tenant,
            )
          : Promise.resolve(null),
      ]);
    setValuation(totals);
    setSuppliers(nextSuppliers);
    setOrders(nextOrders.filter((order) => order.store_id === store));
    setTransfers(
      nextTransfers.filter((transfer) =>
        [transfer.source_store_id, transfer.destination_store_id].includes(
          store,
        ),
      ),
    );
    setOutstanding(detail?.outstanding ?? []);
  }, [orderId, store, tenant]);
  useEffect(() => {
    load().catch((reason) => setError(notice(reason)));
  }, [load]);

  async function run(action: () => Promise<string>, changed = true) {
    setBusy(true);
    setMessage("");
    setError("");
    try {
      const result = await action();
      setMessage(result);
      if (changed) await Promise.all([load(), onChange()]);
    } catch (reason) {
      setError(notice(reason));
    } finally {
      setBusy(false);
    }
  }

  async function post<T>(path: string, body?: object, retry = true) {
    const saved = retry ? await requestKey(tenant, path, body) : null;
    const result = await api<T>(
      path,
      {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
        headers: saved ? { "Idempotency-Key": saved.key } : undefined,
      },
      tenant,
    );
    if (saved) sessionStorage.removeItem(saved.slot);
    return result;
  }

  function form(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    return new FormData(event.currentTarget);
  }
  const productName = (id: string) =>
    products.find((product) => product.id === id)?.name || id;
  const storeName = (id: string) =>
    stores.find((location) => location.id === id)?.name || id;
  const selected = orders.find((order) => order.id === orderId);

  return (
    <div className="stack">
      <LotReport key={String(busy)} tenant={tenant} store={store} />
      {valuation && (
        <StockReport
          tenant={tenant}
          store={store}
          name={storeName(store)}
          valuation={valuation}
        />
      )}
      {message && <p role="status">{message}</p>}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button
        type="button"
        disabled={busy}
        onClick={() =>
          run(async () => {
            await load();
            return "Store operations refreshed.";
          }, false)
        }
      >
        Refresh store operations
      </button>
      <div className="split-layout">
        <Panel title="Suppliers and purchases">
          <form
            onSubmit={(event) => {
              const values = form(event);
              run(async () => {
                await post(
                  "/suppliers",
                  {
                    name: field(values, "name"),
                    contact: field(values, "contact"),
                  },
                  false,
                );
                return "Supplier added.";
              });
            }}
          >
            <fieldset disabled={busy}>
              <Field label="Supplier name" name="name" />
              <Field label="Supplier contact" name="contact" required={false} />
              <button type="submit">Add supplier</button>
            </fieldset>
          </form>
          <form
            onSubmit={(event) => {
              const values = form(event);
              run(async () => {
                const order = await post<Order>("/purchases", {
                  store_id: store,
                  supplier_id: field(values, "supplier"),
                  lines: [
                    {
                      product_id: field(values, "product"),
                      quantity: field(values, "quantity"),
                      ...(field(values, "cost")
                        ? { unit_cost_minor: paise(values, "cost") }
                        : {}),
                    },
                  ],
                });
                setOrderId(order.id);
                return "Draft purchase saved.";
              });
            }}
          >
            <fieldset disabled={busy || !store}>
              <label className="field">
                Order supplier
                <select name="supplier" defaultValue="" required>
                  <option value="" disabled>
                    Choose a supplier
                  </option>
                  {suppliers.map((supplier) => (
                    <option key={supplier.id} value={supplier.id}>
                      {supplier.name}
                    </option>
                  ))}
                </select>
              </label>
              <ProductField products={products} />
              <Field
                label="Ordered quantity"
                name="quantity"
                type="number"
                min="0.001"
                step="0.001"
              />
              <Field
                label="Purchase unit cost · INR for costed products"
                name="cost"
                type="number"
                min="0"
                step="0.01"
                required={false}
              />
              <button type="submit">Create draft purchase</button>
            </fieldset>
          </form>
        </Panel>
        <Panel title="Receive purchase">
          <label className="field">
            Purchase order
            <select
              value={orderId}
              onChange={(event) => setOrderId(event.target.value)}
            >
              <option value="">Choose an order</option>
              {orders.map((order) => (
                <option key={order.id} value={order.id}>
                  {suppliers.find(
                    (supplier) => supplier.id === order.supplier_id,
                  )?.name || "Supplier"}{" "}
                  · {order.status.replaceAll("_", " ")} · {order.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          {selected?.status === "draft" && canApprove && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await post(`/purchases/${selected.id}/approve`);
                  return "Purchase approved.";
                })
              }
            >
              Approve purchase
            </button>
          )}
          {selected &&
            ["draft", "approved"].includes(selected.status) &&
            canApprove && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    await post(`/purchases/${selected.id}/cancel`);
                    return "Purchase cancelled.";
                  })
                }
              >
                Cancel purchase
              </button>
            )}
          {selected && outstanding.length > 0 && (
            <ul>
              {outstanding.map((line) => (
                <li key={line.product_id}>
                  {productName(line.product_id)} · {line.received_quantity}{" "}
                  received · {line.remaining_quantity} remaining
                </li>
              ))}
            </ul>
          )}
          {selected &&
            ["approved", "partially_received"].includes(selected.status) && (
              <form
                onSubmit={(event) => {
                  const values = form(event);
                  run(async () => {
                    await post(`/purchases/${selected.id}/receipts`, {
                      lines: [
                        {
                          ...lotData(values),
                          product_id: field(values, "product"),
                          quantity: field(values, "quantity"),
                        },
                      ],
                    });
                    return "Goods received and stock recorded.";
                  });
                }}
              >
                <fieldset disabled={busy}>
                  <label className="field">
                    Product to receive
                    <select name="product" defaultValue="" required>
                      <option value="" disabled>
                        Choose an outstanding product
                      </option>
                      {outstanding
                        .filter((line) => line.remaining_quantity !== "0.000")
                        .map((line) => (
                          <option key={line.product_id} value={line.product_id}>
                            {productName(line.product_id)}
                          </option>
                        ))}
                    </select>
                  </label>
                  <LotFields />
                  <Field
                    label="Received quantity"
                    name="quantity"
                    type="number"
                    min="0.001"
                    step="0.001"
                  />
                  <button type="submit">Record goods receipt</button>
                </fieldset>
              </form>
            )}
        </Panel>
      </div>
      <div className="split-layout">
        <Panel title="Stock transfers">
          <form
            onSubmit={(event) => {
              const values = form(event);
              run(async () => {
                await post("/inventory/transfers", {
                  source_store_id: store,
                  destination_store_id: field(values, "target"),
                  lines: [
                    {
                      ...lotData(values),
                      product_id: field(values, "product"),
                      quantity: field(values, "quantity"),
                    },
                  ],
                });
                return "Draft transfer saved.";
              });
            }}
          >
            <fieldset disabled={busy || !store}>
              <label className="field">
                Destination store
                <select name="target" defaultValue="" required>
                  <option value="" disabled>
                    Choose a destination
                  </option>
                  {stores
                    .filter((location) => location.id !== store)
                    .map((location) => (
                      <option key={location.id} value={location.id}>
                        {location.name}
                      </option>
                    ))}
                </select>
              </label>
              <LotFields expiry={false} />
              <ProductField products={products} />
              <Field
                label="Transfer quantity"
                name="quantity"
                type="number"
                min="0.001"
                step="0.001"
              />
              <button type="submit">Create draft transfer</button>
            </fieldset>
          </form>
          {!transfers.length && <p>No transfers for this store.</p>}
          {transfers.map((transfer) => (
            <article key={transfer.id}>
              <p>
                {storeName(transfer.source_store_id)} →{" "}
                {storeName(transfer.destination_store_id)} · {transfer.state}
              </p>
              <ul>
                {transfer.lines.map((line) => (
                  <li key={line.product_id}>
                    {productName(line.product_id)} · {line.quantity}
                  </li>
                ))}
              </ul>
              {(transfer.state === "draft"
                ? ["dispatch", "cancel"]
                : transfer.state === "dispatched"
                  ? ["receive", "cancel"]
                  : []
              ).map((action) => (
                <button
                  type="button"
                  disabled={busy}
                  key={action}
                  onClick={() =>
                    run(async () => {
                      await post(
                        `/inventory/transfers/${transfer.id}/${action}`,
                      );
                      return `Transfer ${action === "dispatch" ? "dispatched" : action === "receive" ? "received" : "cancelled"}.`;
                    })
                  }
                >
                  {action[0].toUpperCase() + action.slice(1)} transfer
                </button>
              ))}
            </article>
          ))}
        </Panel>
        <Panel title="Physical stock count">
          <form
            onSubmit={(event) => {
              const values = form(event);
              setCount(null);
              run(async () => {
                const reason = field(values, "reason");
                const result = await post<Omit<Count, "reason">>(
                  "/inventory/stocktakes/preview",
                  {
                    store_id: store,
                    reason,
                    lines: [
                      {
                        ...lotData(values),
                        product_id: field(values, "product"),
                        counted_quantity: field(values, "quantity"),
                      },
                    ],
                  },
                  false,
                );
                setCount({ ...result, reason });
                return "Compare the count with the ledger before applying.";
              }, false);
            }}
          >
            <fieldset disabled={busy || !store}>
              <ProductField products={products} />
              <LotFields />
              <Field
                label="Counted quantity"
                name="quantity"
                type="number"
                min="0"
                step="0.001"
              />
              <Field label="Reason" name="reason" />
              <button type="submit">Preview stock count</button>
            </fieldset>
          </form>
          {count && (
            <div>
              <ul>
                {count.lines.map((line) => (
                  <li key={line.product_id}>
                    {productName(line.product_id)} · Ledger{" "}
                    {line.expected_quantity} · Counted {line.counted_quantity} ·
                    Change {line.difference}
                  </li>
                ))}
              </ul>
              {canApprove ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      const { lines, ...body } = count;
                      await post("/inventory/stocktakes", {
                        ...body,
                        lines: lines.map(
                          ({ difference: _difference, ...line }) => line,
                        ),
                      });
                      setCount(null);
                      return "Stock count applied.";
                    })
                  }
                >
                  Apply reviewed count
                </button>
              ) : (
                <p>A manager must verify and apply this count.</p>
              )}
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
