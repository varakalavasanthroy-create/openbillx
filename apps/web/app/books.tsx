import { useState } from "react";
import { api, money } from "./api";
import { Panel } from "./ui";

type Values = Record<string, number>;
type Report = {
  through: string;
  offset: number;
  entry_count: number;
  balanced: boolean;
  statements: {
    assets: Values;
    liabilities: Values;
    net_revenue_minor: number;
    profit_before_stock_adjustments_minor: number;
    stock_adjustments_minor: number;
    unclassified_residual_minor: number;
  };
  cash_basis: Values;
  controls: Values;
  ledger: {
    source: string;
    posted_ist: string;
    account: string;
    debit_minor: number;
    credit_minor: number;
    running_debit_minor: number;
  }[];
};
function ValuesList({ items }: { items: Values }) {
  return (
    <dl className="ledger-measures">
      {Object.entries(items).map(([key, v]) => (
        <div key={key}>
          <dt>{key.replace(/_minor$/, "").replaceAll("_", " ")}</dt>
          <dd>{money(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Books({ tenant }: { tenant: string }) {
  const today = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Kolkata",
  }).format(new Date());
  const [date, setDate] = useState(today),
    [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function read(offset = 0, download = false) {
    setError("");
    setBusy(true);
    const path = "/accounting/books?through=" + encodeURIComponent(date);
    try {
      if (download) {
        const response = await fetch("/api/v1" + path + "&export=csv", {
          headers: { "X-Tenant": tenant },
          cache: "no-store",
        });
        if (!response.ok)
          throw new Error(
            response.status === 413
              ? "Too many lines for one CSV. Use the paged ledger."
              : "Cannot download this report.",
          );
        const link = document.createElement("a");
        link.href = URL.createObjectURL(await response.blob());
        link.download = "ledger-" + date + ".csv";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      } else
        setReport(
          await api<Report>(path + "&limit=20&offset=" + offset, {}, tenant),
        );
    } catch (reason) {
      setReport(null);
      setError(
        reason instanceof Error ? reason.message : "Report unavailable.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <Panel title="Books by date">
      <p>
        All stores since opening, through the selected day in India. Today
        includes entries posted so far.
      </p>
      <label className="field">
        Through date · IST
        <input
          type="date"
          value={date}
          min="1900-01-01"
          max={today}
          disabled={busy}
          onChange={(e) => {
            setDate(e.target.value);
            setReport(null);
          }}
        />
      </label>
      <button disabled={busy || !date} onClick={() => read()}>
        View books
      </button>{" "}
      {report && (
        <button disabled={busy} onClick={() => read(0, true)}>
          Export books CSV
        </button>
      )}
      {busy && <p role="status">Preparing report…</p>}
      {error && <p role="alert">{error}</p>}
      {report && (
        <>
          <p role="status">
            {report.entry_count} ledger lines · {report.through} ·{" "}
            {report.balanced ? "Debits equal credits" : "Review imbalance"}
          </p>
          <h3>Accrual result</h3>
          <ValuesList
            items={{
              net_revenue: report.statements.net_revenue_minor,
              profit_before_stock_adjustments:
                report.statements.profit_before_stock_adjustments_minor,
              stock_adjustments: report.statements.stock_adjustments_minor,
              unclassified_residual:
                report.statements.unclassified_residual_minor,
            }}
          />
          <h3>Cash and bank movement</h3>
          <ValuesList items={report.cash_basis} />
          <details>
            <summary>Assets and liabilities</summary>
            <h4>Assets</h4>
            <ValuesList items={report.statements.assets} />
            <h4>Liabilities</h4>
            <ValuesList items={report.statements.liabilities} />
          </details>
          <details>
            <summary>Compare sales and stock</summary>
            <ValuesList items={report.controls} />
          </details>
          {report.ledger.length > 0 && (
            <>
              <div
                className="ledger-table"
                tabIndex={0}
                role="region"
                aria-label="Journal lines"
              >
                <table>
                  <thead>
                    <tr>
                      <th>Posted in India</th>
                      <th>Source</th>
                      <th>Account</th>
                      <th>Debit</th>
                      <th>Credit</th>
                      <th>Running debit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.ledger.map((r, i) => (
                      <tr key={i}>
                        <td>{r.posted_ist.slice(0, 19).replace("T", " ")}</td>
                        <td>{r.source}</td>
                        <td>{r.account.replaceAll("_", " ")}</td>
                        <td>{money(r.debit_minor)}</td>
                        <td>{money(r.credit_minor)}</td>
                        <td>{money(r.running_debit_minor)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <button
                disabled={busy || !report.offset}
                onClick={() => read(report.offset - 20)}
              >
                Previous entries
              </button>{" "}
              <button
                disabled={busy || report.offset + 20 >= report.entry_count}
                onClick={() => read(report.offset + 20)}
              >
                Next entries
              </button>
            </>
          )}
        </>
      )}
    </Panel>
  );
}
