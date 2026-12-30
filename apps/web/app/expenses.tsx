"use client";

import { useEffect, useRef, useState } from "react";
import { api, money } from "./api";
import { Field, Form, Panel, paise, value } from "./ui";

type Rule = {
  id: string;
  merchant: string;
  currency: string;
  category: string;
};
type Member = { id: string; group_name: string; label: string; state: string };
type Snapshot = {
  merchant?: string;
  purchased_on?: string;
  amount_minor?: number;
  currency?: string;
  warranty_until?: string | null;
  return_until?: string | null;
};
type Grant = {
  id: string;
  group_name: string;
  label?: string;
  snapshot: Snapshot;
};
type Groups = {
  people: Member[];
  joined: Member[];
  incoming: Grant[];
  outgoing: Grant[];
};
type Category = { category: string; amount_minor: number };
type Report = {
  currency: string;
  month: string;
  total_minor: number;
  categories: Category[];
  needs_review: number;
};
type Mode = "items" | "basis_points" | "amounts";
type Quote = {
  net_minor: number;
  currency: string;
  needs_review: boolean;
  items: { name: string; amount_minor: number }[];
  item_digest: string | null;
  mode: Mode | null;
  parts: Category[];
};
const groupPath = "/wallet-groups";
const display = (n: number, c: string) =>
  ["INR", "EUR", "USD", "GBP", "AUD", "CAD"].includes(c)
    ? money(n, c)
    : n.toLocaleString() + " minor units · " + c;
const message = (reason: unknown) =>
  reason instanceof Error ? reason.message : "Please try again.";

function CurrencyField() {
  return (
    <Field
      name="currency"
      label="Currency code"
      defaultValue="INR"
      pattern="[A-Z]{3}"
      maxLength={3}
    />
  );
}

