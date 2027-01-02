"use client";

import { useEffect, useState } from "react";
import { api, money } from "./api";
import { Form, Field, Panel, paise, value } from "./ui";

type Reminder = {
  receipt_id: string;
  kind: string;
  deadline: string | null;
  days_before: number;
  merchant: string;
  status: string;
  timezone: string;
};
type Plan = {
  id: string | null;
  net_minor: number;
  issuer_tax_minor: number | null;
  recorded_minor: number;
  outstanding_minor: number | null;
  currency: string;
  needs_review: boolean;
  history: { participant: string; action: string; at: string }[];
  obligations: {
    participant: string;
    amount_minor: number;
    settled: boolean;
    tax_minor?: number | null;
    tip_minor?: number;
    tax_source?: "issuer" | "personal" | "unknown";
  }[];
};

export function ReminderFeed({ revision }: { revision: string }) {
  const [rows, setRows] = useState<Reminder[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    const c = new AbortController();
    const refresh = () =>
      api<Reminder[]>("/wallet/reminders", { signal: c.signal })
        .then((result) => {
          if (!c.signal.aborted) {
            setRows(result);
            setError("");
          }
        })
        .catch(() => {
          if (!c.signal.aborted) setError("Could not load reminders.");
        });
    refresh();
    window.addEventListener("wallet-reminder", refresh);
    window.addEventListener("focus", refresh);
    return () => {
      c.abort();
      window.removeEventListener("wallet-reminder", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, [revision]);
  return (
    <Panel title="Deadline reminders">
      {error && <p role="alert">{error}</p>}
      {!rows.length && (
        <p>
          Save a return or warranty date, then add a reminder on the receipt.
        </p>
      )}
      {rows.map((r) => (
        <article key={r.receipt_id + r.kind} className="stack">
          <strong>
            {r.merchant} · {r.kind} · {r.status.replace("_", " ")}
          </strong>
          <span>
            {r.deadline || "Date removed"} · {r.days_before} days ahead ·{" "}
            {r.timezone}
          </span>
          <Form
            onSubmit={async () => {
              await api("/wallet/" + r.receipt_id + "/reminders/" + r.kind, {
                method: "DELETE",
              });
              window.dispatchEvent(new Event("wallet-reminder"));
            }}
          >
            <button>Remove {r.kind} reminder</button>
          </Form>
        </article>
      ))}
    </Panel>
  );
}

export function WalletActions({
  id,
  currency,
  warranty,
  deadline,
}: {
  id: string;
  currency: string;
  warranty: boolean;
  deadline: boolean;
}) {
  const [plan, setPlan] = useState<Plan>();
  const [status, setStatus] = useState("");
  const base = "/wallet/" + id;
  const load = () =>
    api<Plan>(base + "/plan")
      .then(setPlan)
      .catch((e) => setStatus(e.message));
  return (
    <>
      {(warranty || deadline) && (
        <details>
          <summary>Add or update a reminder</summary>
          <p>
            Reminders appear in this wallet. Times follow this device’s time
            zone when saved.
          </p>
          <Form
            onSubmit={async (data) => {
              await api(base + "/reminders/" + value(data, "kind"), {
                method: "PUT",
                body: JSON.stringify({
                  days_before: Number(value(data, "days")),
                  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                }),
              });
              window.dispatchEvent(new Event("wallet-reminder"));
              setStatus("Reminder saved.");
            }}
          >
            <label className="field">
              Deadline
              <select name="kind">
                {deadline && <option value="return">Return</option>}
                {warranty && <option value="warranty">Warranty</option>}
              </select>
            </label>
            <Field
              name="days"
              type="number"
              label="Days before deadline"
              defaultValue={3}
              min={0}
              max={365}
            />
            <button>Save reminder</button>
          </Form>
        </details>
      )}
      <details
        onToggle={(e) => {
          if (e.currentTarget.open) load();
        }}
      >
        <summary>Split this expense</summary>
        <p>
          Record your own settlement history. No money moves and nobody receives
          a message.
        </p>
        {plan && (
          <>
            <strong>Net expense · {money(plan.net_minor, currency)}</strong>
            {plan.needs_review && (
              <p role="alert">
                A refund changed the amount. Reopen prior settlements before
                saving a new split.
              </p>
            )}
            {plan.id && (
              <>
                <p>
                  Recorded by you · {money(plan.recorded_minor, currency)}
                  {plan.outstanding_minor !== null &&
                    " · Outstanding " + money(plan.outstanding_minor, currency)}
                </p>
                <p className="muted">
                  Self-reported only. No payment has been verified.
                </p>
                {plan.obligations.map((o) => (
                  <Form
                    key={o.participant}
                    onSubmit={async () => {
                      setPlan(
                        await api<Plan>(base + "/plan/" + plan.id + "/events", {
                          method: "POST",
                          headers: { "Idempotency-Key": crypto.randomUUID() },
                          body: JSON.stringify({
                            participant: o.participant,
                            action: o.settled ? "reopened" : "settled",
                          }),
                        }),
                      );
                    }}
                  >
                    <p>
                      {o.participant} · {money(o.amount_minor, currency)}
                    </p>
                    {o.tax_minor != null && (
                      <p>
                        {o.tax_source === "issuer" ? "Issued" : "Personal"} tax
                        share · {money(o.tax_minor, currency)}
                      </p>
                    )}
                    {!!o.tip_minor && (
                      <p>Tip share · {money(o.tip_minor, currency)}</p>
                    )}
                    <button disabled={!o.settled && plan.needs_review}>
                      {o.settled ? "Reopen" : "Mark settled"} · {o.participant}
                    </button>
                  </Form>
                ))}
                {plan.history.length > 0 && (
                  <ol>
                    {plan.history.map((e, i) => (
                      <li key={i}>
                        {e.participant} {e.action} ·{" "}
                        {new Date(e.at).toLocaleString()}
                      </li>
                    ))}
                  </ol>
                )}
              </>
            )}
            {plan.net_minor > 0 && (!plan.id || plan.needs_review) && (
              <Form
                onSubmit={async (data) => {
                  const people = value(data, "names")
                    .split(",")
                    .map((name) => ({ name: name.trim() }));
                  const weights = value(data, "weights").trim();
                  const units = weights.split(",").map((v) => Number(v.trim()));
                  if (
                    weights &&
                    (units.length !== people.length ||
                      units.some((n) => !Number.isSafeInteger(n) || n <= 0))
                  )
                    throw new Error(
                      "Use one positive whole number per person.",
                    );
                  setPlan(
                    await api<Plan>(base + "/plan", {
                      method: "POST",
                      headers: { "Idempotency-Key": crypto.randomUUID() },
                      body: JSON.stringify({
                        expected_minor: plan.net_minor,
                        included_tax_minor:
                          plan.issuer_tax_minor ??
                          (value(data, "tax") ? paise(data, "tax") : null),
                        included_tip_minor: value(data, "tip")
                          ? paise(data, "tip")
                          : 0,
                        mode: weights ? "weights" : "equal",
                        people: weights
                          ? people.map((p, i) => ({ ...p, units: units[i] }))
                          : people,
                      }),
                    }),
                  );
                }}
              >
                <Field
                  name="names"
                  label="Participant names, separated by commas"
                  placeholder="Asha, Ravi"
                />
                <Field
                  name="weights"
                  label="Optional weights in the same order"
                  placeholder="1, 2"
                  required={false}
                />
                <p>
                  Leave weights blank for equal shares. A saved split stays
                  fixed until a refund changes the total.
                </p>
                <p>
                  Enter only tax and tips already included in the net amount.
                  Both are divided in proportion to each share.
                </p>
                {plan.issuer_tax_minor != null ? (
                  <p>
                    Tax from issuer · {money(plan.issuer_tax_minor, currency)}
                  </p>
                ) : (
                  <Field
                    name="tax"
                    label="Included tax (optional)"
                    type="number"
                    step="0.01"
                    min={0}
                    required={false}
                  />
                )}
                <Field
                  name="tip"
                  label="Included tip (optional)"
                  type="number"
                  step="0.01"
                  min={0}
                  required={false}
                />
                <button>Save split</button>
              </Form>
            )}
          </>
        )}
      </details>
      {status && <p role="status">{status}</p>}
    </>
  );
}
