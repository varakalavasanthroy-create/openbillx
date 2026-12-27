"use client";

import { useState, useEffect } from "react";
import { api, type Profile } from "../../api";
import { Panel } from "../../ui";
import type { components } from "../../../../../packages/api-client/schema";

type Status = components["schemas"]["AdminStatus"];
type Modules = Status["modules"];
type Kind = Modules["available"][number];

const labels: Record<Kind, string> = {
  restaurant: "Restaurant and kitchen",
  pharmacy: "Pharmacy records",
  electronics: "Electronics records",
  clothing: "Clothing records",
  services: "Service records",
  retail_media: "Retail media records",
};

export default function Administration() {
  const [status, setStatus] = useState<Status>();
  const [tenant, setTenant] = useState("");
  const [business, setBusiness] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [revision, refresh] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    const hash = location.hash.slice(1);
    const reload = () => refresh((r) => r + 1);
    window.addEventListener("hashchange", reload);
    setError("");
    setMessage("");
    setStatus(undefined);
    setTenant("");
    setBusiness("");
    async function load() {
      const me = await api<Profile>("/me", { signal: c.signal });
      const owner = me.memberships.find(
        (r) => r.tenant_id === hash && r.role === "owner",
      );
      if (!owner)
        throw new Error(
          "Choose an owner account and open administration from Settings.",
        );
      const result = await api<Status>(
        "/admin/status",
        { signal: c.signal },
        hash,
      );
      if (!c.signal.aborted) {
        setBusiness(owner.business);
        setTenant(hash);
        setStatus(result);
      }
    }
    load().catch((e) => {
      if (!c.signal.aborted) setError(e.message);
    });
    return () => {
      c.abort();
      window.removeEventListener("hashchange", reload);
    };
  }, [revision]);
  async function change(kind: Kind, enabled: boolean) {
    if (!status || busy || !tenant) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const modules = await api<Modules>(
        "/admin/modules/" + kind,
        {
          method: "PUT",
          body: JSON.stringify({ enabled, revision: status.modules.revision }),
        },
        tenant,
      );
      if (location.hash.slice(1) !== tenant) return;
      setStatus({ ...status, modules });
      setMessage(labels[kind] + (enabled ? " enabled." : " disabled."));
    } catch (e) {
      if (location.hash.slice(1) === tenant)
        setError(
          e instanceof Error ? e.message : "Could not change module settings.",
        );
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="admin-page">
      <a href="/">← Back to OpenBillX</a>
      <div className="page-heading">
        <div>
          <p className="eyebrow">{business || "Owner access"}</p>
          <h1>Merchant administration</h1>
        </div>
        <button disabled={busy} onClick={() => refresh((r) => r + 1)}>
          Refresh
        </button>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!error && !status && <p role="status">Checking your access…</p>}
      {status && (
        <>
          <Panel title="Business status">
            <dl className="business-status">
              {Object.entries({
                Stores: status.stores,
                Memberships: status.members,
                "Pending lifecycle events": status.pending_lifecycle_events,
                Database: status.latest_schema
                  ? "Up to date"
                  : "Update required",
              }).map(([key, value]) => (
                <div key={key}>
                  <dt>{key}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </Panel>
          <Panel title="Optional modules">
            <p>
              These controls apply to every store in this business. Disabling a
              module hides its records and preserves their history. Close active
              tickets before disabling the kitchen.
            </p>
            <p>
              Records are local. These controls cannot send messages, prescribe
              medicines, publish ads or collect payments.
            </p>
            <ul className="module-settings">
              {status.modules.available.map((kind) => {
                const active = status.modules.enabled.includes(kind);
                return (
                  <li key={kind}>
                    <span>{labels[kind]}</span>
                    <button
                      role="switch"
                      aria-label={labels[kind]}
                      aria-checked={active}
                      disabled={busy}
                      onClick={() => change(kind, !active)}
                    >
                      {active ? "Enabled" : "Disabled"}
                    </button>
                  </li>
                );
              })}
            </ul>
            <p role="status">{message}</p>
          </Panel>
        </>
      )}
    </main>
  );
}
