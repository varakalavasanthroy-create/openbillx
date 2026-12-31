"use client";

import { useEffect, useState, useRef } from "react";
import { api, money } from "./api";
import { Field, Form, paise, value } from "./ui";

type Shift = {
  id: string;
  register: string;
  opening_minor: number;
  state: string;
  this_session: boolean;
  can_review: boolean;
  expected_minor?: number;
  cash_sales_minor?: number;
  paid_out_minor?: number;
  difference_minor?: number;
  counted_minor?: number;
  opened_at: string;
  note?: string;
  review_note?: string;
};
type Page = { active: Shift | null; rows: Shift[]; more: boolean };

export function RegisterShifts({
  tenant,
  store,
  manager,
}: {
  tenant: string;
  store: string;
  manager: boolean;
}) {
  const [page, setPage] = useState<Page | null>(null),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [offset, setOffset] = useState(0),
    [opened, setOpened] = useState(false),
    [version, reload] = useState(0);
  const pending = useRef(new Map<string, string>());
  useEffect(() => {
    // Load once on expansion. A second fetch could unmount a half-filled count.
    if (!opened) return;
    const controller = new AbortController();
    setError("");
    setPage(null);
    api<Page>(
      "/register-shifts?store_id=" +
        encodeURIComponent(store) +
        "&offset=" +
        offset,
      { signal: controller.signal },
      tenant,
    )
      .then((r) => {
        if (!controller.signal.aborted) setPage(r);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [store, tenant, offset, version, opened]);
  async function submit(path: string, data: object) {
    const body = JSON.stringify(data),
      retry = path + body;
    const key = pending.current.get(retry) ?? crypto.randomUUID();
    pending.current.set(retry, key);
    const result = await api<Shift>(
      "/register-shifts" + path,
      { method: "POST", body, headers: { "Idempotency-Key": key } },
      tenant,
    );
    pending.current.delete(retry);
    setNotice(
      result.state === "closed"
        ? "Count saved. Difference " + money(result.difference_minor ?? 0)
        : result.state === "open"
          ? "Shift opened."
          : "Supervisor review recorded.",
    );
    setOffset(0);
    reload((v) => v + 1);
  }
  function closeForm(s: Shift) {
    return (
      <Form
        onSubmit={async (d) =>
          submit("/" + s.id + "/close", {
            counted_minor: paise(d, "count"),
            note: value(d, "note"),
          })
        }
      >
        <Field
          label="Counted cash · INR"
          name="count"
          type="number"
          step=".01"
          min="0"
        />
        <Field
          label="Closing note"
          name="note"
          minLength={3}
          maxLength={300}
          required={!s.this_session}
        />
        <button>Close {s.register}</button>
      </Form>
    );
  }
  return (
    <details
      className="report-options register-panel"
      onToggle={(e) => {
        setOpened(e.currentTarget.open);
        if (!e.currentTarget.open) {
          setPage(null);
          setNotice("");
          setError("");
          setOffset(0);
        }
      }}
    >
      <summary>Cash register · {page?.active?.register ?? "Shifts"}</summary>
      <p>
        Cash sales and settled cash payouts count toward the shift open for this
        store and sign-in when they post. Sync queued sales before closing.
        Unpaid invoices do not change the drawer.
      </p>
      <button onClick={() => reload((v) => v + 1)}>Refresh shifts</button>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {!page && !error && <p role="status">Loading shifts…</p>}
      {page &&
        (page.active ? (
          <>
            <h3>Open · {page.active.register}</h3>
            <p>Opening cash {money(page.active.opening_minor)}</p>
            {closeForm(page.active)}
          </>
        ) : (
          <Form
            onSubmit={async (d) =>
              submit("", {
                store_id: store,
                register: value(d, "register"),
                opening_minor: paise(d, "opening"),
              })
            }
          >
            <div className="form-row">
              <Field name="register" label="Register name" maxLength={48} />
              <Field
                name="opening"
                label="Opening cash · INR"
                type="number"
                min="0"
                step=".01"
              />
            </div>
            <button>Open shift</button>
          </Form>
        ))}
      {page && (
        <>
          <h3>Shift history</h3>
          {!page.rows.length && <p>No shifts recorded for this store.</p>}
          {page.rows.map((s) => (
            <details key={s.id} className="shift-entry">
              <summary>
                {s.register} · {s.state} ·{" "}
                {new Date(s.opened_at).toLocaleString("en-IN", {
                  timeZone: "Asia/Kolkata",
                })}{" "}
                IST
              </summary>
              {s.expected_minor !== undefined && (
                <p>
                  Opening {money(s.opening_minor)} · Sales{" "}
                  {money(s.cash_sales_minor ?? 0)} · Paid out{" "}
                  {money(s.paid_out_minor ?? 0)} · Expected{" "}
                  {money(s.expected_minor)}
                </p>
              )}
              {s.counted_minor !== undefined && (
                <p>
                  Counted {money(s.counted_minor)} · Difference{" "}
                  {money(s.difference_minor ?? 0)}
                </p>
              )}
              {s.note && <p>Closing note · {s.note}</p>}
              {s.review_note && <p>Supervisor · {s.review_note}</p>}
              {s.state === "open" && manager && !s.this_session && (
                <>
                  <p>Closing another session requires a reason.</p>
                  {closeForm(s)}
                </>
              )}
              {s.can_review && (
                <Form
                  onSubmit={async (d) =>
                    submit("/" + s.id + "/review", { note: value(d, "review") })
                  }
                >
                  <Field
                    label="Review note"
                    name="review"
                    minLength={3}
                    maxLength={300}
                  />
                  <button>Record review</button>
                </Form>
              )}
            </details>
          ))}
          <div className="form-row">
            <button disabled={!offset} onClick={() => setOffset(offset - 20)}>
              Previous shifts
            </button>
            <button
              disabled={!page.more}
              onClick={() => setOffset(offset + 20)}
            >
              Next shifts
            </button>
          </div>
        </>
      )}
    </details>
  );
}
