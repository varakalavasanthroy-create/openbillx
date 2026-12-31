"use client";
import { useEffect, useState } from "react";
import { api, ApiError, money } from "./api";
import { Panel, Form, Field } from "./ui";

type Merchant = { tenant: string; owner: boolean };
type Details = { id: string; name: string };
type History = {
  id: string;
  kind: string;
  data: {
    value?: string;
    note?: string;
    decision?: string;
    reason?: string;
    attempt?: number;
    score?: number;
    comment?: string;
    channel?: string;
    purpose?: string;
  };
};
type Profile = {
  customer: Details;
  points: number;
  channels: { kind: string; address: string }[];
  purchases: { number: string; date: string; net_minor: number }[];
  candidates: Details[];
  history: History[];
  consents: { purpose: string; granted: boolean; created_at: string }[];
};
type Thread = {
  id: string;
  subject: string;
  name: string;
  channel: string;
  contact: string;
  closed: boolean;
  assignee: string;
  history: History[];
};
type Inbox = {
  threads: Thread[];
  agents: Record<string, string>;
  templates: Record<string, string>;
};
type Batch = {
  preview: string;
  eligible: number;
  skipped: { row: number; reason: string }[];
};
const post = <T,>(path: string, data: unknown, tenant?: string) =>
  api<T>(path, { method: "POST", body: JSON.stringify(data) }, tenant);
