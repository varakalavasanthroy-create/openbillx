"use client";
import { useState } from "react";
import { api } from "./api";
import { Panel, Field, Form, value } from "./ui";
export type Defaults = {
  store_id: string;
  state_code?: string;
  revision: number;
  language: "en" | "te" | "hi" | "ta";
  paper: "58" | "80";
  footer: string;
  low_stock_alerts: boolean;
  default_tax_bps: number;
  price_includes_tax: boolean;
  messaging: string;
};
export function StoreDefaults({
  tenant,
  location,
  defaults,
  refresh,
}: {
  tenant: string;
  location: string;
  defaults?: Defaults;
  refresh: () => Promise<void>;
}) {
  const [notice, notify] = useState("");
  const d = defaults;
  return (
    <Panel
      title={"Store preferences · " + location}
      action={
        <button onClick={() => void refresh()}>Reload preferences</button>
      }
    >
      {notice && <p role="status">{notice}</p>}
      {d ? (
        <Form
          key={d.revision}
          onSubmit={async (form) => {
            const bps = Math.round(Number(value(form, "tax")) * 100);
            await api(
              "/stores/" + d.store_id + "/preferences",
              {
                method: "PUT",
                headers: { "Idempotency-Key": crypto.randomUUID() },
                body: JSON.stringify({
                  revision: d.revision,
                  language: value(form, "language"),
                  paper: value(form, "width"),
                  footer: value(form, "footer"),
                  low_stock_alerts: form.has("warnings"),
                  default_tax_bps: bps,
                  price_includes_tax: form.has("inclusive"),
                }),
              },
              tenant,
            );
            await refresh();
            notify("Store preferences saved. Issued receipts stay unchanged.");
          }}
        >
          <p>
            Receipt labels and print width apply to new web receipts. The footer
            is public. Keep private information out of it.
          </p>
          <div className="form-pair">
            <label className="field">
              Receipt language
              <select name="language" defaultValue={d.language}>
                <option value="en">English</option>
                <option value="te">తెలుగు</option>
                <option value="hi">हिन्दी</option>
                <option value="ta">தமிழ்</option>
              </select>
            </label>
            <label className="field">
              Receipt paper
              <select name="width" defaultValue={d.paper}>
                <option value="80">80 mm</option>
                <option value="58">58 mm</option>
              </select>
            </label>
          </div>
          <Field
            label="Receipt footer"
            name="footer"
            maxLength={64}
            required={false}
            defaultValue={d.footer}
          />
          <Field
            label="Default tax for new products · %"
            name="tax"
            type="number"
            min="0"
            max="100"
            step=".01"
            defaultValue={d.default_tax_bps / 100}
          />
          <label>
            <input
              type="checkbox"
              name="inclusive"
              defaultChecked={d.price_includes_tax}
            />{" "}
            New product prices include tax
          </label>
          <label>
            <input
              type="checkbox"
              name="warnings"
              defaultChecked={d.low_stock_alerts}
            />{" "}
            Show low-stock warnings to staff on Overview
          </label>
          <p>
            Messaging sandbox · {d.messaging}. No external notifications are
            sent. Confirm tax treatment before adding each product.
          </p>
          <button className="primary">Save store preferences</button>
        </Form>
      ) : (
        <p>
          Waiting for the store settings. Reload if the connection was
          interrupted.
        </p>
      )}
    </Panel>
  );
}
