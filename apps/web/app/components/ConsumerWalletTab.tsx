import { useState } from "react";
import { Rewards } from "../engagement";
import { PurchaseCare, RenewalPanel } from "../wallet-care";
import { DocumentTools } from "../document-tools";
import { ExpenseReport, ReceiptExpenses, WalletGroups } from "../expenses";
import { WalletFilters } from "../wallet-filters";
import { WalletActions, ReminderFeed } from "../wallet-actions";
import { Form, Field, Panel, Empty, value, paise } from "../ui";
import { api, money } from "../api";
import type { ActiveSession } from "../hooks/useSession";

type Props = {
  session: Pick<
    ActiveSession,
    | "profile"
    | "view"
    | "wallet"
    | "budgets"
    | "setNotice"
    | "walletQuery"
    | "setWalletQuery"
    | "filters"
    | "setFilters"
    | "receiptPage"
    | "setReceiptPage"
    | "moreReceipts"
    | "tell"
    | "refresh"
  >;
};

export function ConsumerWalletTab({ session }: Props) {
  const {
    profile,
    view,
    wallet,
    budgets,
    setNotice,
    walletQuery,
    setWalletQuery,
    filters,
    setFilters,
    receiptPage,
    setReceiptPage,
    moreReceipts,
    tell,
    refresh,
  } = session;

  return (
    <>
      {view === "My wallet" && (
        <div className="split-layout">
          <Panel
            title="Saved receipts"
            action={
              <span className="muted" role="status">
                {wallet.length} on page {receiptPage + 1}
              </span>
            }
          >
            <label className="field">
              Search your receipts
              <input
                type="search"
                value={walletQuery}
                placeholder="Merchant, item, SKU, date or notes"
                maxLength={200}
                onChange={(e) => {
                  setReceiptPage(0);
                  setWalletQuery(e.target.value);
                }}
              />
            </label>
            <WalletFilters
              query={filters}
              onApply={(next) => {
                setReceiptPage(0);
                setFilters(next);
              }}
            />
            <div className="wallet-grid">
              {wallet.map((row) => (
                <article className="wallet-card" key={row.id}>
                  <div>
                    <span className="receipt-symbol" aria-hidden="true">
                      ▤
                    </span>
                    <span className="tag">
                      {row.provenance === "issuer"
                        ? "Merchant issued"
                        : row.provenance === "reviewed_scan"
                          ? "Reviewed scan"
                          : "Personal entry"}
                    </span>
                  </div>
                  <h3>{row.merchant}</h3>
                  <a
                    className="text-button"
                    href={"/api/v1/wallet/" + row.id + "/portable"}
                    download
                  >
                    Download JSON with private notes
                  </a>
                  <p>
                    {row.purchased_on} · {row.category}
                  </p>
                  <strong>{money(row.amount_minor, row.currency)}</strong>
                  <PurchaseCare row={row} />
                  {!!row.warranty_items?.length && (
                    <details>
                      <summary>Devices and warranties</summary>
                      {row.warranty_items.map((item) => (
                        <div key={item.product_id}>
                          <strong>{item.name}</strong>
                          {item.serial_numbers?.map((code) => (
                            <p key={"serial-" + code}>Serial {code}</p>
                          ))}
                          {item.imei_numbers?.map((code) => (
                            <p key={"imei-" + code}>IMEI {code}</p>
                          ))}
                          {item.warranty_until && (
                            <p>Through {item.warranty_until}</p>
                          )}
                        </div>
                      ))}
                    </details>
                  )}
                  {row.warranty_until && (
                    <p className="warranty">
                      Warranty recorded through {row.warranty_until}
                    </p>
                  )}
                  {row.notes && <p>{row.notes}</p>}
                  {row.return_until && <p>Return by {row.return_until}</p>}
                  <details>
                    <summary>Edit dates and notes</summary>
                    <Form
                      key={JSON.stringify(row)}
                      onSubmit={async (data) => {
                        await api("/wallet/" + row.id, {
                          method: "PATCH",
                          body: JSON.stringify({
                            warranty_until: value(data, "warranty") || null,
                            return_until: value(data, "deadline") || null,
                            category: value(data, "category"),
                            notes: value(data, "notes"),
                          }),
                        });
                        await refresh();
                      }}
                    >
                      <Field
                        label="Return by"
                        name="deadline"
                        type="date"
                        required={false}
                        defaultValue={row.return_until || ""}
                      />
                      <Field
                        label="Warranty through"
                        name="warranty"
                        type="date"
                        required={false}
                        defaultValue={row.warranty_until || ""}
                      />
                      <Field
                        label="Expense category"
                        name="category"
                        maxLength={60}
                        defaultValue={row.category}
                      />
                      <label className="field">
                        Receipt notes
                        <textarea
                          name="notes"
                          maxLength={2000}
                          defaultValue={row.notes}
                        />
                      </label>
                      <button type="submit">Save receipt details</button>
                    </Form>
                  </details>
                  <ReceiptExpenses id={row.id} />
                  <WalletActions
                    id={row.id}
                    currency={row.currency}
                    warranty={!!row.warranty_until}
                    deadline={!!row.return_until}
                  />
                </article>
              ))}
            </div>
            {!wallet.length && (
              <Empty>
                {walletQuery || filters
                  ? "No matching receipts. Try changing the filters."
                  : "Claim a QR receipt or add a purchase to keep it here."}
              </Empty>
            )}
            {(receiptPage > 0 || moreReceipts) && (
              <nav aria-label="Receipt pages" className="receipt-pager">
                <button
                  className="secondary"
                  disabled={!receiptPage}
                  onClick={() => setReceiptPage((n) => Math.max(0, n - 1))}
                >
                  Previous receipts
                </button>
                <button
                  disabled={!moreReceipts}
                  onClick={() => setReceiptPage((n) => n + 1)}
                >
                  Next receipts
                </button>
              </nav>
            )}
          </Panel>
          <div className="stack">
            <Rewards key={"rewards-" + profile.user.id} />
            <RenewalPanel key={"renewals-" + profile.user.id} />
            <ReminderFeed
              key={profile.user.id}
              revision={JSON.stringify(
                wallet.map((r) => [r.id, r.return_until, r.warranty_until]),
              )}
            />
            <Panel title="Add a purchase">
              <Form
                onSubmit={async (data) => {
                  const purchase = {
                    merchant: value(data, "merchant"),
                    purchased_on: value(data, "date"),
                    amount_minor: paise(data, "amount"),
                    currency: value(data, "currency"),
                  };
                  const suggestion = await api<{
                    duplicates: string[];
                    basis: string;
                    category: string;
                    truncated: boolean;
                  }>("/wallet/suggestions", {
                    method: "POST",
                    body: JSON.stringify(purchase),
                  });
                  if (
                    (suggestion.duplicates.length || suggestion.truncated) &&
                    !window.confirm(
                      suggestion.duplicates.length
                        ? "This merchant, date and amount match another purchase in your wallet. Save a separate purchase?"
                        : "Could not check every matching purchase. Save anyway?",
                    )
                  )
                    throw new Error(
                      "No purchase was added. You can review your entries above.",
                    );
                  let category = value(data, "category").trim();
                  if (!category && suggestion.basis === "saved_rule")
                    category = suggestion.category;
                  if (
                    !category &&
                    suggestion.category !== "Other" &&
                    window.confirm(
                      "Use the suggested category “" +
                        suggestion.category +
                        "”? Cancel to use Other.",
                    )
                  )
                    category = suggestion.category;
                  else if (!category && suggestion.category !== "Other")
                    category = "Other";
                  await api("/wallet", {
                    method: "POST",
                    body: JSON.stringify({
                      ...purchase,
                      ...(category ? { category } : {}),
                      notes: value(data, "notes"),
                    }),
                  });
                  await refresh();
                }}
              >
                <Field label="Merchant" name="merchant" />
                <label className="field">
                  Purchase currency
                  <select name="currency" defaultValue="INR">
                    {["INR", "USD", "EUR", "GBP", "AUD", "CAD"].map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </label>
                <Field label="Purchase date" name="date" type="date" />
                <Field
                  label="Total · two decimal places"
                  name="amount"
                  type="number"
                  min="0"
                  step="0.01"
                />
                <Field
                  label="Category · leave blank for rules"
                  name="category"
                  required={false}
                />
                <Field label="Notes · optional" name="notes" required={false} />
                <button className="primary full">Save purchase</button>
              </Form>
            </Panel>
            <Panel title="Scan a receipt">
              <Form
                onSubmit={async (data) => {
                  await api("/documents", { method: "POST", body: data });
                  setNotice(
                    "Queued for OCR. Refresh the job list and review the result before saving.",
                  );
                }}
              >
                <Field
                  label="Receipt · JPEG, PNG or one PDF page up to 5 MB"
                  name="file"
                  type="file"
                  accept="image/jpeg,image/png,application/pdf"
                />
                <button className="button full">Upload for review</button>
              </Form>
              <DocumentReview onError={tell} onSaved={refresh} />
            </Panel>
          </div>
        </div>
      )}
      {view === "Budgets" && (
        <div className="split-layout">
          <div className="stack">
            <Panel title="Monthly plans">
              {budgets.map((row) => (
                <div className="budget" key={row.id}>
                  <div>
                    <strong>{row.category}</strong>
                    <span>{row.month}</span>
                  </div>
                  <p>
                    {money(row.spent_minor, row.currency)} of{" "}
                    {money(row.limit_minor, row.currency)}
                  </p>
                  <progress
                    aria-label={row.category + " budget used"}
                    value={row.spent_minor}
                    max={row.limit_minor || 1}
                  />
                </div>
              ))}
              {!budgets.length && (
                <Empty>
                  Set a budget for a category to follow your spending.
                </Empty>
              )}
            </Panel>
            <WalletGroups key={profile.user.id} />
          </div>
          <div className="stack">
            <Panel title="Set a budget">
              <Form
                onSubmit={async (data) => {
                  await api("/budgets", {
                    method: "POST",
                    body: JSON.stringify({
                      month: value(data, "month"),
                      category: value(data, "category"),
                      limit_minor: paise(data, "amount"),
                      currency: value(data, "currency"),
                    }),
                  });
                  await refresh();
                }}
              >
                <label className="field">
                  Budget currency
                  <select name="currency" defaultValue="INR">
                    {["INR", "USD", "EUR", "GBP", "AUD", "CAD"].map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </label>
                <Field label="Month" name="month" type="month" />
                <Field
                  label="Category · match your receipt category"
                  name="category"
                />
                <Field
                  label="Monthly limit"
                  name="amount"
                  type="number"
                  min="0"
                  step="0.01"
                />
                <button className="primary full">Save budget</button>
              </Form>
            </Panel>
            <ExpenseReport key={profile.user.id} />
          </div>
        </div>
      )}
    </>
  );
}

function DocumentReview({
  onError,
  onSaved,
}: {
  onError: (reason: unknown) => void;
  onSaved: () => Promise<void>;
}) {
  const [documents, setDocuments] = useState<
    {
      id: string;
      state: string;
      result: {
        text?: string;
        attempts?: number;
        error?: string;
        suggested_warranty_until?: string | null;
        suggested_serial_numbers?: string[];
        suggested_imei_numbers?: string[];
        evidence?: { merchant?: { value?: string | null } };
        suggested_total_minor?: number | null;
        suggested_purchased_on?: string | null;
        suggested_items?: {
          name: string;
          quantity: number;
          total_minor: number;
        }[];
        warnings?: string[];
      };
    }[]
  >([]);
  async function load() {
    try {
      setDocuments(await api("/documents"));
    } catch (error) {
      onError(error);
    }
  }
  return (
    <div>
      <button className="text-button" onClick={load}>
        Refresh OCR jobs ↻
      </button>
      {documents.map((row) => (
        <div className="ocr-result" key={row.id}>
          <strong>{row.state.replaceAll("_", " ")}</strong>
          {(row.state === "failed" || row.state === "dead_letter") && (
            <>
              <p role="alert">{row.result.error || "Scan failed."}</p>
              {row.state === "failed" && (row.result.attempts ?? 1) < 3 ? (
                <Form
                  onSubmit={async () => {
                    await api("/documents/" + row.id + "/retry", {
                      method: "POST",
                      body: JSON.stringify({
                        attempts: row.result.attempts ?? 1,
                      }),
                    });
                    await load();
                  }}
                >
                  <button>Retry saved scan</button>
                </Form>
              ) : (
                <p>
                  Three attempts failed. Upload a clearer image or enter this
                  receipt manually.
                </p>
              )}
            </>
          )}
          <DocumentTools id={row.id} state={row.state} onChange={load} />
          {row.result.warnings?.some(
            (w) =>
              w.includes("mismatch") ||
              w.includes("inconsistent") ||
              w.includes("check_inclusive"),
          ) && (
            <p role="alert">
              The line amounts, tax or total may disagree. Compare the preview
              before saving.
            </p>
          )}
          {row.result.text && (
            <details>
              <summary>Extracted text · review required</summary>
              <pre>{row.result.text}</pre>
            </details>
          )}
          {row.result.suggested_total_minor != null && (
            <p>
              Suggested total in minor units ·{" "}
              {row.result.suggested_total_minor}
            </p>
          )}
          {row.result.suggested_purchased_on && (
            <p>Suggested date {row.result.suggested_purchased_on}</p>
          )}
          {(row.result.suggested_items?.length ?? 0) > 0 && (
            <details>
              <summary>Suggested items</summary>
              <ul>
                {row.result.suggested_items?.map((item, i) => (
                  <li key={i}>
                    {item.quantity} × {item.name} · {item.total_minor} minor
                    units
                  </li>
                ))}
              </ul>
            </details>
          )}
          {row.result.warnings?.includes("line_arithmetic_mismatch") && (
            <p>One or more lines did not add up. Check the original.</p>
          )}
          {row.result.suggested_serial_numbers?.map((serial) => (
            <p key={"scan-serial-" + serial}>Suggested serial {serial}</p>
          ))}
          {row.result.suggested_imei_numbers?.map((imei) => (
            <p key={"scan-imei-" + imei}>Suggested IMEI {imei}</p>
          ))}
          {row.state === "review_required" && (
            <Form
              onSubmit={async (data) => {
                await api("/documents/" + row.id + "/review", {
                  method: "POST",
                  body: JSON.stringify({
                    merchant: value(data, "merchant"),
                    purchased_on: value(data, "date"),
                    amount_minor: paise(data, "amount"),
                    currency: value(data, "currency").toUpperCase(),
                    category: value(data, "category"),
                    warranty_until: value(data, "warranty") || null,
                    confirmed: data.has("confirmed"),
                  }),
                });
                await load();
                await onSaved();
              }}
            >
              <Field
                label="Scanned merchant"
                name="merchant"
                defaultValue={row.result.evidence?.merchant?.value ?? ""}
              />
              <Field
                label="Date on receipt"
                type="date"
                name="date"
                defaultValue={row.result.suggested_purchased_on ?? ""}
              />
              <Field
                label="Reviewed warranty through"
                type="date"
                name="warranty"
                required={false}
                defaultValue={row.result.suggested_warranty_until ?? ""}
              />
              <Field
                label="Reviewed currency"
                name="currency"
                minLength={3}
                maxLength={3}
                pattern="[a-zA-Z]{3}"
                placeholder="INR"
              />
              <Field
                label="Reviewed total"
                type="number"
                name="amount"
                min="0"
                step="0.01"
                defaultValue={
                  row.result.suggested_total_minor == null
                    ? ""
                    : (row.result.suggested_total_minor / 100).toFixed(2)
                }
                placeholder="Enter the printed total"
              />
              <Field
                label="Expense category"
                name="category"
                defaultValue="Other"
              />
              <label>
                <input name="confirmed" type="checkbox" required /> I checked
                these details against the receipt.
              </label>
              <button className="primary full">Save reviewed receipt</button>
            </Form>
          )}
          {row.state === "imported" && (
            <p role="status">Saved to your wallet.</p>
          )}
        </div>
      ))}
    </div>
  );
}
