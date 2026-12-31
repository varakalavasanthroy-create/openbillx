import { Books } from "./books";
import { useState } from "react";
import { api, Invoice, money } from "./api";
import { Form, Field, value, paise, Panel } from "./ui";

type Correction = {
  id: string;
  number: string;
  buyer_gstin: string;
  status: string;
};

export function FinancialTools({
  tenant,
  invoices,
  refresh,
}: {
  tenant: string;
  invoices: Invoice[];
  refresh: () => Promise<void>;
}) {
  const [notice, setNotice] = useState("");
  const [requests, setRequests] = useState<Correction[] | null>(null);
  const [kind, setKind] = useState("collection");
  const eligible = invoices.filter(
    (row) => row.snapshot.tender === "external_pending",
  );
  async function reviews() {
    setRequests(await api<Correction[]>("/corrections", {}, tenant));
  }
  return (
    <>
      <Books tenant={tenant} />
      <div className="split-layout">
        <Panel title="Bank entries">
          <p>
            Record a confirmed transfer against an unpaid invoice. No money
            moves through OpenBillX.
          </p>
          {eligible.length ? (
            <Form
              onSubmit={async (data) => {
                const reference = value(data, "ref");
                const result = await api<{
                  net_minor: number;
                  replayed: boolean;
                }>(
                  "/accounting/bank-entries",
                  {
                    method: "POST",
                    headers: { "Idempotency-Key": "manual-bank-" + reference },
                    body: JSON.stringify({
                      invoice_id: value(data, "invoice"),
                      kind,
                      amount_minor: paise(data, "amount"),
                      fee_minor: value(data, "fee") ? paise(data, "fee") : 0,
                      reference,
                      currency: "INR",
                      confirmed: data.has("confirmed"),
                    }),
                  },
                  tenant,
                );
                setNotice(
                  (result.replayed ? "Already recorded · " : "Recorded · ") +
                    money(result.net_minor),
                );
                setKind("collection");
                await refresh();
              }}
            >
              <label className="field">
                Invoice
                <select name="invoice" required>
                  {eligible.map((inv) => (
                    <option key={inv.id} value={inv.id}>
                      {inv.number} · {inv.payment_status.replaceAll("_", " ")} ·{" "}
                      {money(inv.total_minor - inv.refunded_minor)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Transfer type
                <select value={kind} onChange={(e) => setKind(e.target.value)}>
                  <option value="collection">Collection</option>
                  <option value="refund">Bank refund</option>
                  <option value="chargeback">Bank chargeback</option>
                </select>
              </label>
              <Field
                label="Bank reference"
                name="ref"
                maxLength={80}
                minLength={3}
              />
              <Field
                label="Gross amount · INR"
                name="amount"
                type="number"
                min="0.01"
                step="0.01"
              />
              {kind === "collection" && (
                <Field
                  label="Processing fee · INR"
                  name="fee"
                  type="number"
                  min="0"
                  step="0.01"
                  defaultValue="0"
                />
              )}
              <label>
                <input type="checkbox" name="confirmed" required /> I verified
                the transfer on the bank statement.
              </label>
              <button className="primary full">Record transfer</button>
            </Form>
          ) : (
            <p className="fine-print">
              No receivable invoices in the latest 100 sales.
            </p>
          )}
          {notice && <p role="status">{notice}</p>}
        </Panel>
        <div className="stack">
          <Panel title="Check a statement entry">
            <StatementCheck tenant={tenant} />
          </Panel>
          <Panel title="GSTIN requests">
            <p>
              Send a buyer request for tax review or reject it. The original
              invoice stays unchanged.
            </p>
            <Form onSubmit={reviews}>
              <button className="button">Load review queue</button>
            </Form>
            {requests?.length === 0 && <p>No requests.</p>}
            {requests?.map((row) => (
              <div key={row.id}>
                <p>
                  {row.number} · {row.buyer_gstin}
                </p>
                {row.status === "merchant_review_required" ? (
                  <Form
                    onSubmit={async (data) => {
                      await api(
                        "/corrections/" +
                          row.id +
                          "/review?decision=" +
                          value(data, "decision"),
                        { method: "POST" },
                        tenant,
                      );
                      await reviews();
                    }}
                  >
                    <label className="field">
                      Action
                      <select name="decision">
                        <option value="pending_tax_review">
                          Flag for tax review
                        </option>
                        <option value="rejected">Reject</option>
                      </select>
                    </label>
                    <button className="button">Record decision</button>
                  </Form>
                ) : (
                  <small>{row.status.replaceAll("_", " ")}</small>
                )}
              </div>
            ))}
          </Panel>
        </div>
      </div>
    </>
  );
}

function StatementCheck({ tenant }: { tenant: string }) {
  const [message, setMessage] = useState("");
  return (
    <>
      <Form
        onSubmit={async (data) => {
          const reference = value(data, "ref");
          const result = await api<{
            rows: { state: string; expected_net_minor: number | null }[];
          }>(
            "/accounting/reconcile",
            {
              method: "POST",
              body: JSON.stringify({
                lines: [
                  {
                    reference,
                    net_minor:
                      paise(data, "net") * (data.has("refund") ? -1 : 1),
                    currency: "INR",
                  },
                ],
              }),
            },
            tenant,
          );
          const line = result.rows[0];
          setMessage(
            reference +
              " · " +
              line.state +
              (line.expected_net_minor === null
                ? ""
                : " · Expected " + money(line.expected_net_minor)),
          );
        }}
      >
        <Field
          label="Statement reference"
          name="ref"
          minLength={3}
          maxLength={80}
        />
        <Field
          label="Net amount · INR"
          name="net"
          type="number"
          min="0"
          step="0.01"
        />
        <label>
          <input name="refund" type="checkbox" /> Outgoing bank refund
        </label>
        <button className="button">Compare without posting</button>
      </Form>
      {message && <p role="status">{message}</p>}
    </>
  );
}
