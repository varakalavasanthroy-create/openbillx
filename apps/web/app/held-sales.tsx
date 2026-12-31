import { useEffect, useState, useRef } from "react";
import { api, money, Sale, Totals } from "./api";
import { Panel } from "./ui";

type Draft = {
  id: string;
  revision: number;
  state: string;
  totals: Totals;
  cart: Sale;
  number?: string;
  receipt_token?: string;
};
export function HeldSales({
  tenant,
  store,
  sale,
  busy,
  setBusy,
  onSaved,
  onIssue,
}: {
  tenant: string;
  store: string;
  sale: Sale | null;
  busy: boolean;
  setBusy: (value: boolean) => void;
  onSaved: () => void;
  onIssue: (token: string) => void;
}) {
  const [rows, setRows] = useState<Draft[] | null>(null);
  const [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [saving, setSaving] = useState(false);
  const [reload, setReload] = useState(0);
  const retry = useRef<{ body: string; key: string } | null>(null);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    const controller = new AbortController();
    api<Draft[]>(
      "/pos/drafts?store_id=" + encodeURIComponent(store),
      { signal: controller.signal },
      tenant,
    )
      .then((data) => {
        if (!controller.signal.aborted) setRows(data);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => {
      mounted.current = false;
      controller.abort();
    };
  }, [tenant, store, reload]);
  async function apply(
    action: "hold" | "validate" | "issue" | "void",
    row?: Draft,
    reason?: string,
  ) {
    if (saving || busy) return;
    const body = JSON.stringify(
      row ? { action, revision: row.revision, reason } : sale,
    );
    if (!row && retry.current?.body !== body)
      retry.current = { body, key: crypto.randomUUID() };
    const key = row
      ? "draft-" + row.id + "-" + row.revision + "-" + action
      : retry.current!.key;
    setBusy(true);
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await api<Draft>(
        "/pos/drafts" + (row ? "/" + row.id : ""),
        { method: "POST", body, headers: { "Idempotency-Key": key } },
        tenant,
      );
      if (!mounted.current) return;
      if (!row) {
        retry.current = null;
        onSaved();
      }
      if (result.state === "issued") onIssue(result.receipt_token || "");
      setNotice(
        result.state === "issued"
          ? "Invoice " + result.number + " issued."
          : result.state === "validated"
            ? "Review the validated total and tender before issuing."
            : result.state === "voided"
              ? "Draft voided."
              : "Basket held. Stock is checked again at issue.",
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Check your connection.");
    } finally {
      setBusy(false);
      setSaving(false);
      setReload((n) => n + 1);
    }
  }
  return (
    <Panel title="Held baskets">
      <p className="fine-print">
        Your latest 50 open drafts here. Holding a basket does not reserve
        stock.
      </p>
      <button disabled={!sale || busy || saving} onClick={() => apply("hold")}>
        Hold current basket
      </button>
      {notice && <p role="status">{notice}</p>}
      {error && (
        <p role="alert" className="error">
          {error}{" "}
          <button
            onClick={() => {
              setError("");
              setReload((n) => n + 1);
            }}
          >
            Reload drafts
          </button>
        </p>
      )}
      {!error && rows === null && <p role="status">Loading drafts…</p>}
      {rows?.length === 0 && <p className="muted">No open drafts.</p>}
      {rows?.map((row) => (
        <article key={row.id} className="held-sale">
          <strong>
            {money(row.totals.total_minor)} · {row.state}
          </strong>
          <p>
            {row.cart.tender === "cash" ? "Cash" : "Unpaid"} ·{" "}
            {row.cart.customer_id ? "Customer attached" : "Walk-in"} ·{" "}
            {row.id.slice(-6)}
          </p>
          <ul>
            {row.totals.lines.map((line) => (
              <li key={line.product_id}>
                {line.quantity} × {line.name} · {money(line.total_minor)}
              </li>
            ))}
          </ul>
          {row.state === "draft" ? (
            <button
              disabled={busy || saving}
              onClick={() => apply("validate", row)}
            >
              Validate basket
            </button>
          ) : (
            <button
              className="primary"
              disabled={busy || saving}
              onClick={() => apply("issue", row)}
            >
              {row.cart.tender === "cash"
                ? "Confirm cash and issue"
                : "Issue held unpaid invoice"}
            </button>
          )}
          <details>
            <summary>Void draft</summary>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                void apply(
                  "void",
                  row,
                  String(new FormData(event.currentTarget).get("reason")),
                );
              }}
            >
              <label className="field">
                Reason
                <input required minLength={3} maxLength={160} name="reason" />
              </label>
              <button disabled={busy || saving}>Confirm void</button>
            </form>
          </details>
        </article>
      ))}
    </Panel>
  );
}
