import { Ask } from "../insights";
import { IssuedSales } from "../issued-sales";
import { DemandReview } from "../demand";
import { FinancialTools } from "../financial-tools";
import { Field, Panel, Empty, value } from "../ui";
import { money } from "../api";
import type { ActiveSession } from "../hooks/useSession";

type Props = {
  session: Pick<
    ActiveSession,
    | "profile"
    | "view"
    | "setView"
    | "tenant"
    | "store"
    | "products"
    | "invoices"
    | "setError"
    | "reportRange"
    | "setReportRange"
    | "summary"
    | "catalogStore"
    | "accounts"
    | "activeDefaults"
    | "role"
    | "canReport"
    | "refresh"
  >;
};

export function AccountingReportsTab({ session }: Props) {
  const {
    profile,
    view,
    setView,
    tenant,
    store,
    products,
    invoices,
    setError,
    reportRange,
    setReportRange,
    summary,
    catalogStore,
    accounts,
    activeDefaults,
    role,
    canReport,
    refresh,
  } = session;

  return (
    <>
      {view === "Overview" && (
        <>
          {role === "owner" && (
            <details className="report-options">
              <summary>First sale checklist</summary>
              <ol>
                <li>
                  <button
                    className="text-button"
                    onClick={() => setView("Settings")}
                  >
                    Seller profile, receipt design, devices and staff
                  </button>
                </li>
                <li>
                  <button
                    className="text-button"
                    onClick={() => setView("Products")}
                  >
                    Products, prices and tax rates
                  </button>
                </li>
                <li>
                  <button
                    className="text-button"
                    onClick={() => setView("Inventory")}
                  >
                    Suppliers, purchases and stock
                  </button>
                </li>
                <li>
                  <button
                    className="text-button"
                    onClick={() => setView("Checkout")}
                  >
                    Practise a sale with the sandbox tender
                  </button>
                </li>
                <li>
                  <button
                    className="text-button"
                    onClick={() => setView("Accounting")}
                  >
                    Review sales and ledger reports
                  </button>
                </li>
              </ol>
            </details>
          )}
          {activeDefaults?.low_stock_alerts &&
            catalogStore === store &&
            products.some((p) => Number(p.stock) < p.reorder_level) && (
              <p role="status" className="notice">
                Below reorder level ·{" "}
                {products
                  .filter((p) => Number(p.stock) < p.reorder_level)
                  .slice(0, 5)
                  .map((p) => p.name)
                  .join(", ")}
              </p>
            )}
          {canReport && (
            <details className="report-options">
              <summary>Filter sales by date or store</summary>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const data = new FormData(e.currentTarget);
                  const start = value(data, "start"),
                    end = value(data, "end");
                  if (start && end && end < start) {
                    setError("Start must be on or before end.");
                    return;
                  }
                  setReportRange({ start, end, local: data.has("local") });
                }}
              >
                <Field
                  label="Issued from"
                  name="start"
                  type="date"
                  defaultValue={reportRange.start}
                  required={false}
                />
                <Field
                  label="Issued through"
                  name="end"
                  type="date"
                  defaultValue={reportRange.end}
                  required={false}
                />
                <label>
                  <input
                    type="checkbox"
                    name="local"
                    defaultChecked={reportRange.local}
                  />{" "}
                  Current store only
                </label>
                <button className="button">Apply filters</button>
              </form>
              <small>
                Sales, invoice count and credits use the original issue date
                in India and include later returns. Recent sales and stock
                stay unfiltered.
              </small>
            </details>
          )}
          {(reportRange.start || reportRange.end || reportRange.local) && (
            <p role="status">
              {reportRange.local ? "Current store" : "All assigned stores"}{" "}
              · {reportRange.start || "First invoice"} to{" "}
              {reportRange.end || "today"}
            </p>
          )}
          <div className="metrics">
            {[
              [
                "Net sales",
                money(summary.net_sales_including_tax_minor),
                "Including tax, after refunds",
              ],
              [
                "Invoices",
                String(summary.invoice_count),
                "Issued in this period",
              ],
              [
                "Refunds",
                money(summary.refunds_minor),
                "Recorded credit notes",
              ],
              [
                "Low stock",
                String(
                  products.filter(
                    (row) => Number(row.stock) < row.reorder_level,
                  ).length,
                ),
                "Below reorder level here",
              ],
            ].map(([label, total, note]) => (
              <section className="metric" key={label}>
                <span>{label}</span>
                <strong>{total}</strong>
                <small>{note}</small>
              </section>
            ))}
          </div>
          {canReport && store && (
            <IssuedSales
              key={JSON.stringify([
                profile.user.id,
                tenant,
                reportRange,
                store,
              ])}
              tenant={tenant}
              range={reportRange}
              store={store}
            />
          )}
          <Ask key={tenant} tenant={tenant} />
          {store && ["owner", "manager"].includes(role) && (
            <DemandReview
              key={"DemandReview:" + tenant + store}
              tenant={tenant}
              store={store}
              products={products}
            />
          )}
          <div className="overview-grid">
            <Panel
              title="Recent sales"
              action={
                <button
                  className="text-button"
                  onClick={() => setView("Invoices")}
                >
                  View all →
                </button>
              }
            >
              {invoices.length ? (
                <div className="rows">
                  {invoices.slice(0, 6).map((row) => (
                    <div className="row" key={row.id}>
                      <span className="receipt-symbol" aria-hidden="true">
                        ▤
                      </span>
                      <div>
                        <strong>{row.number}</strong>
                        <small>
                          {new Date(row.created_at).toLocaleDateString(
                            "en-IN",
                          )}
                        </small>
                      </div>
                      <div className="right">
                        <strong>{money(row.total_minor)}</strong>
                        <small>
                          {row.refunded_minor
                            ? row.refunded_minor === row.total_minor
                              ? "Fully returned"
                              : "Partially returned"
                            : row.payment_status.replaceAll("_", " ")}
                        </small>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty>Your first sale will appear here.</Empty>
              )}
            </Panel>
            <section className="green-card">
              <p className="eyebrow">FROM COUNTER TO CUSTOMER</p>
              <h2>
                A receipt they
                <br />
                can keep.
              </h2>
              <p>
                Every checkout creates a private QR receipt. Customers can
                save it to their own wallet.
              </p>
              <button onClick={() => setView("Checkout")}>
                Open checkout <span aria-hidden="true">→</span>
              </button>
              <div className="green-art" aria-hidden="true">
                ▤
              </div>
            </section>
          </div>
          <Panel
            title="On your shelves"
            action={
              <button
                className="text-button"
                onClick={() => setView("Products")}
              >
                Manage products →
              </button>
            }
          >
            {products.length ? (
              <div className="shelf">
                {products.slice(0, 5).map((row) => (
                  <div key={row.id}>
                    <span className="product-letter" aria-hidden="true">
                      {row.name.slice(0, 1)}
                    </span>
                    <strong>{row.name}</strong>
                    <small>
                      {row.stock} {row.unit} in stock
                    </small>
                    <span>{money(row.price_minor)}</span>
                  </div>
                ))}
              </div>
            ) : (
              <Empty>
                Add products and opening stock to start selling.
              </Empty>
            )}
          </Panel>
        </>
      )}
      {view === "Accounting" && (
        <div className="stack">
          <Panel title="Trial balance · INR">
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Account</th>
                    <th>Debits</th>
                    <th>Credits</th>
                    <th>Balance</th>
                  </tr>
                </thead>
                <tbody>
                  {accounts.map((row) => (
                    <tr key={row.account}>
                      <td>{row.account.replaceAll("_", " ")}</td>
                      <td>{money(row.debit_minor)}</td>
                      <td>{money(row.credit_minor)}</td>
                      <td>{money(row.balance_minor)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!accounts.length && (
              <Empty>
                Checkout and refunds create balanced journal entries.
              </Empty>
            )}
            <p className="fine-print">
              Accrual records include cost of goods sold for costed
              products. Supplier invoices and statutory reports require
              further implementation and accounting review.
            </p>
          </Panel>
          {["owner", "accountant"].includes(role) && (
            <FinancialTools
              key={tenant}
              tenant={tenant}
              invoices={invoices}
              refresh={refresh}
            />
          )}
        </div>
      )}
    </>
  );
}
