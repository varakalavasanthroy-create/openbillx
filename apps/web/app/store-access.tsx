"use client";
import { useEffect, useState } from "react";
import { api, Store } from "./api";
import { Panel, Field, Form, value } from "./ui";

type Staff = {
  id: string;
  email: string;
  role: string;
  store_ids: string[] | null;
};

export function StoreAccess({
  tenant,
  stores,
}: {
  tenant: string;
  stores: Store[];
}) {
  const [staff, setStaff] = useState<Staff[]>([]);
  const [notice, setNotice] = useState("");
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    api<Staff[]>("/memberships", { signal: controller.signal }, tenant)
      .then((rows) => setStaff(rows.filter((row) => row.role !== "owner")))
      .catch((reason) => {
        if (!controller.signal.aborted) setError(reason.message);
      });
    return () => controller.abort();
  }, [tenant]);
  function choices(ids: string[] | null) {
    return stores.map((store) => (
      <label key={store.id}>
        <input
          type="checkbox"
          name="stores"
          value={store.id}
          defaultChecked={ids?.includes(store.id) ?? stores.length === 1}
        />{" "}
        {store.name}
      </label>
    ));
  }
  return (
    <Panel title="Staff and store access">
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      <Form
        key={stores.length}
        onSubmit={async (data) => {
          setToken("");
          const store_ids = data.getAll("stores");
          if (!store_ids.length) throw new Error("Select at least one store.");
          const invite = await api<{ token: string }>(
            "/invitations",
            {
              method: "POST",
              body: JSON.stringify({
                email: value(data, "email"),
                role: value(data, "role"),
                store_ids,
              }),
            },
            tenant,
          );
          setToken(invite.token);
        }}
      >
        <Field name="email" label="New staff email" type="email" />
        <label className="field">
          Staff role
          <select name="role">
            {["cashier", "inventory", "manager", "accountant", "support"].map(
              (role) => (
                <option key={role}>{role}</option>
              ),
            )}
          </select>
        </label>
        {choices(null)}
        <button type="submit">Create invitation</button>
      </Form>
      {token && (
        <div>
          <p>Share this one-time code privately. It expires in 24 hours.</p>
          <input readOnly aria-label="Invitation code" value={token} />
          <button onClick={() => setToken("")}>Hide code</button>
        </div>
      )}
      {staff.map((member) => (
        <Form
          key={member.id + JSON.stringify(member.store_ids) + stores.length}
          onSubmit={async (data) => {
            const store_ids = data.getAll("stores").map(String);
            if (
              !store_ids.length &&
              !confirm("Remove access to every store for " + member.email + "?")
            )
              throw new Error("Store access was not changed.");
            await api(
              "/memberships/" + member.id + "/stores",
              { method: "PUT", body: JSON.stringify({ store_ids }) },
              tenant,
            );
            setStaff((rows) =>
              rows.map((row) =>
                row.id === member.id ? { ...row, store_ids } : row,
              ),
            );
            setNotice("Store assignments saved for " + member.email);
          }}
        >
          <strong>
            {member.email} · {member.role}
          </strong>
          {choices(member.store_ids)}
          <button type="submit">Save store access</button>
        </Form>
      ))}
    </Panel>
  );
}
