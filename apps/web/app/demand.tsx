"use client";

import { useState } from "react";
import { api, money, type Product } from "./api";
import { value } from "./ui";

type Score = {
  mae: number;
  wape_bps: number | null;
  p90_absolute_error: number;
};
type Result = {
  target: string;
  through: string;
  days: number;
  metric: "gross_sales" | "quantity";
  unit: string;
  scale: number;
  automatic_order: false;
  limitations: string;
} & (
  | { state: "insufficient_history"; reason: string }
  | {
      state: "estimate";
      value: number;
      lower: number;
      upper: number;
      scores: Record<string, Score>;
      method: string;
      rolling_origins: number;
    }
);
const names: Record<string, string> = {
  prior_week: "Previous week",
  seven_day_mean: "Seven-day mean",
  weekday_smoothing: "Weekday smoothing",
};

export function DemandReview({
  store,
  tenant,
  products,
}: {
  store: string;
  tenant: string;
  products: Product[];
}) {
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [override, setOverride] = useState("");
  const display = (n: number) =>
    result?.metric === "gross_sales"
      ? money(n)
      : (n / 1000).toLocaleString("en-IN", { maximumFractionDigits: 3 }) +
        " " +
        result?.unit;
  return (
    <details className="report-options">
      <summary>Review a sales or demand estimate</summary>
      <p>
        Uses complete days at the selected store. Today's estimate cannot place
        a purchase order.
      </p>
      <form
        onChange={() => {
          setResult(undefined);
          setError("");
          setOverride("");
        }}
        onSubmit={async (e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          const sku = value(form, "sku");
          const metric = value(form, "metric");
          const q = new URLSearchParams({ store_id: store, metric });
          if (sku) q.set("product_id", sku);
          if (!sku && metric === "quantity") {
            setError("Select one product to estimate quantity.");
            return;
          }
          setBusy(true);
          setError("");
          setResult(undefined);
          setOverride("");
          try {
            setResult(await api<Result>("/analytics/demand?" + q, {}, tenant));
          } catch (e) {
            setError(
              e instanceof Error
                ? e.message
                : "Unable to calculate the estimate.",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <label className="field">
          Forecast product
          <select name="sku" disabled={busy}>
            <option value="">All products</option>
            {products.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} · {p.sku}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Measure
          <select name="metric" disabled={busy}>
            <option value="gross_sales">Gross sales</option>
            <option value="quantity">Units sold</option>
          </select>
        </label>
        <button disabled={busy}>
          {busy ? "Calculating…" : "Calculate estimate"}
        </button>
      </form>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {result && (
        <div className="forecast-review">
          {result.state === "insufficient_history" ? (
            <p role="status">
              Insufficient history · {result.days} days available.{" "}
              {result.reason}
            </p>
          ) : (
            <>
              <h3>
                Estimate for {result.target} · {display(result.value)}
              </h3>
              <p>
                Historical error range {display(result.lower)} to{" "}
                {display(result.upper)}. The lowest mean error came from{" "}
                {names[result.method]}.
              </p>
              <table>
                <caption>
                  Errors over {result.rolling_origins} daily forecasts ending{" "}
                  {result.through}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Method</th>
                    <th scope="col">Mean absolute error</th>
                    <th scope="col">Weighted error</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(result.scores).map(([method, score]) => (
                    <tr key={method}>
                      <th scope="row">{names[method]}</th>
                      <td>{display(score.mae)}</td>
                      <td>
                        {score.wape_bps === null
                          ? "Unavailable"
                          : (score.wape_bps / 100).toFixed(2) + "%"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
          <label className="field">
            Your planning figure ({result.unit})
            <input
              value={override}
              onChange={(e) => setOverride(e.target.value)}
              type="number"
              min={0}
              step={1 / result.scale}
            />
          </label>
          <p>
            This optional figure stays on this screen. {result.limitations}{" "}
            Holidays and festivals are not modeled.
          </p>
        </div>
      )}
    </details>
  );
}
