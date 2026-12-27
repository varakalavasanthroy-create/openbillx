"use client";
import { useEffect, useRef, useState } from "react";
import { api, money, type Wallet } from "./api";
import { Field, Form, Panel, paise, value } from "./ui";

type Item = { name: string; amount_minor: number };
type Personal = {
  revision: number;
  tags: string[];
  items: Item[];
  proofs: string[];
  returned_on: string | null;
  immutable_items: boolean;
};
type Proof = { id: string; state: string; created_at: string; mime: string };
type Settings = {
  days_before: number;
  timezone: string;
  snooze_until: string | null;
};
type Base = {
  confirmed: boolean;
  reminder: Settings | null;
  cancelled?: boolean;
};
type Warranty = Base & {
  kind: "warranty";
  receipt_id: string;
  line: number;
  item: string;
  merchant: string;
  end: string;
  duration_days: number;
  serial: string;
  source: string;
  confidence: string;
  claim: string;
  contact: string;
  proof_id: string | null;
};
type Subscription = Base & {
  kind: "subscription";
  merchant: string;
  amount_minor: number;
  currency: string;
  renewal: string;
  recurrence: string;
  source: string;
};
type Care = { id: string; revision: number; details: Warranty | Subscription };
type Alert = {
  id: string;
  kind: string;
  deadline: string;
  expired: boolean;
  resource_id: string;
};
type Props = {
  receipt?: Wallet;
  profile?: Personal;
  proofs?: Proof[];
  entry?: Care;
  reload: () => Promise<void>;
};
const message = (e: unknown) =>
  e instanceof Error ? e.message : "Could not update the wallet.";
const json = (body: unknown, method = "POST") => ({
  method,
  body: JSON.stringify(body),
});
const proofLabel = (proof: Proof) =>
  proof.created_at.slice(0, 10) +
  " · " +
  proof.mime +
  " · " +
  proof.id.slice(-6);
const announce = () => window.dispatchEvent(new Event("wallet-care-changed"));

