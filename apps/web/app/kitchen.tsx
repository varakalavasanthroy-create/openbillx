"use client";

import { useState, useRef } from "react";
import { api, money, type Sale } from "./api";
import { Form, Field, Panel, value } from "./ui";

type Ticket = {
  id: string;
  table: string;
  state: "open" | "preparing" | "ready";
  items: { sku: string; name: string; quantity: string; unit: string }[];
};
const next = { open: "preparing", preparing: "ready", ready: "served" };

export function Kitchen({
  tenant,
  store,
  sale,
  hasCart,
}: {
  tenant: string;
  store: string;
  sale: () => Sale;
  hasCart: boolean;
}) {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [open, setOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [preview, setPreview] = useState<{ id: string; shares: number[] }>();
  const prior = useRef({ payload: "", key: "" });
  async function refresh() {
    setTickets(
      await api<Ticket[]>(
        "/kitchen/tickets?store_id=" + encodeURIComponent(store),
        {},
        tenant,
      ),
    );
  }
  async function change(ticket: Ticket, state: string) {
    await api(
      "/kitchen/tickets/" + ticket.id + "/state?state=" + state,
      { method: "POST" },
      tenant,
    );
    setNotice("Table " + ticket.table + " marked " + state + ".");
    await refresh();
  }
  return (
    <Panel title="Kitchen">
      <details
        onToggle={(e) => {
          setOpen(e.currentTarget.open);
          if (e.currentTarget.open)
            refresh().catch((e) => setNotice(e.message));
        }}
      >
        <summary>Table tickets and split checks</summary>
        {open && (
          <div className="stack">
            <p>
              Tickets use the current cart. Sending one keeps your cart open.
              Confirm the sale separately to update stock and accounts.
            </p>
            <Form
              onSubmit={async (data) => {
                const { store_id, lines, place_of_supply } = sale();
                const payload = JSON.stringify({
                  table: value(data, "table"),
                  store_id,
                  lines,
                  place_of_supply,
                });
                if (payload !== prior.current.payload)
                  prior.current = { payload, key: crypto.randomUUID() };
                await api(
                  "/kitchen/tickets",
                  {
                    method: "POST",
                    body: payload,
                    headers: { "Idempotency-Key": prior.current.key },
                  },
                  tenant,
                );
                setNotice("Ticket sent. Review the cart before billing.");
                await refresh();
              }}
            >
              <Field label="Table name" name="table" maxLength={40} />
              <button disabled={!hasCart}>Send cart to kitchen</button>
            </Form>
            {notice && <p role="status">{notice}</p>}
            <button
              onClick={() => refresh().catch((e) => setNotice(e.message))}
            >
              Refresh tickets
            </button>
            {!tickets.length && <p>No active tickets for this store.</p>}
            {tickets.map((t) => (
              <article key={t.id} className="stack">
                <h3>
                  Table {t.table} · {t.state}
                </h3>
                <ul>
                  {t.items.map((i, index) => (
                    <li key={index}>
                      {i.quantity} {i.unit} × {i.name}
                    </li>
                  ))}
                </ul>
                <Form
                  onSubmit={async (data) => {
                    const result = await api<{ shares_minor: number[] }>(
                      "/kitchen/tickets/" +
                        t.id +
                        "/split?guests=" +
                        value(data, "guests"),
                      {},
                      tenant,
                    );
                    setPreview({ id: t.id, shares: result.shares_minor });
                  }}
                >
                  <Field
                    label="Guests"
                    name="guests"
                    type="number"
                    min={2}
                    max={30}
                    defaultValue={2}
                  />
                  <button>Preview guest shares</button>
                </Form>
                {preview?.id === t.id && (
                  <p>
                    Provisional shares ·{" "}
                    {preview.shares.map((v) => money(v)).join(" + ")}
                  </p>
                )}
                <Form
                  onSubmit={async () => {
                    await change(t, next[t.state]);
                    if (t.state === "ready") prior.current.payload = "";
                  }}
                >
                  <button className="primary">Mark {next[t.state]}</button>
                </Form>
                <Form
                  onSubmit={async () => {
                    if (window.confirm("Cancel this kitchen ticket?")) {
                      await change(t, "cancelled");
                      prior.current.payload = "";
                    }
                  }}
                >
                  <button>Cancel ticket</button>
                </Form>
              </article>
            ))}
          </div>
        )}
      </details>
    </Panel>
  );
}
