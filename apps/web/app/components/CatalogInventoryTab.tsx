import { LotFields, lotData } from "../lot-report";
import { AdjustmentReview, sendStockOrOfferRequest } from "../adjustments";
import { StoreOperations } from "../store-operations";
import { Form, Field, Panel, Empty, value, paise } from "../ui";
import { money } from "../api";
import type { ActiveSession } from "../hooks/useSession";

type Props = {
  session: Pick<
    ActiveSession,
    | "view"
    | "tenant"
    | "stores"
    | "store"
    | "products"
    | "setNotice"
    | "activeDefaults"
    | "role"
    | "canManage"
    | "refresh"
    | "mutate"
  >;
};

export function CatalogInventoryTab({ session }: Props) {
  const {
    view,
    tenant,
    stores,
    store,
    products,
    setNotice,
    activeDefaults,
    role,
    canManage,
    refresh,
    mutate,
  } = session;

  // An uncontrolled form must mount once with this store's tax defaults.
  if (
    view === "Products" &&
    ["owner", "manager", "inventory"].includes(role) &&
    !activeDefaults
  ) {
    return <p role="status">Loading store preferences…</p>;
  }

  return (
    <>
      {view === "Inventory" &&
        store &&
        ["owner", "manager", "inventory"].includes(role) && (
          <StoreOperations
            key={"StoreOperations:" + tenant + ":" + store}
            tenant={tenant}
            store={store}
            stores={stores}
            products={products}
            role={role}
            onChange={refresh}
          />
        )}
      {view === "Products" && (
        <div className="split-layout">
          <Panel title="Product catalog">
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Product</th>
                    <th>SKU</th>
                    <th>Price</th>
                    <th>GST</th>
                    <th>Stock</th>
                  </tr>
                </thead>
                <tbody>
                  {products.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <strong>{row.name}</strong>
                      </td>
                      <td>{row.sku}</td>
                      <td>{money(row.price_minor)}</td>
                      <td>
                        {row.tax_bps / 100}%{" "}
                        {row.tax_inclusive ? "included" : "extra"}
                        {!!row.cess_bps &&
                          " · Cess " + row.cess_bps / 100 + "%"}
                        {row.reverse_charge && " · Reverse charge"}
                      </td>
                      <td>
                        <span
                          className={
                            Number(row.stock) < row.reorder_level
                              ? "low-stock"
                              : ""
                          }
                        >
                          {row.stock}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!products.length && (
              <Empty>Your product catalog starts here.</Empty>
            )}
          </Panel>
          {["owner", "manager", "inventory"].includes(role) && (
            <div className="stack">
              <Panel key={store} title="Add a product">
                <Form
                  onSubmit={async (data) => {
                    await mutate("/products", {
                      name: value(data, "name"),
                      sku: value(data, "sku"),
                      price_minor: paise(data, "price"),
                      track_cost: data.has("track_cost"),
                      tax_inclusive: data.has("tax_inclusive"),
                      cess_bps: Math.round(Number(value(data, "cess")) * 100),
                      reverse_charge: data.has("reverse_charge"),
                      tax_bps: Math.round(Number(value(data, "tax")) * 100),
                      unit: value(data, "unit"),
                      category: value(data, "category"),
                      variant_group: value(data, "variant_group"),
                      variant: value(data, "variant"),
                      barcode: value(data, "barcode") || null,
                      pack_unit: value(data, "pack_unit"),
                      pack_size: value(data, "pack_size") || "1",
                      batch_tracking: data.has("batch_tracking"),
                    });
                    await refresh();
                    setNotice("Product added. Add opening stock below.");
                  }}
                >
                  <Field label="Product name" name="name" />
                  <Field label="SKU or barcode" name="sku" />
                  <div className="form-pair">
                    <Field
                      label="Unit price · INR"
                      name="price"
                      type="number"
                      min="0"
                      step="0.01"
                    />
                    <Field
                      label="GST rate · %"
                      name="tax"
                      type="number"
                      min="0"
                      max="100"
                      step="0.01"
                      defaultValue={
                        (activeDefaults?.default_tax_bps ?? 0) / 100
                      }
                    />
                  </div>
                  <label>
                    <input
                      type="checkbox"
                      name="tax_inclusive"
                      defaultChecked={
                        activeDefaults?.price_includes_tax ?? false
                      }
                    />{" "}
                    Price includes GST
                  </label>
                  <details>
                    <summary>Cess and reverse charge</summary>
                    <Field
                      label="Cess · %"
                      type="number"
                      name="cess"
                      min="0"
                      max="100"
                      step="0.01"
                      defaultValue="0"
                    />
                    <label>
                      <input type="checkbox" name="reverse_charge" /> Buyer
                      accounts for tax under reverse charge
                    </label>
                  </details>
                  <Field label="Unit" name="unit" defaultValue="unit" />
                  <details className="batch-input">
                    <summary>Variants, packs and expiry</summary>
                    <Field
                      label="Inventory category"
                      name="category"
                      required={false}
                    />
                    <Field
                      label="Alternate barcode"
                      name="barcode"
                      maxLength={64}
                      required={false}
                    />
                    <div className="form-pair">
                      <Field
                        label="Variant group"
                        name="variant_group"
                        required={false}
                      />
                      <Field
                        label="Variant option"
                        name="variant"
                        required={false}
                      />
                    </div>
                    <div className="form-pair">
                      <Field
                        label="Pack unit"
                        name="pack_unit"
                        required={false}
                      />
                      <Field
                        label="Base units per pack"
                        name="pack_size"
                        type="number"
                        step=".001"
                        min=".001"
                        required={false}
                      />
                    </div>
                    <label>
                      <input type="checkbox" name="batch_tracking" /> Track
                      batches and expiry dates
                    </label>
                    <p>
                      Enter prices and costs per base unit. Each sale uses the
                      earliest unexpired batch with enough units.
                    </p>
                  </details>
                  <label>
                    <input name="track_cost" type="checkbox" /> Track average
                    cost per store
                  </label>
                  <p className="fine-print">
                    Choose at creation. Costed products require a cost for
                    opening stock and purchases.
                  </p>
                  <button className="primary full">Add product</button>
                </Form>
              </Panel>
              <Panel title="Adjust stock">
                <Form
                  onSubmit={async (data) => {
                    await sendStockOrOfferRequest(
                      tenant,
                      canManage
                        ? "/inventory/adjust"
                        : "/inventory/adjustments",
                      {
                        ...lotData(data),
                        input_unit: value(data, "input_unit") || null,
                        store_id: store,
                        product_id: value(data, "product"),
                        quantity: value(data, "quantity"),
                        ...(value(data, "unit_cost")
                          ? { unit_cost_minor: paise(data, "unit_cost") }
                          : {}),
                        reason: value(data, "reason"),
                      },
                    );
                    await refresh();
                    setNotice(
                      canManage
                        ? "Stock adjustment recorded."
                        : "Sent for manager approval.",
                    );
                  }}
                >
                  <label className="field">
                    Product
                    <select aria-label="Product" name="product" required>
                      <option value="">Choose product</option>
                      {products.map((row) => (
                        <option key={row.id} value={row.id}>
                          {row.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <Field
                    label="Quantity change · use minus to reduce"
                    name="quantity"
                    type="number"
                    step="0.001"
                  />
                  <Field
                    label="Unit cost · INR for costed additions"
                    name="unit_cost"
                    type="number"
                    min="0"
                    step="0.01"
                    required={false}
                  />
                  <Field
                    label="Pack unit · leave blank for base units"
                    name="input_unit"
                    required={false}
                  />
                  <LotFields />
                  <Field label="Reason" name="reason" minLength={3} />
                  <button className="button full">
                    {canManage ? "Record adjustment" : "Request adjustment"}
                  </button>
                </Form>
              </Panel>
              {canManage && (
                <AdjustmentReview
                  key={"AdjustmentReview:" + tenant + ":" + store}
                  tenant={tenant}
                  store={store}
                  refresh={refresh}
                />
              )}
            </div>
          )}
        </div>
      )}
    </>
  );
}