function TrackerForm({ receipt, profile, proofs = [], entry, reload }: Props) {
  const d = entry?.details;
  const warranty = d?.kind === "warranty" ? d : undefined;
  const renewal = d?.kind === "subscription" ? d : undefined;
  const [notify, setNotify] = useState(Boolean(d?.reminder));
  const request = useRef<{ key: string; payload: string } | null>(null);
  const [saved, setSaved] = useState(false);
  if (d?.cancelled) return <p>Tracking stopped</p>;
  return (
    <Form
      onSubmit={async (f) => {
        const common = {
          confirmed: f.has("confirmed"),
          reminder: f.has("notify")
            ? {
                timezone: value(f, "zone"),
                days_before: Number(value(f, "days")),
                snooze_until: value(f, "snooze") || null,
              }
            : null,
        };
        const details = receipt
          ? {
              ...common,
              kind: "warranty",
              receipt_id: receipt.id,
              line: warranty?.line ?? Number(value(f, "line")),
              end: value(f, "end"),
              serial: value(f, "serial"),
              source: value(f, "source"),
              confidence: value(f, "confidence"),
              contact: value(f, "contact"),
              claim: value(f, "claim"),
              proof_id: value(f, "proof") || null,
            }
          : {
              ...common,
              kind: "subscription",
              merchant: value(f, "name"),
              renewal: value(f, "renewal"),
              amount_minor: paise(f, "cost"),
              currency: value(f, "currency").toUpperCase(),
              recurrence: value(f, "recurrence"),
              source: renewal?.source ?? "manual",
            };
        if (entry)
          await api(
            "/wallet/care/" + entry.id,
            json({ revision: entry.revision, details }, "PUT"),
          );
        else {
          const payload = JSON.stringify(details);
          if (request.current?.payload !== payload)
            request.current = { key: crypto.randomUUID(), payload };
          await api("/wallet/care", {
            ...json(details),
            headers: { "Idempotency-Key": request.current.key },
          });
          request.current = null;
        }
        await reload();
        setNotify(false);
        setSaved(true);
        announce();
      }}
    >
      {receipt ? (
        <>
          <label className="field">
            Covered item
            <select
              name="line"
              defaultValue={warranty?.line}
              disabled={!!entry}
              required
            >
              {profile?.items.map((item, i) => (
                <option key={i} value={i}>
                  {i + 1}. {item.name}
                </option>
              ))}
            </select>
          </label>
          <Field
            label="Covered through"
            type="date"
            name="end"
            min={receipt.purchased_on}
            defaultValue={warranty?.end}
          />
          <Field
            label="Serial number"
            name="serial"
            maxLength={100}
            required={false}
            defaultValue={warranty?.serial}
          />
          <Field
            label="Retailer contact"
            name="contact"
            required={false}
            maxLength={180}
            defaultValue={warranty?.contact}
          />
          <label className="field">
            Coverage source
            <select name="source" defaultValue={warranty?.source ?? "user"}>
              <option value="user">Personal note</option>
              <option value="retailer">Retailer</option>
              <option value="receipt">Receipt</option>
              <option value="warranty_card">Warranty card</option>
            </select>
          </label>
          <label className="field">
            Proof document
            <select name="proof" defaultValue={warranty?.proof_id ?? ""}>
              <option value="">No attachment</option>
              {proofs.map((p) => (
                <option key={p.id} value={p.id}>
                  {proofLabel(p)}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Evidence
            <select
              name="confidence"
              defaultValue={warranty?.confidence ?? "uncertain"}
            >
              <option value="uncertain">Uncertain</option>
              <option value="reported">Reported</option>
              <option value="documented">Document attached</option>
            </select>
          </label>
          <label className="field">
            Claim status
            <select name="claim" defaultValue={warranty?.claim ?? "none"}>
              {["none", "requested", "approved", "rejected", "closed"].map(
                (s) => (
                  <option key={s}>{s}</option>
                ),
              )}
            </select>
          </label>
        </>
      ) : (
        <>
          <Field
            label="Subscription merchant"
            name="name"
            maxLength={120}
            defaultValue={renewal?.merchant}
          />
          <Field
            label="Next renewal"
            type="date"
            name="renewal"
            defaultValue={renewal?.renewal}
          />
          <Field
            label="Renewal amount"
            name="cost"
            type="number"
            min="0"
            step="0.01"
            defaultValue={
              renewal ? (renewal.amount_minor / 100).toFixed(2) : ""
            }
          />
          <Field
            label="Billing currency"
            name="currency"
            minLength={3}
            maxLength={3}
            pattern="[a-zA-Z]{3}"
            defaultValue={renewal?.currency ?? "INR"}
          />
          <label className="field">
            Repeat
            <select
              name="recurrence"
              defaultValue={renewal?.recurrence ?? "monthly"}
            >
              {["weekly", "monthly", "quarterly", "yearly"].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        </>
      )}
      <label className="care-check">
        <input
          type="checkbox"
          name="confirmed"
          defaultChecked={d?.confirmed}
          required={notify}
        />
        I checked these details
      </label>
      <label className="care-check">
        <input
          type="checkbox"
          name="notify"
          checked={notify}
          onChange={(e) => setNotify(e.target.checked)}
        />
        Remind me in my wallet
      </label>
      {notify && (
        <>
          <Field
            label="Days before"
            name="days"
            type="number"
            min={0}
            max={365}
            defaultValue={d?.reminder?.days_before ?? 3}
          />
          <Field
            label="Reminder time zone"
            name="zone"
            defaultValue={
              d?.reminder?.timezone ??
              Intl.DateTimeFormat().resolvedOptions().timeZone
            }
          />
          <Field
            label="Snooze until"
            name="snooze"
            required={false}
            type="date"
            defaultValue={d?.reminder?.snooze_until ?? ""}
          />
          <p>Reminders arrive at 9 am in your selected time zone.</p>
        </>
      )}
      <button className="primary full">
        {entry
          ? "Save changes"
          : receipt
            ? "Save warranty"
            : "Save subscription"}
      </button>
      {saved && <p role="status">Saved to your private wallet.</p>}
    </Form>
  );
}

function Trackers(props: Props & { rows: Care[] }) {
  const [error, setError] = useState("");
  return (
    <>
      {props.rows.map((r) => {
        const d = r.details;
        const decide = async (action: "advance" | "cancel") => {
          setError("");
          try {
            await api(
              "/wallet/care/" + r.id + "/decision",
              json({ revision: r.revision, action }),
            );
            await props.reload();
            announce();
          } catch (e) {
            setError(message(e));
          }
        };
        return (
          <article key={r.id + r.revision} className="tracker">
            <strong>{d.kind === "subscription" ? d.merchant : d.item}</strong>
            {d.kind === "warranty" ? (
              <p>
                Through {d.end} · {d.duration_days} days after purchase · Claim{" "}
                {d.claim}
              </p>
            ) : (
              <p>
                {money(d.amount_minor, d.currency)} · {d.recurrence} ·{" "}
                {d.renewal}
              </p>
            )}
            {d.cancelled ? (
              <p>Tracking stopped</p>
            ) : (
              <>
                {!d.confirmed && <p>Unconfirmed · no reminders</p>}
                {d.kind === "subscription" && d.source === "suggested" && (
                  <p>Suggested from past activity</p>
                )}
                <details>
                  <summary>Edit {d.kind}</summary>
                  <TrackerForm {...props} entry={r} />
                </details>
                {d.kind === "subscription" && d.confirmed && (
                  <button
                    className="text-button"
                    onClick={() => decide("advance")}
                  >
                    Advance one renewal
                  </button>
                )}
                <button
                  className="text-button"
                  onClick={() => {
                    if (confirm("Stop tracking and remove this reminder?"))
                      void decide("cancel");
                  }}
                >
                  Stop tracking
                </button>
              </>
            )}
          </article>
        );
      })}
      {error && <p role="alert">{error}</p>}
    </>
  );
}

function PersonalForm({
  row,
  profile,
  proofs,
  reload,
}: {
  row: Wallet;
  profile: Personal;
  proofs: Proof[];
  reload: () => Promise<void>;
}) {
  const [items, setItems] = useState(
    profile.items.map((item, id) => ({ ...item, id })),
  );
  const counter = useRef(items.length);
  return (
    <Form
      onSubmit={async (f) => {
        await api(
          "/wallet/" + row.id + "/personal",
          json(
            {
              revision: profile.revision,
              tags: value(f, "tags")
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean),
              returned_on: value(f, "returned") || null,
              proofs: Array.from(
                new Set([
                  ...f.getAll("attachment"),
                  ...profile.proofs.filter(
                    (i) => !proofs.some((p) => p.id === i),
                  ),
                ]),
              ),
              items: profile.immutable_items
                ? []
                : items.map((i) => ({
                    name: value(f, "name" + i.id),
                    amount_minor: paise(f, "amount" + i.id),
                  })),
            },
            "PUT",
          ),
        );
        await reload();
        announce();
      }}
    >
      <Field
        label="Private tags, separated by commas"
        name="tags"
        required={false}
        defaultValue={profile.tags.join(", ")}
      />
      <Field
        label="Return completed on"
        name="returned"
        type="date"
        min={row.purchased_on}
        required={false}
        defaultValue={profile.returned_on ?? ""}
      />
      <p>
        Records your return and stops the return reminder. It cannot refund a
        payment.
      </p>
      {profile.immutable_items ? (
        <ul>
          {items.map((item) => (
            <li key={item.id}>
              {item.name} · {money(item.amount_minor, row.currency)}
            </li>
          ))}
        </ul>
      ) : (
        <>
          <p>
            Items must add up to {money(row.amount_minor, row.currency)},
            including tax.
          </p>
          {items.map((i, n) => (
            <div key={i.id} className="care-item">
              <Field
                label={"Item " + (n + 1)}
                name={"name" + i.id}
                defaultValue={i.name}
              />
              <Field
                label={"Item " + (n + 1) + " amount"}
                name={"amount" + i.id}
                type="number"
                step="0.01"
                min="0"
                defaultValue={(i.amount_minor / 100).toFixed(2)}
              />
              <button
                type="button"
                className="text-button"
                onClick={() =>
                  setItems(items.filter((item) => item.id !== i.id))
                }
              >
                Remove item {n + 1}
              </button>
            </div>
          ))}
          <button
            type="button"
            className="text-button"
            disabled={items.length >= 100}
            onClick={() =>
              setItems([
                ...items,
                {
                  name: "",
                  amount_minor: items.length ? 0 : row.amount_minor,
                  id: counter.current++,
                },
              ])
            }
          >
            Add purchase item
          </button>
        </>
      )}
      {!!proofs.length && <p>Attach a private document</p>}
      {proofs.map((p) => (
        <label className="care-check" key={p.id}>
          <input
            type="checkbox"
            name="attachment"
            value={p.id}
            defaultChecked={profile.proofs.includes(p.id)}
          />
          {proofLabel(p)}
        </label>
      ))}
      <button className="secondary full">Save purchase details</button>
    </Form>
  );
}

export function PurchaseCare({ row }: { row: Wallet }) {
  const [profile, setProfile] = useState<Personal>();
  const [rows, setRows] = useState<Care[]>([]);
  const [proofs, setProofs] = useState<Proof[]>([]);
  const [error, setError] = useState("");
  async function load() {
    setError("");
    const [personal, care, docs] = await Promise.all([
      api<Personal>("/wallet/" + row.id + "/personal"),
      api<Care[]>("/wallet/care?receipt_id=" + row.id),
      api<Proof[]>("/documents?summary=true"),
    ]);
    setProfile(personal);
    setRows(care);
    setProofs(
      docs.filter((doc) => ["review_required", "imported"].includes(doc.state)),
    );
  }
  return (
    <details
      className="care"
      onToggle={(e) => {
        if (e.currentTarget.open) load().catch((e) => setError(message(e)));
      }}
    >
      <summary>Items, returns and warranties</summary>
      {error && <p role="alert">{error}</p>}
      {profile && (
        <>
          <PersonalForm
            key={profile.revision}
            profile={profile}
            proofs={proofs}
            row={row}
            reload={load}
          />
          <h4>Item warranties</h4>
          <Trackers
            receipt={row}
            profile={profile}
            proofs={proofs}
            reload={load}
            rows={rows}
          />
          {profile.items.length ? (
            <details>
              <summary>Record a warranty</summary>
              <p>
                Check the retailer’s terms. A saved record cannot guarantee
                coverage.
              </p>
              <TrackerForm
                receipt={row}
                profile={profile}
                proofs={proofs}
                reload={load}
              />
            </details>
          ) : (
            <p>Save an item above to attach a warranty.</p>
          )}
        </>
      )}
    </details>
  );
}

export function RenewalPanel() {
  const [rows, setRows] = useState<Care[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [error, setError] = useState("");
  const [page, setPage] = useState(0);
  const [rev, setRev] = useState(0);
  async function load() {
    setRev((n) => n + 1);
  }
  useEffect(() => {
    const ac = new AbortController();
    const refresh = () => {
      Promise.all([
        api<Care[]>("/wallet/care?kind=subscription&offset=" + page * 50, {
          signal: ac.signal,
        }),
        api<Alert[]>("/wallet/inbox", { signal: ac.signal }),
      ])
        .then(([r, a]) => {
          if (!ac.signal.aborted) {
            setRows(r);
            setAlerts(a);
            setError("");
          }
        })
        .catch((e) => {
          if (!ac.signal.aborted) setError(message(e));
        });
    };
    refresh();
    const timer = setInterval(refresh, 60000);
    window.addEventListener("wallet-care-changed", refresh);
    return () => {
      ac.abort();
      clearInterval(timer);
      window.removeEventListener("wallet-care-changed", refresh);
    };
  }, [page, rev]);
  return (
    <Panel title="Renewals and alerts">
      <div className="care renewal">
        {error && <p role="alert">{error}</p>}
        {alerts.map((a) => (
          <article key={a.id} className="tracker">
            <strong>
              {rows.find((r) => r.id === a.resource_id)?.details.merchant ??
                a.kind.replaceAll("_", " ")}
            </strong>
            <p>
              {a.expired ? "Past deadline" : "Due"} · {a.deadline}
            </p>
            <button
              className="text-button"
              onClick={() =>
                api("/wallet/inbox/" + a.id + "/read", { method: "POST" })
                  .then(load)
                  .catch((e) => setError(message(e)))
              }
            >
              Mark as read
            </button>
          </article>
        ))}
        <details>
          <summary>Subscriptions ({rows.length} on this page)</summary>
          <p>
            Review renewals here. No payment is taken. Dates advance only when
            you choose.
          </p>
          <Trackers rows={rows} reload={load} />
          {page > 0 && (
            <button className="text-button" onClick={() => setPage(page - 1)}>
              Previous subscriptions
            </button>
          )}
          {rows.length === 50 && (
            <button className="text-button" onClick={() => setPage(page + 1)}>
              Next subscriptions
            </button>
          )}
          <details>
            <summary>Add a subscription</summary>
            <TrackerForm reload={load} />
          </details>
        </details>
      </div>
    </Panel>
  );
}
