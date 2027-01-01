import { RegisterShifts } from "../register-shifts";
import { states } from "../billing-setup";
import { HeldSales } from "../held-sales";
import { CartDictation } from "../cart-dictation";
import { Kitchen } from "../kitchen";
import { Panel, Empty } from "../ui";
import { money, Sale } from "../api";
import { removePending } from "../outbox";
import type { ActiveSession } from "../hooks/useSession";
import type { OfflinePos } from "../hooks/useOfflinePos";

type Props = {
  session: Pick<
    ActiveSession,
    | "view"
    | "tenant"
    | "store"
    | "products"
    | "customers"
    | "setError"
    | "online"
    | "queue"
    | "busy"
    | "setBusy"
    | "discounts"
    | "setDiscounts"
    | "devices"
    | "setDevices"
    | "practice"
    | "setPractice"
    | "setSupply"
    | "cart"
    | "setCart"
    | "totals"
    | "search"
    | "setSearch"
    | "customer"
    | "setCustomer"
    | "coupon"
    | "setCoupon"
    | "lastReceipt"
    | "setLastReceipt"
    | "kitchenEnabled"
    | "tender"
    | "setTender"
    | "offlineRestored"
    | "catalogStore"
    | "supply"
    | "role"
    | "canManage"
    | "tell"
    | "refresh"
  >;
  checkout: OfflinePos;
};

