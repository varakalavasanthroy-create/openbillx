"use client";
import { use, useEffect, useState } from "react";
import { api, Invoice, money } from "../../api";
export default function Receipt({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = use(params);
  const [data, setData] = useState<{
      snapshot: Invoice["snapshot"];
      payment_status: string;
      refunded_minor: number;
    } | null>(null),
    [error, setError] = useState(""),
    [message, setMessage] = useState("");
  useEffect(() => {
    api<typeof data>("/receipts/" + token)
      .then(setData)
      .catch((reason) => setError(reason.message));
  }, [token]);
  return (
    <main className="public-receipt">
      <a className="wordmark" href="/">
        ◈ receipt grove
      </a>
      {error ? (
        <p role="alert" className="error">
          {error}
        </p>
      ) : data ? (
        <article className="receipt-paper">
          <p className="eyebrow">YOUR DIGITAL RECEIPT</p>
          <h1>{data.snapshot.merchant}</h1>
          <p>
            {data.snapshot.number}
            <br />
            {data.snapshot.issued_on}
          </p>
          <div className="receipt-lines">
            {data.snapshot.lines.map((line, index) => (
              <div key={index}>
                <span>
                  {line.quantity} × {line.name}
                </span>
                <strong>{money(line.total_minor)}</strong>
              </div>
            ))}
          </div>
          <div className="totals">
            <div>
              <span>Subtotal</span>
              <span>{money(data.snapshot.subtotal_minor)}</span>
            </div>
            <div>
              <span>GST</span>
              <span>{money(data.snapshot.tax_minor)}</span>
            </div>
            <div className="total">
              <strong>Total</strong>
              <strong>{money(data.snapshot.total_minor)}</strong>
            </div>
          </div>
          <p className="tag">
            {data.refunded_minor
              ? "Refund recorded"
              : data.payment_status.replaceAll("_", " ")}
          </p>
          <div className="stack">
            <button
              className="primary full"
              onClick={async () => {
                try {
                  await api("/wallet/claim", {
                    method: "POST",
                    body: JSON.stringify({ token }),
                  });
                  setMessage("Saved to your wallet.");
                } catch (reason) {
                  setMessage(
                    reason instanceof Error
                      ? reason.message
                      : "Please sign in first.",
                  );
                }
              }}
            >
              Save to my wallet →
            </button>
            <a
              className="button full"
              href={"/api/v1/receipts/" + token + "/pdf"}
            >
              Download PDF ↓
            </a>
            <a className="text-button" href="/">
              Open workspace or sign in
            </a>
          </div>
          {message && <p role="status">{message}</p>}
          <p className="fine-print">
            Keep this private link secure. The merchant can revoke or replace
            it.
          </p>
        </article>
      ) : (
        <p role="status">Opening receipt…</p>
      )}
    </main>
  );
}
