"use client";
import { useEffect, useState } from "react";
import { api, money } from "./api";
import { Panel, Field, Form, value } from "./ui";

type Answer = {
  metric: string;
  value: number;
  unit: string;
  as_of: string;
  limitations: string;
  filters: {
    issued_from: string;
    before: string;
    stores: string;
    timezone: string;
  };
};
export function Ask({ tenant }: { tenant: string }) {
  const [answer, setAnswer] = useState<Answer>();
  return (
    <Panel title="Ask about sales">
      <p>
        Try “Net sales today”, “Refunds yesterday” or “How many invoices in the
        last 7 days?”
      </p>
      <Form
        onSubmit={async (data) => {
          setAnswer(undefined);
          setAnswer(
            await api<Answer>(
              "/analytics/ask?question=" +
                encodeURIComponent(value(data, "question")),
              {},
              tenant,
            ),
          );
        }}
      >
        <Field label="Sales question" name="question" maxLength={96} />
        <button className="button">Get answer</button>
      </Form>
      {answer && (
        <div role="status" className="stack">
          <strong>
            {answer.metric} ·{" "}
            {answer.unit === "count" ? answer.value : money(answer.value)}
          </strong>
          <small>
            {answer.filters.issued_from.slice(0, 10)} to{" "}
            {new Date(answer.filters.before).toLocaleString("en-IN", {
              timeZone: answer.filters.timezone,
            })}{" "}
            · {answer.filters.timezone} · {answer.filters.stores} stores
          </small>
          <p>{answer.limitations}</p>
          <small>Updated {new Date(answer.as_of).toLocaleString()}</small>
        </div>
      )}
    </Panel>
  );
}

type Segment = {
  id: string;
  definition: { name: string; days: number };
  last_count: number;
  as_of: string;
};
type Result = {
  count: number;
  sample: {
    customer_id: string;
    recency_days: number;
    frequency: number;
    monetary_minor: number;
  }[];
};
export function Segments({ tenant }: { tenant: string }) {
  const [rows, setRows] = useState<Segment[]>([]);
  const [result, setResult] = useState<Result>();
  const [issue, setIssue] = useState("");
  useEffect(() => {
    const c = new AbortController();
    api<Segment[]>("/segments", { signal: c.signal }, tenant)
      .then((data) => {
        if (!c.signal.aborted) setRows(data);
      })
      .catch(() => {
        if (!c.signal.aborted)
          setIssue("Segments require access to all stores.");
      });
    return () => c.abort();
  }, [tenant]);
  return (
    <Panel title="Customer segments">
      <p>
        Count purchases with a positive balance after returns. Only customers
        linked to a sale are included. This preview grants no marketing consent.
      </p>
      <Form
        onSubmit={async (data) => {
          const body = {
            name: value(data, "name"),
            days: Number(value(data, "days")),
            rules: [
              {
                field: value(data, "metric"),
                operator: value(data, "comparison"),
                value: Number(value(data, "threshold")),
              },
            ],
          };
          const save = value(data, "mode") === "save";
          setResult(undefined);
          const dataOut = await api<Result>(
            save ? "/segments" : "/segments/preview",
            { method: "POST", body: JSON.stringify(body) },
            tenant,
          );
          setResult(dataOut);
          if (save) setRows(await api<Segment[]>("/segments", {}, tenant));
        }}
      >
        <Field name="name" label="Segment name" maxLength={80} />
        <Field
          name="days"
          label="Last days · India time"
          type="number"
          min="1"
          max="365"
          defaultValue="30"
        />
        <label className="field">
          Measure
          <select name="metric">
            <option value="frequency">Purchase count</option>
            <option value="recency_days">Days since purchase</option>
            <option value="monetary_minor">Net spend in paise</option>
          </select>
        </label>
        <label className="field">
          Condition
          <select name="comparison">
            <option value="at_least">At least</option>
            <option value="at_most">At most</option>
          </select>
        </label>
        <Field
          name="threshold"
          type="number"
          label="Threshold"
          min="0"
          defaultValue="2"
        />
        <label className="field">
          Action
          <select name="mode">
            <option value="preview">Preview once</option>
            <option value="save">Save this segment</option>
          </select>
        </label>
        <button className="button">Run segment</button>
      </Form>
      {result && (
        <div role="status">
          <strong>{result.count} matching customers</strong>
          {result.sample.map((m) => (
            <p key={m.customer_id}>
              {m.frequency} purchases · {money(m.monetary_minor)} · last visit{" "}
              {m.recency_days} days ago
            </p>
          ))}
        </div>
      )}
      {issue && <p role="alert">{issue}</p>}
      {rows.map((row) => (
        <div key={row.id} className="row">
          <div>
            <strong>
              {row.definition.name} · {row.last_count}
            </strong>
            <small>
              {row.definition.days} days ·{" "}
              {new Date(row.as_of).toLocaleString()}
            </small>
          </div>
          <button
            className="text-button"
            onClick={async () => {
              try {
                setIssue("");
                setResult(
                  await api<Result>(
                    "/segments/" + row.id + "/refresh",
                    { method: "POST" },
                    tenant,
                  ),
                );
                setRows(await api<Segment[]>("/segments", {}, tenant));
              } catch {
                setIssue(
                  "Could not refresh this segment. Try a shorter time window.",
                );
              }
            }}
          >
            Refresh
          </button>
        </div>
      ))}
    </Panel>
  );
}