const field = (data: FormData, name: string) => String(data.get(name) || "");
function useRemote<T>(path: string, tenant?: string) {
  const [state, set] = useState<{ path: string; result?: T; error?: string }>({
    path: "",
  });
  const [revision, change] = useState(0);
  useEffect(() => {
    if (!path) return;
    let current = true;
    api<T>(path, {}, tenant).then(
      (result) => {
        if (current) set({ path, result });
      },
      (err) => {
        if (current) set({ path, error: err.message });
      },
    );
    return () => {
      current = false;
    };
  }, [tenant, path, revision]);
  return {
    ...(state.path === path ? state : {}),
    reload: () => change((n) => n + 1),
  };
}
function HistoryList({ items }: { items: History[] }) {
  return (
    <ul>
      {items.map(({ id, kind, data }) => (
        <li key={id}>
          {[
            kind.replaceAll("_", " "),
            data.note,
            data.decision,
            data.value,
            data.reason,
            data.score && data.score + "/5",
            data.comment,
            data.purpose,
            data.channel,
          ]
            .filter(Boolean)
            .join(" · ")}
        </li>
      ))}
    </ul>
  );
}
function ProfileTools({
  tenant,
  owner,
  id,
  reload,
}: { id: string; reload: () => void } & Merchant) {
  const path = "/directory/profiles/" + id;
  const { result: p, error, reload: again } = useRemote<Profile>(path, tenant);
  const [code, set] = useState("");
  if (!p) return <p role="status">{error || "Loading profile…"}</p>;
  return (
    <div className="stack">
      <h3>
        {p.customer.name} · {p.points} points
      </h3>
      {owner && <LoyaltyTools id={id} tenant={tenant} reload={again} />}
      <details>
        <summary>Purchase and consent history</summary>
        {p.purchases.map((r) => (
          <p key={r.number}>
            {r.date} · {r.number} · {money(r.net_minor)}
          </p>
        ))}
        {p.consents.map((c, i) => (
          <p key={i}>
            {new Date(c.created_at).toLocaleString()} · {c.purpose} ·{" "}
            {c.granted ? "Granted" : "Withdrawn"}
          </p>
        ))}
        <HistoryList items={p.history} />
      </details>
      <details>
        <summary>Contact channels and receipt consent</summary>
        {p.channels.map((c) => (
          <p key={c.kind}>
            {c.kind} · {c.address}
          </p>
        ))}
        <Form
          onSubmit={async (d) => {
            await post(
              path + "/channels",
              { address: field(d, "address") },
              tenant,
            );
            again();
          }}
        >
          <Field name="address" label="Email or international phone" />
          <button>Add channel</button>
        </Form>
        <Form
          onSubmit={async (d) => {
            await post(
              "/consents",
              {
                customer_id: id,
                purpose: "receipt_delivery",
                granted: field(d, "grant") === "yes",
                policy_version: "operator-v1",
              },
              tenant,
            );
            again();
          }}
        >
          <label className="field">
            Receipt delivery
            <select name="grant" required defaultValue="">
              <option value="">Choose a recorded decision</option>
              <option value="yes">Explicit permission</option>
              <option value="no">Withdrawal</option>
            </select>
          </label>
          <button>Record receipt choice</button>
        </Form>
      </details>
      <Form
        onSubmit={async (d) => {
          await post(path + "/notes", { note: field(d, "note") }, tenant);
          again();
        }}
      >
        <Field label="Private staff note" name="note" maxLength={500} />
        <button>Save note</button>
      </Form>
      {p.candidates.map((c) => (
        <Form
          key={c.id}
          onSubmit={async (d) => {
            await post(
              path + "/notes",
              {
                candidate: c.id,
                note: field(d, "note"),
                decision: field(d, "decision"),
              },
              tenant,
            );
            again();
          }}
        >
          <label className="field">
            Shared contact with {c.name} · {c.id.slice(-6)}
            <select name="decision">
              <option value="distinct">Separate people</option>
              <option value="possible_duplicate">Possible duplicate</option>
            </select>
          </label>
          <Field name="note" label="Reason for decision" />
          <button>Save review without merging</button>
        </Form>
      ))}
      <details>
        <summary>Start a conversation</summary>
        <Form
          onSubmit={async (d) => {
            await post(
              "/directory/inbox",
              {
                customer_id: id,
                subject: field(d, "subject"),
                channel: field(d, "channel"),
              },
              tenant,
            );
            reload();
          }}
        >
          <Field label="Support subject" name="subject" maxLength={120} />
          <label className="field">
            Channel
            <select name="channel">
              {["counter", "phone", "email", "sms", "whatsapp"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <button>Open conversation</button>
        </Form>
      </details>
      {owner && (
        <details
          onToggle={(e) => {
            if (!e.currentTarget.open) set("");
          }}
        >
          <summary>Link customer rewards</summary>
          <p>
            Verify identity at the counter. Hand this one-time code directly to
            the customer. It expires in ten minutes.
          </p>
          <Form
            onSubmit={async () => {
              set(
                (
                  await post<{ code: string }>(
                    "/rewards/issue/" + id,
                    { verified_in_person: true },
                    tenant,
                  )
                ).code,
              );
            }}
          >
            <label>
              <input type="checkbox" required /> I verified this customer in
              person
            </label>
            <button>Issue rewards code</button>
          </Form>
          {code && (
            <p className="reward-code" role="status">
              {code}
            </p>
          )}
        </details>
      )}
    </div>
  );
}
function ImportTools({
  tenant,
  refresh,
}: {
  tenant: string;
  refresh: () => Promise<void>;
}) {
  const [batch, set] = useState<{ rows: unknown; summary: Batch }>();
  const [message, notice] = useState("");
  return (
    <details>
      <summary>Import or export a directory</summary>
      <p>
        Choose a JSON array of up to 500 customers with name, contact and
        optional tags. Existing and invalid contacts are skipped. Consent is
        never imported.
      </p>
      <Form
        onSubmit={async (d) => {
          const file = d.get("file") as File;
          if (file.size > 1000000)
            throw new Error("Choose a JSON file under 1 MB.");
          const body = JSON.parse(await file.text());
          const rows = Array.isArray(body)
            ? body
            : body.customers?.map(
                ({
                  name,
                  contact,
                  tags,
                }: {
                  name: string;
                  contact: string;
                  tags: string;
                }) => ({ name, contact, tags }),
              );
          const summary = await post<Batch>(
            "/directory/import",
            { rows },
            tenant,
          );
          set({ rows, summary });
          notice("");
        }}
      >
        <label className="field">
          Customer JSON
          <input
            type="file"
            accept="application/json"
            required
            name="file"
            onChange={() => set(undefined)}
          />
        </label>
        <button>Preview import</button>
      </Form>
      {batch && (
        <Form
          onSubmit={async () => {
            const outcome = await post<{ created: number }>(
              "/directory/import",
              { rows: batch.rows, confirm: batch.summary.preview },
              tenant,
            );
            notice(outcome.created + " added");
            set(undefined);
            await refresh();
          }}
        >
          <p>
            {batch.summary.eligible} eligible · {batch.summary.skipped.length}{" "}
            skipped
          </p>
          {batch.summary.skipped.map((s) => (
            <small key={s.row}>
              Row {s.row} · {s.reason}
            </small>
          ))}
          <button disabled={!batch.summary.eligible}>
            Import eligible customers
          </button>
        </Form>
      )}
      <p role="status">{message}</p>
      <Form
        onSubmit={async () => {
          const data = await post("/directory/export", {}, tenant);
          const url = URL.createObjectURL(
            new Blob([JSON.stringify(data, null, 2)], {
              type: "application/json",
            }),
          );
          const a = document.createElement("a");
          a.download = "openbillx-directory.json";
          a.href = url;
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 10000);
        }}
      >
        <p>
          The export includes private contacts, support notes and consent
          history. Store it securely.
        </p>
        <button>Download directory</button>
      </Form>
    </details>
  );
}
export function DirectoryPanel({
  tenant,
  owner,
  support,
  refresh,
}: Merchant & { support: boolean; refresh: () => Promise<void> }) {
  const [query, set] = useState(""),
    [id, select] = useState("");
  const results = useRemote<(Details & { contact: string })[]>(
    query ? "/directory?q=" + encodeURIComponent(query) : "",
    tenant,
  );
  const {
    result: box,
    error,
    reload,
  } = useRemote<Inbox>("/directory/inbox", tenant);
  return (
    <div className="stack engagement">
      {!support && (
        <Panel title="Customer profiles">
          <Form
            onSubmit={async (d) => {
              set(field(d, "q"));
              select("");
              results.reload();
            }}
          >
            <Field label="Find by name, contact or tag" name="q" />
            <button>Find customer</button>
          </Form>
          {results.error && <p role="alert">{results.error}</p>}
          {results.result?.length === 0 && <p>No matching profiles.</p>}
          {results.result?.map((c) => (
            <button
              key={c.id}
              onClick={() => select(c.id)}
              aria-pressed={id === c.id}
            >
              {c.name} · {c.contact || c.id.slice(-6)}
            </button>
          ))}
          {id && (
            <ProfileTools
              key={id}
              tenant={tenant}
              owner={owner}
              id={id}
              reload={reload}
            />
          )}
          {owner && <ImportTools tenant={tenant} refresh={refresh} />}
        </Panel>
      )}
      <Panel
        title="Support inbox"
        action={<button onClick={reload}>Refresh inbox</button>}
      >
        <small>
          Responses are recorded locally. No external messages are sent.
        </small>
        {error && <p role="alert">{error}</p>}
        {box && !box.threads.length && <p>No conversations yet.</p>}
        {box?.threads.map((t) => {
          const act = async (action: string, value?: string) => {
            await post("/directory/inbox/" + t.id, { action, value }, tenant);
            reload();
          };
          return (
            <details key={t.id}>
              <summary>
                {t.subject} · {t.channel} · {t.closed ? "Closed" : "Open"}
              </summary>
              <p>
                {t.name} · {t.contact}
              </p>
              <HistoryList items={t.history} />
              {!t.closed && (
                <>
                  {!support && (
                    <Form onSubmit={(d) => act("assign", field(d, "agent"))}>
                      <label className="field">
                        Assigned to
                        <select
                          key={t.assignee}
                          name="agent"
                          defaultValue={t.assignee || ""}
                          required
                        >
                          <option value="">Unassigned</option>
                          {Object.entries(box.agents).map(([uid, name]) => (
                            <option key={uid} value={uid}>
                              {name}
                            </option>
                          ))}
                        </select>
                      </label>
                      <button>Assign</button>
                    </Form>
                  )}
                  <Form onSubmit={(d) => act("note", field(d, "note"))}>
                    <Field label="Conversation note" name="note" />
                    <button>Add note</button>
                  </Form>
                  <Form onSubmit={(d) => act("reply", field(d, "reply"))}>
                    <label className="field">
                      Response template
                      <select name="reply">
                        {Object.entries(box.templates).map(([k, text]) => (
                          <option key={k} value={k}>
                            {text}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button>Record response</button>
                  </Form>
                  <Form onSubmit={() => act("close")}>
                    <button>Close conversation</button>
                  </Form>
                </>
              )}
            </details>
          );
        })}
      </Panel>
    </div>
  );
}
type CalendarEntry = {
  id: string;
  title: string;
  message: string;
  channel: string;
  state: string;
  at: number | null;
  recipients: number;
  budget_minor: number;
  estimate_minor: number;
  counts: Record<string, number>;
};
type Calendar = {
  campaigns: CalendarEntry[];
  receipts: Record<string, number>;
  earned: number;
  deducted: number;
  outstanding: number;
};
type Attribution = {
  method: string;
  matches: { campaign_id: string; invoice: string; net_minor: number }[];
};
const counts = (stats: Record<string, number>) =>
  Object.entries(stats)
    .map(([key, value]) => value + " " + key.replaceAll("_", " "))
    .join(" · ");
type Refresh = { refresh: () => Promise<void> };
export function CampaignReview({
  tenant,
  id,
  refresh,
}: { id: string; tenant: string } & Refresh) {
  return (
    <details className="engagement">
      <summary>Review for local scheduling</summary>
      <p>
        Freeze the message and eligible audience. Costs are estimates in paise.
        No external delivery or charges.
      </p>
      <Form
        onSubmit={async (d) => {
          await post(
            "/engagement/campaigns/" + id + "/review",
            {
              unit_minor: Number(d.get("unit")),
              budget_minor: Number(d.get("budget")),
            },
            tenant,
          );
          await refresh();
        }}
      >
        <Field
          label="Cost per recipient"
          name="unit"
          type="number"
          min={0}
          max={100000}
          defaultValue={0}
        />
        <Field
          label="Budget cap"
          name="budget"
          type="number"
          min={0}
          max={100000000}
          defaultValue={0}
        />
        <button>Freeze audience</button>
      </Form>
    </details>
  );
}
export function CampaignCalendar({
  tenant,
  owner,
  refresh,
  onConflict,
}: Merchant & Refresh & { onConflict: (message: string) => void }) {
  const {
    result: calendar,
    error,
    reload,
  } = useRemote<Calendar>("/engagement/calendar", tenant);
  const attribution = useRemote<Attribution>("/directory/attribution", tenant);
  return (
    <Panel
      title="Campaign calendar"
      action={
        <button
          onClick={() => {
            reload();
            attribution.reload();
          }}
        >
          Refresh calendar
        </button>
      }
    >
      <div className="engagement">
        <p>
          Local sandbox only. Each customer can receive one promotion per day.
          Consent is checked again at delivery.
        </p>
        {error && <p role="alert">{error}</p>}
        {calendar && (
          <>
            <h3>Loyalty balance</h3>
            <p>
              {calendar.earned} earned · {calendar.deducted} deducted ·{" "}
              {calendar.outstanding} outstanding
            </p>
            <p>Receipt queue · {counts(calendar.receipts) || "Empty"}</p>
            {calendar.campaigns.map((c) => (
              <article key={c.id}>
                <h3>
                  {c.title} · {c.state}
                </h3>
                <p>
                  {c.at
                    ? new Date(c.at * 1000).toLocaleString()
                    : "No date yet"}{" "}
                  · {c.channel}
                </p>
                <p>{c.message}</p>
                <small>
                  {c.recipients} eligible · {money(c.estimate_minor)} of{" "}
                  {money(c.budget_minor)} · {counts(c.counts)}
                </small>
                {owner &&
                  (c.state === "reviewed"
                    ? ["schedule", "cancel"]
                    : c.state === "paused"
                      ? ["resume", "cancel"]
                      : ["scheduled", "sending"].includes(c.state)
                        ? ["pause", "cancel"]
                        : []
                  ).map((action) => (
                    <Form
                      key={action}
                      onSubmit={async (d) => {
                        if (
                          action === "cancel" &&
                          !window.confirm("Cancel the remaining deliveries?")
                        )
                          return;
                        const at = field(d, "at");
                        try {
                          await post(
                            "/engagement/campaigns/" + c.id + "/action",
                            {
                              action,
                              at: at
                                ? Math.floor(new Date(at).getTime() / 1000)
                                : null,
                            },
                            tenant,
                          );
                        } catch (reason) {
                          if (
                            !(reason instanceof ApiError) ||
                            reason.status !== 409
                          )
                            throw reason;
                          reload();
                          await refresh();
                          onConflict(
                            reason.message === "Invalid campaign transition"
                              ? "The campaign changed before this action could be applied. Check its current status."
                              : reason.message,
                          );
                          return;
                        }
                        reload();
                        await refresh();
                      }}
                    >
                      {action === "schedule" && (
                        <Field
                          label="Optional new start time"
                          name="at"
                          type="datetime-local"
                          required={false}
                        />
                      )}
                      <button>
                        {action[0].toUpperCase() + action.slice(1)} campaign
                      </button>
                    </Form>
                  ))}
                {attribution.result?.matches
                  .filter((m) => m.campaign_id === c.id)
                  .map((m) => (
                    <p key={m.invoice}>
                      Order {m.invoice} · {money(m.net_minor)}
                    </p>
                  ))}
              </article>
            ))}
            <small>{attribution.result?.method || attribution.error}</small>
          </>
        )}
      </div>
    </Panel>
  );
}
export function Sandbox({
  tenant,
  state,
  version,
  refresh,
}: { tenant: string; state: string; version: number } & Refresh) {
  return (
    <>
      {(state === "disabled" ? ["configure"] : ["authorize", "disable"]).map(
        (action) => (
          <Form
            key={action}
            onSubmit={async () => {
              if (
                action === "disable" &&
                !window.confirm(
                  "Disable the sandbox and cancel all pending jobs?",
                )
              )
                return;
              await post("/engagement/settings", { action, version }, tenant);
              await refresh();
            }}
          >
            <button>
              {action === "configure"
                ? "Configure local messaging"
                : action === "disable"
                  ? "Disable sandbox"
                  : state === "configured"
                    ? "Authorize sandbox"
                    : "Reauthorize sandbox"}
            </button>
          </Form>
        ),
      )}
    </>
  );
}
export function ReceiptQueue({ tenant, id }: { tenant: string; id: string }) {
  const [status, set] = useState("");
  return (
    <details>
      <summary>Test delivery</summary>
      <Form
        onSubmit={async (d) => {
          const result = await post<{ state: string }>(
            "/engagement/receipts/" + id + "?channel=" + field(d, "channel"),
            {},
            tenant,
          );
          set(result.state);
        }}
      >
        <label className="field">
          Receipt channel
          <select name="channel">
            <option>email</option>
            <option>sms</option>
            <option>whatsapp</option>
          </select>
        </label>
        <button>Queue local test</button>
      </Form>
      <p role="status">{status}</p>
    </details>
  );
}
import { WalletOffer } from "./sponsored";

type Reward = Policy & {
  id: string;
  merchant: string;
  balance: number;
  review_url: string;
  preferences: Record<string, boolean>;
  blocked: { channel: string; purpose: string }[];
  messages: { id: string; title: string }[];
};
export function Rewards() {
  const { result: items, error, reload } = useRemote<Reward[]>("/rewards");
  const [message, set] = useState("");
  return (
    <Panel title="My rewards">
      <div className="engagement">
        <Form
          onSubmit={async (d) => {
            await post("/rewards/claim", { code: field(d, "code") });
            reload();
          }}
        >
          <Field
            label="One-time code from the merchant"
            name="code"
            autoComplete="off"
          />
          <button>Link rewards</button>
        </Form>
        {error && <p role="alert">{error}</p>}
        {items?.map((r) => {
          const path = "/rewards/" + r.id;
          const save = async (body: unknown) => {
            await post(path + "/preferences", body);
            reload();
          };
          return (
            <article key={r.id}>
              <h3>
                {r.merchant} · {r.balance} points
              </h3>
              <Offers policy={r} />
              <WalletOffer
                id={r.id}
                key={[
                  r.id,
                  r.preferences.marketing,
                  JSON.stringify(r.blocked),
                ].join(":")}
              />
              {Object.entries(r.preferences).map(([purpose, enabled]) => (
                <Form
                  key={purpose}
                  onSubmit={() => save({ purpose, granted: !enabled })}
                >
                  <button>
                    {enabled ? "Withdraw" : "Allow"}{" "}
                    {purpose.replaceAll("_", " ")}
                  </button>
                </Form>
              ))}
              <details>
                <summary>Block a channel</summary>
                <p>
                  Channel blocks remain in place even if you grant general
                  permission later.
                </p>
                <Form
                  onSubmit={(d) =>
                    save({
                      channel: field(d, "channel"),
                      purpose: field(d, "purpose"),
                      granted: false,
                    })
                  }
                >
                  <label className="field">
                    Purpose
                    <select name="purpose">
                      <option value="marketing">Marketing</option>
                      <option value="receipt_delivery">Receipt delivery</option>
                    </select>
                  </label>
                  <label className="field">
                    Channel
                    <select name="channel">
                      {["local", "email", "sms", "whatsapp", "push"].map(
                        (c) => (
                          <option key={c}>{c}</option>
                        ),
                      )}
                    </select>
                  </label>
                  <button>Block channel</button>
                </Form>
              </details>
              {r.blocked.map((b) => (
                <small key={b.channel + b.purpose}>
                  Blocked · {b.purpose} · {b.channel}
                </small>
              ))}
              {!!r.messages.length && (
                <p>
                  Opening an offer lets the merchant match orders placed in the
                  next seven days.
                </p>
              )}
              {r.messages.map((m) => (
                <Form
                  key={m.id}
                  onSubmit={async () =>
                    set(
                      (
                        await post<{ message: string }>(
                          path + "/open/" + m.id,
                          {},
                        )
                      ).message,
                    )
                  }
                >
                  <button>Open {m.title}</button>
                </Form>
              ))}
              <details>
                <summary>Send private feedback</summary>
                <Form
                  onSubmit={async (d) => {
                    await post(path + "/feedback", {
                      score: Number(d.get("score")),
                      comment: field(d, "comment"),
                    });
                    set("Feedback saved.");
                  }}
                >
                  <Field
                    label="Rating from 1 to 5"
                    name="score"
                    type="number"
                    min={1}
                    max={5}
                  />
                  <Field
                    label="Comment"
                    name="comment"
                    required={false}
                    maxLength={500}
                  />
                  <button>Save feedback</button>
                </Form>
              </details>
              <p>
                <a
                  target="_blank"
                  rel="noopener noreferrer"
                  href={r.review_url}
                >
                  Find this merchant on Maps to leave a public review
                </a>
              </p>
              <Form
                onSubmit={async () => {
                  if (
                    window.confirm(
                      "Remove the link and withdraw all rewards permissions? The merchant retains purchases, points and consent records.",
                    )
                  ) {
                    await api(path, { method: "DELETE" });
                    set("");
                    reload();
                  }
                }}
              >
                <button>Remove rewards link</button>
              </Form>
            </article>
          );
        })}
        <p role="status">{message}</p>
        <a href="/api/v1/account/export" download>
          Download account and rewards
        </a>
      </div>
    </Panel>
  );
}

type Coupon = {
  code: string;
  remaining: number;
  discount_minor: number;
  minimum_minor: number;
  tier: string;
  starts: number;
  expires: number;
  product_id: string;
  store_id: string;
};
type Policy = { balance: number; tier: string; coupons: Coupon[] };
function Offers({ policy }: { policy: Policy }) {
  return (
    <>
      <p>Tier · {policy.tier}</p>
      {policy.coupons.map((c) => (
        <details key={c.code}>
          <summary>
            {money(c.discount_minor)} off · {c.remaining} uses left
          </summary>
          <p>
            Minimum {money(c.minimum_minor)} · {c.tier} or higher · Expires{" "}
            {new Date(c.expires * 1000).toLocaleString()}
          </p>
          <p>
            Store {c.store_id.slice(-6)} · Product {c.product_id.slice(-6)} ·
            Cannot be combined with other discounts
          </p>
          <p className="reward-code">{c.code}</p>
        </details>
      ))}
    </>
  );
}
function LoyaltyTools({
  id,
  tenant,
  reload,
}: {
  id: string;
  tenant: string;
  reload: () => void;
}) {
  const path = "/loyalty/" + id;
  const {
    result: policy,
    error,
    reload: sync,
  } = useRemote<Policy>(path, tenant);
  const { result: stores } = useRemote<Details[]>("/stores", tenant);
  const { result: products } = useRemote<Details[]>("/products", tenant);
  const [keys, change] = useState<Record<string, string>>({});
  const [saved, set] = useState("");
  async function write(action: string, data: unknown) {
    const key = keys[action] || crypto.randomUUID();
    change((prev) => ({ ...prev, [action]: key }));
    const response = await api<{ code?: string }>(
      path + "/" + action,
      {
        method: "POST",
        body: JSON.stringify(data),
        headers: { "Idempotency-Key": key },
      },
      tenant,
    );
    change((prev) => ({ ...prev, [action]: "" }));
    set(response.code ? "Coupon issued." : "Balance updated.");
    sync();
    reload();
  }
  return (
    <details>
      <summary>Manage points and coupons</summary>
      {error && <p role="alert">{error}</p>}
      {policy && <Offers policy={policy} />}
      <p>
        Silver starts at 100 points and gold at 500. Adjustments and reasons are
        recorded permanently.
      </p>
      <Form
        onSubmit={async (d) => {
          const date = field(d, "expires");
          await write("adjust", {
            delta: Number(d.get("delta")),
            reason: field(d, "reason"),
            expires: date ? Math.floor(new Date(date).getTime() / 1000) : null,
          });
        }}
      >
        <Field
          label="Points to add or subtract"
          name="delta"
          type="number"
          min={-100000}
          max={100000}
        />
        <Field label="Adjustment reason" name="reason" minLength={3} />
        <Field
          label="Bonus expiry · optional"
          name="expires"
          type="datetime-local"
          required={false}
        />
        <button>Post adjustment</button>
      </Form>
      <Form
        onSubmit={async (d) => {
          await write("coupons", {
            store_id: field(d, "store"),
            product_id: field(d, "product"),
            discount_minor: Number(d.get("discount")),
            minimum_minor: Number(d.get("minimum")),
            limit: Number(d.get("limit")),
            tier: field(d, "tier"),
            starts: 0,
            expires: Math.floor(new Date(field(d, "expires")).getTime() / 1000),
          });
        }}
      >
        <label className="field">
          Coupon store
          <select name="store" required>
            {stores?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Coupon product
          <select name="product" required>
            {products?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <Field
          label="Discount in paise"
          name="discount"
          type="number"
          min={1}
        />
        <Field
          label="Minimum basket in paise"
          name="minimum"
          type="number"
          min={0}
          defaultValue={0}
        />
        <Field
          label="Maximum uses"
          name="limit"
          type="number"
          min={1}
          max={100}
          defaultValue={1}
        />
        <label className="field">
          Minimum tier
          <select name="tier">
            <option>member</option>
            <option>silver</option>
            <option>gold</option>
          </select>
        </label>
        <Field label="Coupon expiry" name="expires" type="datetime-local" />
        <button>Issue coupon</button>
      </Form>
      <p role="status">{saved}</p>
    </details>
  );
}
