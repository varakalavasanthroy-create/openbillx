"use client";

import { useEffect, useRef, useState } from "react";
import { api, type Store } from "./api";
import { Field, Form, Panel, value } from "./ui";
import type { components } from "../../../packages/api-client/schema";

type Profile = components["schemas"]["TenantDetails"];
type Device = components["schemas"]["DeviceDetails"];
type Enrollment = components["schemas"]["Enrollment"];
type Refresh = () => Promise<void>;

function useWrite(tenant?: string) {
  // Keep the same key after a lost response. Only the in-flight form holds the request.
  const pending = useRef<{ body: string; key: string } | null>(null);
  return async function write<T>(method: string, path: string, data?: object) {
    const body = JSON.stringify([method, path, data]);
    if (pending.current?.body !== body)
      pending.current = { body, key: crypto.randomUUID() };
    const attempt = pending.current;
    const result = await api<T>(
      path,
      {
        method,
        headers: { "Idempotency-Key": attempt.key },
        body: data && JSON.stringify(data),
      },
      tenant,
    );
    if (pending.current === attempt) pending.current = null;
    return result;
  };
}

function names(data: FormData) {
  return {
    business: value(data, "business"),
    organization: value(data, "organization"),
  };
}

export function NewBusiness({ refresh }: { refresh: Refresh }) {
  const write = useWrite();
  const [notice, setNotice] = useState("");
  return (
    <details className="engagement">
      <summary>Create a separate business</summary>
      <p>
        This creates a new owner workspace. Staff, stock and sales stay separate
        from other businesses.
      </p>
      <Form
        onSubmit={async (data) => {
          setNotice("");
          const result = await write<Profile>("POST", "/tenants", {
            ...names(data),
            store: { name: value(data, "branch") },
          });
          await refresh();
          setNotice(result.business + " is available in this account.");
        }}
      >
        <Field name="organization" label="New organization" maxLength={160} />
        <Field name="business" label="Business display name" maxLength={160} />
        <Field name="branch" label="First location" maxLength={120} />
        <button className="button">Create business</button>
      </Form>
      {notice && <p role="status">{notice}</p>}
    </details>
  );
}

function BusinessProfile({
  tenant,
  refresh,
}: {
  tenant: string;
  refresh: Refresh;
}) {
  const [profile, setProfile] = useState<Profile>();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const write = useWrite(tenant);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    api<Profile>("/tenants/" + tenant, { signal: controller.signal }, tenant)
      .then((row) => {
        if (!controller.signal.aborted) setProfile(row);
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(reason.message);
      });
    return () => controller.abort();
  }, [tenant, retry]);
  return (
    <Panel title="Business profile">
      {error && <p role="alert">{error}</p>}
      {profile ? (
        <Form
          key={profile.revision}
          onSubmit={async (data) => {
            setNotice("");
            const row = await write<Profile>("PATCH", "/tenants/" + tenant, {
              ...names(data),
              revision: profile.revision,
            });
            setProfile(row);
            await refresh();
            setNotice(
              "Business profile updated. Issued invoices keep their original details.",
            );
          }}
        >
          <Field
            name="organization"
            label="Organization name"
            maxLength={160}
            defaultValue={profile.organization}
          />
          <Field
            name="business"
            label="Display name for new invoices"
            maxLength={160}
            defaultValue={profile.business}
          />
          <button className="button">Save business profile</button>
        </Form>
      ) : (
        !error && <p role="status">Loading profile…</p>
      )}
      <div className="stack">
        {notice && <p role="status">{notice}</p>}
        <button
          className="text-button"
          onClick={() => {
            setProfile(undefined);
            setNotice("");
            setRetry(retry + 1);
          }}
        >
          Reload business profile
        </button>
      </div>
    </Panel>
  );
}

const pageSize = 10;

