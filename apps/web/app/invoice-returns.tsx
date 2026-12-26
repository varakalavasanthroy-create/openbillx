"use client";

import { useRef, useState } from "react";
import { api, Invoice, money } from "./api";
import { Field, Form, value } from "./ui";

type Line = {
  product_id: string;
  name: string;
  quantity: string;
  returned_quantity: string;
  remaining_quantity: string;
};
type ReturnStatus = {
  history: { id: string; amount_minor: number; settlement: string }[];
  lines: Line[];
  remaining_minor: number;
};

export function InvoiceReturns({
  invoice,
  tenant,
  onChanged,
}: {
  invoice: Invoice;
  tenant: string;
  onChanged: () => Promise<void>;
}) {
  const [status, setStatus] = useState<ReturnStatus | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const retry = useRef<{ body: string; key: string } | null>(null);

  async function refresh() {
    setStatus(
      await api<ReturnStatus>(`/invoices/${invoice.id}/returns`, {}, tenant),
    );
  }

  return (
    <details
      onToggle={(event) => {
        if (event.currentTarget.open)
          refresh().catch((reason) => setError(reason.message));
      }}
    >
      <summary>Returns and payouts</summary>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {status?.history.map((credit) => {
        const initiating = credit.settlement === "payable";
        const active = initiating || credit.settlement === "initiated";
        const labels: Record<string, string> = {
          payable: "Cash owed",
          initiated: "Awaiting cash handover",
          settled: "Cash paid",
          credited: "Credit applied",
          legacy_review: "Check prior payout records",
        };
        return (
          <div key={credit.id}>
            <p>
              {labels[credit.settlement]} · {money(credit.amount_minor)}
            </p>
            {active && (
              <Form
                key={credit.settlement}
                onSubmit={async (data) => {
                  await api(
                    "/refunds/" + credit.id + "/cash-payout",
                    {
                      method: "POST",
                      body: JSON.stringify({
                        state: initiating ? "initiated" : "settled",
                        amount_minor: credit.amount_minor,
                        reference: value(data, "reference"),
                      }),
                    },
                    tenant,
                  );
                  await Promise.all([refresh(), onChanged()]);
                  setNotice(
                    initiating
                      ? "Payout started. Confirm after handing over cash."
                      : "Cash payout recorded.",
                  );
                }}
              >
                <Field
                  label={
                    initiating ? "Till reference" : "Payout slip reference"
                  }
                  name="reference"
                  minLength={3}
                  maxLength={100}
                />
                {!initiating && (
                  <label>
                    <input required type="checkbox" /> I handed{" "}
                    {money(credit.amount_minor)} to the customer
                  </label>
                )}
                <button type="submit">
                  {initiating ? "Start cash payout" : "Confirm cash paid"}
                </button>
              </Form>
            )}
          </div>
        );
      })}
      {status && (
        <Form
          onSubmit={async (data) => {
            const lines = status.lines.flatMap((line) => {
              const quantity = value(data, line.product_id);
              return Number(quantity) > 0
                ? [{ product_id: line.product_id, quantity }]
                : [];
            });
            if (!lines.length)
              throw new Error("Enter at least one return quantity.");
            const body = JSON.stringify({
              reason: value(data, "reason"),
              lines,
              restock: value(data, "condition") === "sellable",
            });
            if (retry.current?.body !== body)
              retry.current = { body, key: crypto.randomUUID() };
            await api(
              `/invoices/${invoice.id}/refund`,
              {
                method: "POST",
                headers: { "Idempotency-Key": retry.current.key },
                body,
              },
              tenant,
            );
            retry.current = null;
            setNotice("Selected items returned.");
            await Promise.all([refresh(), onChanged()]);
          }}
        >
          <p>Remaining invoice value {money(status.remaining_minor)}</p>
          {status.lines.map((line) => (
            <Field
              key={line.product_id}
              label={`${line.name} · ${line.remaining_quantity} remaining`}
              name={line.product_id}
              type="number"
              min="0"
              max={line.remaining_quantity}
              step="0.001"
              required={false}
              disabled={Number(line.remaining_quantity) <= 0}
            />
          ))}
          <Field
            name="reason"
            label="Return reason"
            minLength={3}
            maxLength={500}
          />
          <label className="field">
            Stock disposition
            <select name="condition" required defaultValue="">
              <option value="">Choose disposition</option>
              <option value="sellable">Sellable · restore stock</option>
              <option value="damaged">Damaged · do not restore stock</option>
            </select>
          </label>
          <button
            type="submit"
            disabled={status.lines.every(
              (line) => Number(line.remaining_quantity) <= 0,
            )}
          >
            Record selected return
          </button>
        </Form>
      )}
    </details>
  );
}
