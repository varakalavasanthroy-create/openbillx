import { SponsoredDesk } from "../sponsored";
import { Segments } from "../insights";
import {
  CampaignCalendar,
  CampaignReview,
  DirectoryPanel,
} from "../engagement";
import { Form, Field, Panel, Empty, value } from "../ui";
import { api, money } from "../api";
import type { ActiveSession } from "../hooks/useSession";

type Props = {
  session: Pick<
    ActiveSession,
    | "profile"
    | "view"
    | "tenant"
    | "customers"
    | "campaigns"
    | "setNotice"
    | "setError"
    | "accountId"
    | "scope"
    | "role"
    | "canManage"
    | "tell"
    | "refresh"
    | "mutate"
  >;
};

export function CrmLoyaltyTab({ session }: Props) {
  const {
    profile,
    view,
    tenant,
    customers,
    campaigns,
    setNotice,
    setError,
    accountId,
    scope,
    role,
    canManage,
    tell,
    refresh,
    mutate,
  } = session;

  return (
    <>
      {view === "Customers" && (
        <div className="split-layout">
          <Panel title="Customer directory">
            <div className="rows">
              {customers.map((row) => (
                <div className="row" key={row.id}>
                  <span className="avatar">{row.name[0]}</span>
                  <div>
                    <strong>{row.name}</strong>
                    <small>
                      {row.contact || "No contact details"} ·{" "}
                      {row.purchases} purchases{" "}
                      {row.segment &&
                        " · " + row.segment.replaceAll("_", " ")}
                    </small>
                  </div>
                  <div className="right">
                    {row.points !== null && (
                      <strong>{row.points} pts</strong>
                    )}
                    {row.net_spend_minor !== undefined && (
                      <small>
                        Net spend {money(row.net_spend_minor)}
                        {row.last_purchase_on &&
                          " · Last purchase " + row.last_purchase_on}
                      </small>
                    )}
                    {canManage && (
                      <>
                        {[true, false].map((granted) => (
                          <button
                            key={String(granted)}
                            onClick={async () => {
                              if (
                                !window.confirm(
                                  granted
                                    ? "Record this customer’s explicit marketing opt-in?"
                                    : "Withdraw this customer’s marketing permission?",
                                )
                              )
                                return;
                              try {
                                await mutate("/consents", {
                                  customer_id: row.id,
                                  purpose: "marketing",
                                  granted,
                                  policy_version: "operator-v1",
                                });
                                setNotice("Consent choice recorded.");
                              } catch (reason) {
                                tell(reason);
                              }
                            }}
                          >
                            {granted
                              ? "Record consent"
                              : "Withdraw consent"}
                          </button>
                        ))}
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
            {canManage && <Segments key={tenant} tenant={tenant} />}
            {!customers.length && (
              <Empty>
                Add customers when they choose to share their details.
              </Empty>
            )}
          </Panel>
          <Panel title="Add customer">
            <Form
              onSubmit={async (data) => {
                await mutate("/customers", {
                  name: value(data, "name"),
                  contact: value(data, "contact"),
                  tags: value(data, "tags"),
                });
                await refresh();
              }}
            >
              <Field label="Name" name="name" />
              <Field
                label="Email or phone · optional"
                name="contact"
                required={false}
              />
              <Field label="Tags · optional" name="tags" required={false} />
              <p className="fine-print">
                Creating a profile leaves marketing consent pending.
              </p>
              <button className="primary full">Add customer</button>
            </Form>
          </Panel>
          {(canManage || role === "support") && (
            <DirectoryPanel
              key={tenant + role}
              tenant={tenant}
              owner={role === "owner"}
              support={role === "support"}
              refresh={refresh}
            />
          )}
        </div>
      )}
      {view === "Campaigns" && (
        <div className="split-layout">
          <Panel title="Local previews">
            <div className="rows">
              {campaigns.map((row) => (
                <div className="campaign" key={row.id}>
                  <div>
                    <strong>{row.title}</strong>
                    <small>
                      {row.status.replaceAll("_", " ")} ·{" "}
                      {row.audience.replaceAll("_", " ")}
                    </small>
                  </div>
                  <p>{row.message}</p>
                  <p>
                    Up to {row.recipient_cap} recipients
                    {row.scheduled_at
                      ? " · Available from " +
                        new Date(row.scheduled_at * 1000).toLocaleString()
                      : ""}
                  </p>
                  {!row.reviewed && (
                    <>
                      {row.status !== "paused" && (
                        <CampaignReview
                          tenant={tenant}
                          id={row.id}
                          refresh={refresh}
                        />
                      )}
                      <Form
                        onSubmit={async () => {
                          await api(
                            "/campaigns/" +
                              row.id +
                              "/state?state=" +
                              (row.status === "paused"
                                ? "resume"
                                : "pause"),
                            { method: "POST" },
                            tenant,
                          );
                          await refresh();
                        }}
                      >
                        <button>
                          {row.status === "paused"
                            ? "Resume previews"
                            : "Pause previews"}
                        </button>
                      </Form>
                      <button
                        className="button"
                        onClick={async () => {
                          try {
                            const result = await api<{
                              local_previews: number;
                            }>(
                              "/campaigns/" + row.id + "/preview-send",
                              { method: "POST" },
                              tenant,
                            );
                            setNotice(
                              result.local_previews +
                                " local previews created. Live messages sent 0.",
                            );
                            await refresh();
                          } catch (reason) {
                            tell(reason);
                          }
                        }}
                      >
                        Create eligible previews
                      </button>
                    </>
                  )}
                </div>
              ))}
            </div>
            {!campaigns.length && (
              <Empty>Create a campaign to preview your message.</Empty>
            )}
          </Panel>
          <Panel title="New campaign">
            <Form
              onSubmit={async (data) => {
                await mutate("/campaigns", {
                  title: value(data, "title"),
                  message: value(data, "message"),
                  channel: value(data, "channel"),
                  audience: value(data, "audience"),
                  scheduled_at: value(data, "scheduled")
                    ? Math.floor(
                        new Date(value(data, "scheduled")).getTime() / 1000,
                      )
                    : null,
                  recipient_cap: Number(value(data, "cap")),
                });
                await refresh();
              }}
            >
              <label className="field">
                Test channel
                <select name="channel">
                  {["local", "email", "sms", "whatsapp", "push"].map(
                    (c) => (
                      <option key={c}>{c}</option>
                    ),
                  )}
                </select>
              </label>
              <Field label="Campaign title" name="title" />
              <Field
                label="Recipient limit"
                name="cap"
                type="number"
                min={1}
                max={10000}
                defaultValue={1000}
              />
              <Field
                label="Allow manual previews from · local time"
                name="scheduled"
                type="datetime-local"
                required={false}
              />
              <label className="field">
                Audience
                <select name="audience">
                  <option value="all">All eligible customers</option>
                  <option value="high_value">
                    High value · ₹1,000 or more
                  </option>
                  <option value="regular">
                    Regular · 2 or more purchases
                  </option>
                  <option value="new">New · 1 purchase</option>
                  <option value="lapsed">Lapsed · over 90 days</option>
                  <option value="no_purchase">No purchases</option>
                </select>
              </label>
              <small>
                Returns reduce spend. Lapsed takes priority, then high
                value, then frequency.
              </small>
              <label className="field">
                Message
                <textarea name="message" required maxLength={1000} />
              </label>
              <p className="fine-print">
                Enable local messaging in Integrations before scheduling.
                Every channel runs in the local sandbox.
              </p>
              <button className="primary full">Save campaign</button>
            </Form>
          </Panel>
          <SponsoredDesk
            key={tenant}
            tenant={tenant}
            owner={role === "owner"}
          />
          <CampaignCalendar
            onConflict={(message) => {
              if (
                accountId.current === profile.user.id &&
                scope.current.tenant === tenant &&
                scope.current.view === view
              )
                setError(message);
            }}
            key={
              tenant +
              JSON.stringify(
                campaigns.map((c) => [c.id, c.status, c.reviewed]),
              )
            }
            tenant={tenant}
            owner={role === "owner"}
            refresh={refresh}
          />
        </div>
      )}
    </>
  );
}