function Devices({ tenant, stores }: { tenant: string; stores: Store[] }) {
  const [devices, setDevices] = useState<Device[]>([]);
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [code, setCode] = useState<Enrollment>();
  const write = useWrite(tenant);
  const first = page * pageSize;
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setDevices([]);
    setError("");
    api<Device[]>(
      "/devices?offset=" + first + "&limit=" + (pageSize + 1),
      { signal: controller.signal },
      tenant,
    )
      .then((result) => {
        if (!controller.signal.aborted) setDevices(result);
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [tenant, first, refresh]);
  useEffect(() => {
    if (!code) return;
    const clear = () => setCode(undefined);
    const timer = window.setTimeout(
      clear,
      Math.min(300000, Math.max(0, code.device.expires_at * 1000 - Date.now())),
    );
    document.addEventListener("visibilitychange", clear);
    window.addEventListener("pagehide", clear);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", clear);
      window.removeEventListener("pagehide", clear);
    };
  }, [code]);
  function reload() {
    setPage(0);
    setRefresh((n) => n + 1);
  }
  function show(result: Enrollment) {
    if (result.pairing_token && !document.hidden) setCode(result);
    else
      setNotice(
        "Registration recorded. If you lost the code, issue a new one.",
      );
    reload();
  }
  async function change(row: Device, revoke: boolean) {
    const confirmText = revoke
      ? "Revoke access permanently for " + row.label + "?"
      : "Issue a new code for " +
        row.label +
        "? The previous code or connection will stop working.";
    if (!window.confirm(confirmText)) return;
    setBusy(true);
    setCode(undefined);
    setError("");
    setNotice("");
    try {
      if (revoke) {
        await write("DELETE", "/devices/" + row.id);
        setNotice(row.label + " access revoked.");
        reload();
      } else
        show(await write<Enrollment>("POST", "/devices/" + row.id + "/rotate"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Please try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack engagement">
      <p>
        A paired device can read the name and ID of its assigned store. Checkout
        and customer records require a separate staff sign-in.
      </p>
      <Form
        onSubmit={async (data) => {
          setCode(undefined);
          setNotice("");
          setError("");
          setBusy(true);
          try {
            show(
              await write<Enrollment>("POST", "/devices", {
                label: value(data, "label"),
                store_id: value(data, "store"),
              }),
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <Field
          name="label"
          label="Device label"
          placeholder="Front counter"
          maxLength={80}
        />
        <label className="field">
          Assigned location
          <select name="store" required defaultValue="">
            <option value="" disabled>
              Select location
            </option>
            {stores.map((row) => (
              <option key={row.id} value={row.id}>
                {row.name}
              </option>
            ))}
          </select>
        </label>
        <button className="button" disabled={busy || !stores.length}>
          Register device
        </button>
      </Form>
      {code?.pairing_token && (
        <div className="stack">
          <p role="status">
            Pair {code.device.label} within five minutes. Share this code only
            with the intended device. It disappears when you leave.
          </p>
          <Field
            name="pairing"
            label="One-time pairing code"
            readOnly
            value={code.pairing_token}
            autoComplete="off"
            onFocus={(event: React.FocusEvent<HTMLInputElement>) =>
              event.target.select()
            }
          />
          <button className="text-button" onClick={() => setCode(undefined)}>
            Hide pairing code
          </button>
        </div>
      )}
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
      {loading ? (
        <p role="status">Loading devices…</p>
      ) : (
        !error && devices.length === 0 && <p>No devices registered.</p>
      )}
      {devices.slice(0, pageSize).map((row) => (
        <article key={row.id} className="device-row">
          <div>
            <strong>{row.label}</strong>
            <p>
              {stores.find((s) => s.id === row.store_id)?.name ??
                "Assigned store"}{" "}
              · {row.state}
            </p>
          </div>
          {row.state !== "revoked" && (
            <div>
              <button
                className="text-button"
                disabled={busy}
                onClick={() => change(row, false)}
              >
                Issue new code
              </button>
              <button
                className="text-button danger"
                disabled={busy}
                onClick={() => change(row, true)}
              >
                Revoke device
              </button>
            </div>
          )}
        </article>
      ))}
      <div className="device-row">
        {page > 0 && (
          <button
            disabled={busy || loading}
            className="text-button"
            onClick={() => setPage(page - 1)}
          >
            Previous devices
          </button>
        )}
        <button
          className="text-button"
          disabled={busy || loading}
          onClick={() => {
            setCode(undefined);
            reload();
          }}
        >
          Refresh devices
        </button>
        {devices.length > pageSize && (
          <button
            disabled={busy || loading}
            className="text-button"
            onClick={() => setPage(page + 1)}
          >
            Next devices
          </button>
        )}
      </div>
    </div>
  );
}

export function BusinessSettings({
  tenant,
  stores,
  refresh,
}: {
  tenant: string;
  stores: Store[];
  refresh: Refresh;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="split-layout">
      <BusinessProfile tenant={tenant} refresh={refresh} />
      <Panel title="Store devices">
        <div className="stack">
          <button
            className="button"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? "Close device manager" : "Manage devices"}
          </button>
          {open && <Devices tenant={tenant} stores={stores} />}
        </div>
      </Panel>
    </div>
  );
}