export function PosCheckoutTab({ session, checkout }: Props) {
  const {
    view,
    tenant,
    store,
    products,
    customers,
    setError,
    online,
    queue,
    busy,
    setBusy,
    discounts,
    setDiscounts,
    devices,
    setDevices,
    practice,
    setPractice,
    setSupply,
    cart,
    setCart,
    totals,
    search,
    setSearch,
    customer,
    setCustomer,
    coupon,
    setCoupon,
    lastReceipt,
    setLastReceipt,
    kitchenEnabled,
    tender,
    setTender,
    offlineRestored,
    catalogStore,
    supply,
    role,
    canManage,
    tell,
    refresh,
  } = session;
  const {
    enableOffline,
    disableOffline,
    finishSale,
    provisionalTotal,
    sale,
    sync,
  } = checkout;

  return (
    <>
      {queue.length > 0 && (
        <section className="queue">
          <div>
            <strong>
              {queue.length} provisional {queue.length === 1 ? "sale" : "sales"}{" "}
              on this device
            </strong>
            <p>
              Invoices are issued after the server confirms stock and totals.
            </p>
          </div>
          <button disabled={busy || !online || offlineRestored} onClick={sync}>
            Sync now
          </button>
          {queue.map((row) => (
            <div className="queue-row" key={row.id}>
              <span>
                {new Date(row.created).toLocaleString()} ·{" "}
                {row.error
                  ? "Needs review · " + row.error
                  : busy && online
                    ? "Syncing…"
                    : "Waiting to sync"}
              </span>
              <button
                onClick={() => {
                  const lines = row.sale.lines.map((item, index) => {
                    const name =
                      products.find((product) => product.id === item.product_id)
                        ?.name || "Item " + (index + 1);
                    const price = item.quote
                      ? " at " + money(item.quote.price_minor) + " per unit"
                      : "";
                    return (
                      name.replace(/[\r\n]/g, " ") +
                      " × " +
                      item.quantity +
                      price +
                      " · discount " +
                      money(item.discount_minor || 0)
                    );
                  });
                  const summary = [
                    "PROVISIONAL SALE",
                    "Waiting for server confirmation. No receipt or payment confirmation is available yet.",
                    new Date(row.created).toISOString(),
                    ...lines,
                    "Final stock, taxes and totals require sync.",
                  ].join("\n");
                  const link = document.createElement("a");
                  const url = URL.createObjectURL(
                    new Blob([summary], {
                      type: "text/plain;charset=utf-8",
                    }),
                  );
                  link.download = "provisional-sale.txt";
                  link.href = url;
                  link.click();
                  setTimeout(() => URL.revokeObjectURL(url), 30000);
                }}
              >
                Download provisional copy
              </button>
              <button
                onClick={async () => {
                  if (window.confirm("Discard this provisional sale?")) {
                    await removePending(row.id);
                    await refresh();
                  }
                }}
              >
                Discard
              </button>
            </div>
          ))}
        </section>
      )}
      {view === "Checkout" &&
        online &&
        !offlineRestored &&
        ["owner", "manager", "cashier"].includes(role) && (
          <Panel title="Offline checkout">
            <p>
              Save this store catalog on this device for 24 hours. Sales saved
              offline stay provisional until you reconnect.
            </p>
            <button
              disabled={catalogStore !== store || !products.length}
              onClick={enableOffline}
            >
              Enable offline checkout
            </button>
            <button onClick={disableOffline}>Remove offline catalog</button>
          </Panel>
        )}
      {view === "Checkout" &&
        kitchenEnabled &&
        online &&
        !offlineRestored &&
        store &&
        ["owner", "manager", "cashier"].includes(role) && (
          <Kitchen
            key={"Kitchen:" + tenant + store}
            store={store}
            tenant={tenant}
            sale={sale}
            hasCart={catalogStore === store && Object.keys(cart).length > 0}
          />
        )}
      {view === "Checkout" &&
        store &&
        online &&
        !offlineRestored &&
        ["owner", "manager", "cashier"].includes(role) && (
          <RegisterShifts
            key={"RegisterShifts:" + tenant + ":" + store}
            tenant={tenant}
            store={store}
            manager={role !== "cashier"}
          />
        )}
      {view === "Checkout" && (
        <div className="pos-layout">
          <Panel title="Choose your items">
            {store && catalogStore === store && (
              <CartDictation
                key={"CartDictation:" + tenant + ":" + store}
                products={products}
                cart={cart}
                update={setCart}
              />
            )}
            <label className="search-label">
              Search catalog
              <input
                id="catalog-search"
                aria-keyshortcuts="Alt+F"
                onKeyDown={(event) => {
                  if (event.key !== "Enter" || event.repeat || !search.trim())
                    return;
                  event.preventDefault();
                  const item = products.find(
                    (p) =>
                      p.barcode === search.trim() || p.sku === search.trim(),
                  );
                  if (!item || Number(item.stock) <= 0) {
                    setError("Scan an in-stock SKU or barcode.");
                    return;
                  }
                  setCart((previous) => ({
                    ...previous,
                    [item.id]: String(Number(previous[item.id] || 0) + 1),
                  }));
                  setSearch("");
                  setError("");
                }}
                placeholder="Product name or SKU"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </label>
            <p className="fine-print">
              Alt + F to search · Enter to add an exact SKU or barcode · Alt + Q
              for quantity
            </p>
            <div className="product-grid">
              {products
                .filter((row) =>
                  [
                    row.name,
                    row.sku,
                    row.variant_group,
                    row.variant,
                    row.barcode,
                  ]
                    .join(" ")
                    .toLowerCase()
                    .includes(search.toLowerCase()),
                )
                .map((row) => (
                  <button
                    className="product-card"
                    disabled={Number(row.stock) <= 0}
                    key={row.id}
                    onClick={() =>
                      setCart({
                        ...cart,
                        [row.id]: String(Number(cart[row.id] || 0) + 1),
                      })
                    }
                  >
                    <span className="product-letter" aria-hidden="true">
                      {row.name.slice(0, 1)}
                    </span>
                    <strong>{row.name}</strong>
                    <small>
                      {row.stock} {row.unit} available
                    </small>
                    <span>
                      {money(row.price_minor)}{" "}
                      <small>
                        {row.tax_inclusive ? "includes" : "+"}{" "}
                        {row.tax_bps / 100}% tax
                        {!!row.cess_bps &&
                          " + " + row.cess_bps / 100 + "% cess"}
                        {row.reverse_charge && " · Reverse charge"}
                      </small>
                    </span>
                  </button>
                ))}
            </div>
            {!products.length && (
              <Empty>Add a product and stock before checkout.</Empty>
            )}
          </Panel>
          <Panel title="Current sale">
            <label className="field">
              Customer · optional
              <select
                value={customer}
                onChange={(event) => {
                  setCustomer(event.target.value);
                  setCoupon("");
                }}
              >
                <option value="">Walk-in customer</option>
                {customers.map((row) => (
                  <option value={row.id} key={row.id}>
                    {row.name}
                  </option>
                ))}
              </select>
            </label>
            {customer && (
              <label className="field">
                Customer coupon · optional
                <input
                  value={coupon}
                  autoComplete="off"
                  maxLength={32}
                  onChange={(e) =>
                    setCoupon(e.target.value.trim().toLowerCase())
                  }
                />
                <small>
                  Online validation required. Full returns restore one use.
                </small>
              </label>
            )}
            {Object.keys(cart).length ? (
              <>
                <div className="cart-items">
                  {Object.entries(cart).map(([id, quantity]) => (
                    <div className="cart-item" key={id}>
                      <div>
                        <strong>
                          {products.find((row) => row.id === id)?.name}
                        </strong>
                        {totals?.lines
                          .filter((l) => l.product_id === id && l.batch)
                          .map((l) => (
                            <small key={l.product_id}>
                              Batch {l.batch} · expires {l.expires_on}
                            </small>
                          ))}
                        <small>
                          {money(
                            products.find((row) => row.id === id)
                              ?.price_minor || 0,
                          )}{" "}
                          each,{" "}
                          {products.find((row) => row.id === id)?.tax_inclusive
                            ? "including tax"
                            : "before tax"}
                        </small>
                        <details>
                          <summary>Device and warranty</summary>
                          <small>
                            Separate numbers with commas. Enter one serial and
                            up to two IMEIs per unit.
                          </small>
                          {(["serial", "imei", "months"] as const).map(
                            (field) => (
                              <label className="discount-field" key={field}>
                                {
                                  {
                                    serial: "Serial numbers",
                                    imei: "IMEI numbers",
                                    months: "Warranty months",
                                  }[field]
                                }
                                <input
                                  type={field === "months" ? "number" : "text"}
                                  autoComplete="off"
                                  min={field === "months" ? 1 : undefined}
                                  max={field === "months" ? 240 : undefined}
                                  value={devices[id]?.[field] || ""}
                                  onChange={(event) => {
                                    const value = event.target.value;
                                    setDevices((previous) => ({
                                      ...previous,
                                      [id]: { ...previous[id], [field]: value },
                                    }));
                                  }}
                                />
                              </label>
                            ),
                          )}
                        </details>
                        {canManage && (
                          <label className="discount-field">
                            Discount · INR
                            <input
                              aria-label={
                                "Discount for " +
                                products.find((p) => p.id === id)?.name
                              }
                              type="number"
                              min="0"
                              step="0.01"
                              inputMode="decimal"
                              value={discounts[id] || ""}
                              placeholder="0.00"
                              onChange={(e) =>
                                setDiscounts({
                                  ...discounts,
                                  [id]: e.target.value,
                                })
                              }
                            />
                          </label>
                        )}
                      </div>
                      <input
                        aria-keyshortcuts="Alt+Q"
                        aria-label={
                          "Quantity for " +
                          products.find((row) => row.id === id)?.name
                        }
                        type="number"
                        min="0.001"
                        step="0.001"
                        value={quantity}
                        onChange={(event) =>
                          setCart({ ...cart, [id]: event.target.value })
                        }
                      />
                      <button
                        aria-label="Remove item"
                        onClick={() => {
                          const copy = { ...cart };
                          delete copy[id];
                          const next = { ...discounts };
                          delete next[id];
                          setDiscounts(next);
                          const remaining = { ...devices };
                          delete remaining[id];
                          setDevices(remaining);
                          setCart(copy);
                        }}
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
                {totals ? (
                  <div
                    className="totals"
                    role="status"
                    aria-live="polite"
                    aria-atomic="true"
                  >
                    <div>
                      <span>Subtotal</span>
                      <span>{money(totals.subtotal_minor)}</span>
                    </div>
                    <div>
                      <span>GST</span>
                      <span>{money(totals.tax_minor)}</span>
                    </div>
                    <div className="total">
                      <strong>Total</strong>
                      <strong>{money(totals.total_minor)}</strong>
                    </div>
                  </div>
                ) : (
                  <p className="muted">
                    {online
                      ? "Checking totals…"
                      : provisionalTotal()
                        ? "Estimated " +
                          provisionalTotal() +
                          " · server totals will be confirmed on sync."
                        : "Server totals will be confirmed on sync."}
                  </p>
                )}
                <label className="field">
                  Payment
                  <select
                    value={practice ? "practice" : tender}
                    onChange={(e) => {
                      setPractice(e.target.value === "practice");
                      if (e.target.value !== "practice")
                        setTender(e.target.value as Sale["tender"]);
                    }}
                  >
                    <option value="cash">Cash received</option>
                    <option value="external_pending">
                      Unpaid · collect later
                    </option>
                    <option value="practice">Sandbox · practice only</option>
                  </select>
                </label>
                <label className="field">
                  Place of supply · state code
                  <select
                    value={supply}
                    onChange={(e) => setSupply(e.target.value)}
                  >
                    {states.map((code) => (
                      <option value={code} key={code}>
                        {code === "36" ? "36 · Telangana" : code}
                      </option>
                    ))}
                  </select>
                </label>
                <p className="fine-print">
                  {practice
                    ? "Practice checks prices and stock online. No money or inventory moves."
                    : "Confirm the state code. Offline sales stay provisional until accepted."}
                </p>
                <button
                  className="primary full"
                  disabled={
                    busy ||
                    !store ||
                    (practice && !online) ||
                    (online && (!totals || offlineRestored))
                  }
                  onClick={finishSale}
                >
                  {busy
                    ? "Saving…"
                    : practice
                      ? "Run practice checkout"
                      : online
                        ? tender === "cash"
                          ? "Record cash sale"
                          : "Issue unpaid invoice"
                        : "Save provisional sale"}{" "}
                  →
                </button>
              </>
            ) : (
              <Empty>Your basket is ready for its first item.</Empty>
            )}
            {lastReceipt && (
              <div className="receipt-ready">
                <strong>Receipt ready</strong>
                <img
                  alt="QR code for the new receipt"
                  src={"/api/v1/receipts/" + lastReceipt + "/qr"}
                />
                <a
                  className="button"
                  href={"/r/" + lastReceipt}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open customer receipt →
                </a>
                <button
                  type="button"
                  onClick={() => {
                    if (
                      !window.confirm(
                        "Share this private receipt with WhatsApp? Confirm the customer agreed and check the recipient before sending.",
                      )
                    )
                      return;
                    const url = new URL(
                      "/r/" + lastReceipt,
                      window.location.origin,
                    );
                    window.open(
                      "https://wa.me/?text=" +
                        encodeURIComponent("Your private receipt: " + url.href),
                      "_blank",
                      "noopener,noreferrer",
                    );
                  }}
                >
                  Share on WhatsApp
                </button>
              </div>
            )}
          </Panel>
        </div>
      )}
      {view === "Checkout" &&
        online &&
        !offlineRestored &&
        store &&
        ["owner", "manager", "cashier"].includes(role) && (
          <HeldSales
            key={"HeldSales:" + tenant + ":" + store}
            store={store}
            tenant={tenant}
            sale={
              totals &&
              !practice &&
              Object.keys(cart).length > 0 &&
              Object.keys(cart).every((id) => products.some((p) => p.id === id))
                ? sale()
                : null
            }
            busy={busy}
            setBusy={setBusy}
            onSaved={() => {
              setCart({});
              setDiscounts({});
              setDevices({});
              setCustomer("");
              setCoupon("");
              setLastReceipt("");
              setTender("cash");
              setSupply("");
            }}
            onIssue={(token) => {
              setLastReceipt(token);
              refresh().catch(tell);
            }}
          />
        )}
    </>
  );
}