export function ExpenseReport() {
  const [report, setReport] = useState<Report | null>(null);
  const [rules, setRules] = useState<Rule[]>([]);
  const [error, setError] = useState("");
  const now = new Date();
  const month =
    now.getFullYear() + "-" + String(now.getMonth() + 1).padStart(2, "0");
  useEffect(() => {
    let active = true;
    api<Rule[]>("/expenses/rules")
      .then((r) => {
        if (active) setRules(r);
      })
      .catch((e) => {
        if (active) setError(message(e));
      });
    return () => {
      active = false;
    };
  }, []);
  return (
    <div className="stack">
      <Panel title="Spending by category">
        <Form
          onSubmit={async (data) => {
            setReport(null);
            const search = new URLSearchParams({
              month: value(data, "month"),
              currency: value(data, "currency"),
            });
            setReport(await api<Report>("/expenses/monthly?" + search));
          }}
        >
          <Field
            label="Report month"
            name="month"
            type="month"
            defaultValue={report?.month ?? month}
          />
          <Field
            name="currency"
            label="Report currency"
            defaultValue={report?.currency ?? "INR"}
            pattern="[A-Z]{3}"
            maxLength={3}
          />
          <button className="primary full">Show spending</button>
        </Form>
        <div className="expense-box" aria-live="polite">
          <p>
            Net spending by purchase month. Currencies stay separate. No
            exchange rate is assumed.
          </p>
          {report && (
            <>
              <h3>
                {report.month} · {report.currency} ·{" "}
                {display(report.total_minor, report.currency)}
              </h3>
              {report.needs_review > 0 && (
                <p role="alert">
                  {report.needs_review} allocation(s) need review after a refund
                  or item change. Their current totals use the receipt category.
                </p>
              )}
              {report.categories.length === 0 ? (
                <p>No purchases in this month and currency.</p>
              ) : (
                <table className="expense-chart">
                  <caption>Monthly category totals</caption>
                  <thead>
                    <tr>
                      <th scope="col">Category</th>
                      <th scope="col">Net spending</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.categories.map((c) => (
                      <tr key={c.category}>
                        <th scope="row">{c.category || "Uncategorized"}</th>
                        <td>
                          {display(c.amount_minor, report.currency)}
                          <progress
                            aria-label={c.category + " share of net spending"}
                            value={c.amount_minor}
                            max={Math.max(1, report.total_minor)}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <a
                className="text-button"
                href={
                  "/api/v1/expenses/monthly.csv?" +
                  new URLSearchParams({
                    month: report.month,
                    currency: report.currency,
                  })
                }
                download
              >
                Download monthly CSV
              </a>
            </>
          )}
        </div>
      </Panel>
      <Panel title="Automatic categories">
        <div className="expense-box">
          <p>
            Match a merchant name and currency on future purchases. An explicit
            category takes priority.
          </p>
          {error && <p role="alert">{error}</p>}
          {rules.map((row) => (
            <div className="expense-entry" key={row.id}>
              <strong>
                {row.merchant} · {row.currency}
              </strong>{" "}
              {row.category}
              <button
                type="button"
                className="text-button"
                onClick={async () => {
                  try {
                    await api("/expenses/rules/" + row.id, {
                      method: "DELETE",
                    });
                    setRules((r) => r.filter((x) => x.id !== row.id));
                    setError("");
                  } catch (e) {
                    setError(message(e));
                  }
                }}
              >
                Remove rule
              </button>
            </div>
          ))}
        </div>
        <Form
          onSubmit={async (data) => {
            const row = await api<Rule>("/expenses/rules", {
              method: "PUT",
              body: JSON.stringify(Object.fromEntries(data)),
            });
            setRules((old) => [...old.filter((x) => x.id !== row.id), row]);
            setError("");
          }}
        >
          <Field name="merchant" label="Merchant name" maxLength={200} />
          <CurrencyField />
          <Field name="category" label="Assign category" maxLength={60} />
          <button className="button full">Save category rule</button>
        </Form>
      </Panel>
    </div>
  );
}

function SharedDetails({ item }: { item: Grant }) {
  const s = item.snapshot;
  return (
    <div className="expense-entry">
      <strong>
        {item.group_name}
        {item.label ? " · " + item.label : ""}
      </strong>
      {s.merchant && <span>{s.merchant}</span>}
      {s.purchased_on && <span>Purchased {s.purchased_on}</span>}
      {s.amount_minor !== undefined && s.currency && (
        <span>Original amount · {display(s.amount_minor, s.currency)}</span>
      )}
      {"warranty_until" in s && (
        <span>Warranty · {s.warranty_until || "No date"}</span>
      )}
      {"return_until" in s && (
        <span>Return · {s.return_until || "No date"}</span>
      )}
    </div>
  );
}

export function WalletGroups() {
  const [groups, setGroups] = useState<Groups | null>(null);
  const [error, setError] = useState("");
  const [code, setCode] = useState("");
  const seq = useRef(0);
  async function load() {
    const id = ++seq.current;
    try {
      const current = await api<Groups>(groupPath);
      if (id === seq.current) {
        setGroups(current);
        setError("");
      }
    } catch (e) {
      if (id === seq.current) {
        setGroups(null);
        setError(message(e));
      }
    }
  }
  useEffect(() => {
    const refresh = () => {
      void load();
    };
    refresh();
    window.addEventListener("focus", refresh);
    return () => {
      seq.current++;
      window.removeEventListener("focus", refresh);
    };
  }, []);
  async function remove(path: string) {
    try {
      await api(groupPath + path, { method: "DELETE" });
      setCode("");
      await load();
    } catch (e) {
      setError(message(e));
    }
  }
  return (
    <Panel title="Private groups">
      <div className="expense-box">
        <p>
          Inviting someone never shares purchases. Choose a person and specific
          fields on each receipt.
        </p>
        <details>
          <summary>Invite a member</summary>
          <Form
            onSubmit={async (data) => {
              setCode("");
              const result = await api<{ code: string }>(
                groupPath + "/invitations",
                {
                  method: "POST",
                  body: JSON.stringify(Object.fromEntries(data)),
                },
              );
              setCode(result.code);
              await load();
            }}
          >
            <Field label="Group name" name="group_name" maxLength={60} />
            <Field label="Member nickname" name="label" maxLength={60} />
            <Field label="Member email" name="email" type="email" />
            <button className="button full">Create invitation</button>
          </Form>
          {code && (
            <div role="status">
              <p>
                Give this one-time code privately to the invited person. It
                expires in 24 hours. No email was sent.
              </p>
              <code>{code}</code>
              <button
                type="button"
                className="text-button"
                onClick={() => setCode("")}
              >
                Hide code
              </button>
            </div>
          )}
        </details>
        <details>
          <summary>Join with a code</summary>
          <Form
            onSubmit={async (data) => {
              await api(groupPath + "/accept", {
                method: "POST",
                body: JSON.stringify(Object.fromEntries(data)),
              });
              await load();
            }}
          >
            <Field
              label="Invitation code"
              name="code"
              autoComplete="off"
              maxLength={80}
            />
            <button className="button full">Join group</button>
          </Form>
        </details>
        {error && <p role="alert">{error}</p>}
        {groups && (
          <>
            {[...groups.people, ...groups.joined].map((m) => (
              <div className="expense-entry" key={m.id}>
                <span>
                  {m.group_name} · {m.label} · {m.state}
                </span>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => {
                    if (
                      window.confirm(
                        "Remove this membership and its shared snapshots?",
                      )
                    )
                      void remove("/members/" + m.id);
                  }}
                >
                  {groups.joined.includes(m)
                    ? "Leave group"
                    : "Revoke membership"}
                </button>
              </div>
            ))}
            {groups.incoming.length > 0 && (
              <>
                <h3>Shared with you</h3>
                <p>
                  Selected fields at the time of sharing. Refunds and later
                  edits are not reflected here.
                </p>
                {groups.incoming.map((item) => (
                  <SharedDetails key={item.id} item={item} />
                ))}
              </>
            )}
            {groups.outgoing.length > 0 && (
              <>
                <h3>Shared by you</h3>
                {groups.outgoing.map((item) => (
                  <div key={item.id}>
                    <SharedDetails item={item} />
                    <button
                      type="button"
                      className="text-button"
                      onClick={() => void remove("/receipts/" + item.id)}
                    >
                      Revoke snapshot
                    </button>
                  </div>
                ))}
              </>
            )}
          </>
        )}
        <button
          type="button"
          className="text-button"
          onClick={() => void load()}
        >
          Refresh groups
        </button>
      </div>
    </Panel>
  );
}

export function ReceiptExpenses({ id }: { id: string }) {
  const [quote, setQuote] = useState<Quote | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [mode, setMode] = useState<Mode>("basis_points");
  const [count, setCount] = useState(2);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const path = "/expenses/allocations/" + id;
  const seq = useRef(0);
  async function load() {
    const revision = ++seq.current;
    try {
      const [q, g] = await Promise.all([
        api<Quote>(path),
        api<Groups>(groupPath),
      ]);
      if (revision === seq.current) {
        setQuote(q);
        setMembers(g.people.filter((x) => x.state === "active"));
        setError("");
      }
    } catch (e) {
      if (revision === seq.current) {
        setQuote(null);
        setError(message(e));
      }
    }
  }
  return (
    <details
      className="receipt-expenses"
      onToggle={(e) => {
        setNotice("");
        if (e.currentTarget.open) void load();
        else {
          seq.current++;
          setQuote(null);
          setMembers([]);
        }
      }}
    >
      <summary>Allocate or share</summary>
      {error && <p role="alert">{error}</p>}
      {quote && (
        <>
          <p>Net amount · {display(quote.net_minor, quote.currency)}</p>
          {quote.needs_review && (
            <p role="alert">
              Review this allocation. The total or items changed.
            </p>
          )}
          {quote.parts.map((part, i) => (
            <p key={i}>
              {part.category} · {display(part.amount_minor, quote.currency)}
            </p>
          ))}
          {quote.mode && (
            <button
              className="text-button"
              type="button"
              onClick={async () => {
                try {
                  await api(path, { method: "DELETE" });
                  await load();
                  setNotice("Allocation cleared.");
                } catch (e) {
                  setError(message(e));
                }
              }}
            >
              Use receipt category
            </button>
          )}
          {quote.net_minor > 0 && (
            <>
              <label className="field">
                Allocate expenses
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value as Mode)}
                >
                  <option value="basis_points">Percentages</option>
                  <option value="amounts">Amounts in minor units</option>
                  <option value="items" disabled={!quote.items.length}>
                    Receipt items
                  </option>
                </select>
              </label>
              {mode !== "items" && (
                <label className="field">
                  Number of categories
                  <select
                    value={count}
                    onChange={(e) => setCount(Number(e.target.value))}
                  >
                    {Array.from({ length: 9 }, (_, i) => (
                      <option key={i}>{i + 2}</option>
                    ))}
                  </select>
                </label>
              )}
              <Form
                key={mode + "-" + count}
                onSubmit={async (data) => {
                  setNotice("");
                  const parts = Array.from(
                    { length: mode === "items" ? quote.items.length : count },
                    (_, i) => ({
                      category: value(data, "category" + i),
                      units:
                        mode === "items"
                          ? i
                          : mode === "basis_points"
                            ? paise(data, "units" + i)
                            : Number(value(data, "units" + i)),
                    }),
                  );
                  await api(path, {
                    method: "PUT",
                    body: JSON.stringify({
                      mode,
                      expected_minor: quote.net_minor,
                      currency: quote.currency,
                      parts,
                      ...(mode === "items"
                        ? { item_digest: quote.item_digest }
                        : {}),
                    }),
                  });
                  await load();
                  setNotice("Allocation saved.");
                }}
              >
                {Array.from(
                  { length: mode === "items" ? quote.items.length : count },
                  (_, i) => (
                    <div className="expense-entry" key={i}>
                      <Field
                        label={
                          mode === "items"
                            ? quote.items[i].name +
                              " · " +
                              display(
                                quote.items[i].amount_minor,
                                quote.currency,
                              )
                            : "Category " + (i + 1)
                        }
                        name={"category" + i}
                        maxLength={60}
                      />
                      {mode !== "items" && (
                        <Field
                          label={
                            (mode === "basis_points"
                              ? "Percentage "
                              : "Minor units ") +
                            (i + 1)
                          }
                          name={"units" + i}
                          type="number"
                          min={mode === "basis_points" ? 0.01 : 1}
                          step={mode === "basis_points" ? 0.01 : 1}
                        />
                      )}
                    </div>
                  ),
                )}
                <button className="button full">Save allocation</button>
              </Form>
            </>
          )}
          {members.length > 0 ? (
            <Form
              onSubmit={async (data) => {
                setNotice("");
                await api(
                  groupPath +
                    "/members/" +
                    value(data, "member") +
                    "/receipts/" +
                    id,
                  {
                    method: "PUT",
                    body: JSON.stringify({ fields: data.getAll("fields") }),
                  },
                );
                setNotice(
                  "Snapshot shared. Manage access in Budgets under Private groups.",
                );
              }}
            >
              <label className="field">
                Share a snapshot with
                <select name="member" required defaultValue="">
                  <option value="" disabled>
                    Choose an active member
                  </option>
                  {members.map((m) => (
                    <option value={m.id} key={m.id}>
                      {m.group_name} · {m.label}
                    </option>
                  ))}
                </select>
              </label>
              <p>
                Only selected fields will be shared. This replaces any earlier
                snapshot for this member.
              </p>
              {Object.entries({
                merchant: "Merchant",
                purchased_on: "Date",
                amount_minor: "Original amount and currency",
                warranty_until: "Warranty date",
                return_until: "Return date",
              }).map(([key, label]) => (
                <label className="expense-check" key={key}>
                  <input type="checkbox" name="fields" value={key} />
                  {label}
                </label>
              ))}
              <button className="button full">Share selected fields</button>
            </Form>
          ) : (
            <p>
              Invite someone in Budgets under Private groups before sharing a
              snapshot.
            </p>
          )}
        </>
      )}
      {notice && <p role="status">{notice}</p>}
    </details>
  );
}
