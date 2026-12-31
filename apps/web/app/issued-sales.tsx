"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { components } from "../../../packages/api-client/schema";
import { api, ApiError } from "./api";

type Line = components["schemas"]["IssuedSale"];
type Dimension = "issued_on" | "store_id" | "sku";
type Range = { start: string; end: string; local: boolean };
const pageSize = 10;
const rupees = new Intl.NumberFormat("en-IN");
function format(amount: bigint) {
  return (
    "₹" +
    rupees.format(amount / 100n) +
    "." +
    String(amount % 100n).padStart(2, "0")
  );
}

function compare(lines: Line[], by: Dimension) {
  type Bucket = {
    id: string;
    label: string;
    numbers: Set<string>;
    lines: Line[];
    gross: bigint;
    tax: bigint;
  };
  const groups = new Map<string, Bucket>();
  for (const line of lines) {
    const id = line[by];
    let group = groups.get(id);
    if (!group) {
      group = {
        id,
        label: by === "store_id" ? line.store : id,
        numbers: new Set(),
        lines: [],
        gross: 0n,
        tax: 0n,
      };
      groups.set(id, group);
    }
    group.numbers.add(line.number);
    group.lines.push(line);
    group.gross += BigInt(line.gross_minor);
    group.tax += BigInt(line.tax_minor);
  }
  const rows = Array.from(groups.values()).sort((a, b) =>
    by === "issued_on"
      ? b.id.localeCompare(a.id)
      : a.gross === b.gross
        ? a.label.localeCompare(b.label)
        : a.gross > b.gross
          ? -1
          : 1,
  );
  const max = rows.reduce(
    (top, row) => (row.gross > top ? row.gross : top),
    0n,
  );
  return { rows, max };
}

function Pages({
  page,
  total,
  change,
  name,
}: {
  page: number;
  total: number;
  change: (page: number) => void;
  name: string;
}) {
  if (total <= pageSize) return null;
  return (
    <div className="sales-pages">
      <button disabled={!page} onClick={() => change(page - 1)}>
        Previous {name}
      </button>
      <span role="status">
        Page {page + 1} of {Math.ceil(total / pageSize)}
      </span>
      <button
        disabled={(page + 1) * pageSize >= total}
        onClick={() => change(page + 1)}
      >
        Next {name}
      </button>
    </div>
  );
}

function Comparison({ lines }: { lines: Line[] }) {
  const [by, setBy] = useState<Dimension>("issued_on");
  const [page, setPage] = useState(0);
  const [detailPage, setDetailPage] = useState(0);
  const [selected, setSelected] = useState<string>();
  const { rows, max } = useMemo(() => compare(lines, by), [lines, by]);
  const detail = rows.find((row) => row.id === selected);
  function change(page: number) {
    setPage(page);
    setSelected(undefined);
    setDetailPage(0);
  }
  const names = { issued_on: "Issue date", store_id: "Store", sku: "SKU" };
  return (
    <div className="stack">
      <label>
        Group issued sales by
        <select
          value={by}
          onChange={(event) => {
            setBy(event.target.value as Dimension);
            change(0);
          }}
        >
          <option value="issued_on">Issue date</option>
          <option value="store_id">Store</option>
          <option value="sku">SKU</option>
        </select>
      </label>
      <div
        className="table-scroll"
        tabIndex={0}
        role="region"
        aria-label="Issued sales comparison"
      >
        <table>
          <thead>
            <tr>
              <th scope="col">{names[by]}</th>
              <th scope="col">Gross sales</th>
              <th scope="col">Invoices</th>
              <th scope="col">Tax</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(page * pageSize, (page + 1) * pageSize).map((row) => (
              <tr key={row.id}>
                <th scope="row">
                  <button
                    aria-label={"Invoices for " + row.label}
                    aria-expanded={detail === row}
                    onClick={() => {
                      setSelected(detail === row ? undefined : row.id);
                      setDetailPage(0);
                    }}
                  >
                    {row.label}
                  </button>
                </th>
                <td>
                  {format(row.gross)}
                  <div className="sales-track" aria-hidden="true">
                    <div
                      style={{
                        width:
                          (max ? Number((row.gross * 10000n) / max) / 100 : 0) +
                          "%",
                      }}
                    />
                  </div>
                </td>
                <td>{row.numbers.size}</td>
                <td>{format(row.tax)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pages page={page} total={rows.length} change={change} name="groups" />
      {detail && (
        <>
          <strong>Invoice lines for {detail.label}</strong>
          <div
            className="table-scroll"
            tabIndex={0}
            role="region"
            aria-label="Matching invoice lines"
          >
            <table>
              <thead>
                <tr>
                  {[
                    "Invoice",
                    "Issue date",
                    "Store",
                    "SKU",
                    "Product",
                    "Quantity",
                    "Tax",
                    "Gross",
                  ].map((label) => (
                    <th scope="col" key={label}>
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {detail.lines
                  .slice(detailPage * pageSize, (detailPage + 1) * pageSize)
                  .map((line, index) => (
                    <tr key={index}>
                      <th scope="row">{line.number}</th>
                      <td>{line.issued_on}</td>
                      <td>{line.store}</td>
                      <td>{line.sku}</td>
                      <td>{line.product}</td>
                      <td>
                        {line.quantity} {line.unit}
                      </td>
                      <td>{format(BigInt(line.tax_minor))}</td>
                      <td>{format(BigInt(line.gross_minor))}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <Pages
            page={detailPage}
            total={detail.lines.length}
            change={setDetailPage}
            name="lines"
          />
        </>
      )}
    </div>
  );
}

function Results({ tenant, query }: { tenant: string; query: string }) {
  const [lines, setLines] = useState<Line[]>();
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const request = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    request.current = controller;
    api<Line[]>(
      "/reports/issued-lines?" + query,
      { signal: controller.signal },
      tenant,
    )
      .then((result) => {
        if (!controller.signal.aborted) setLines(result);
      })
      .catch((reason) => {
        if (!controller.signal.aborted)
          setFailure(
            reason instanceof ApiError
              ? reason.message
              : "Could not load issued sales.",
          );
      });
    return () => controller.abort();
  }, [tenant, query, attempt]);

  async function download(format: "json" | "csv" | "pdf") {
    const signal = request.current?.signal;
    if (!signal || signal.aborted) return;
    setBusy(true);
    try {
      const body = JSON.stringify({
        ...Object.fromEntries(new URLSearchParams(query)),
        format,
      });
      const job =
        format === "csv"
          ? null
          : await api<{ id: string }>(
              "/reports/exports",
              {
                method: "POST",
                signal,
                body,
                headers: { "Idempotency-Key": crypto.randomUUID() },
              },
              tenant,
            );
      const response = await fetch(
        job
          ? "/api/v1/reports/exports/" + job.id + "/download"
          : "/api/v1/reports/issued-lines.csv?" + query,
        {
          signal,
          credentials: "same-origin",
          cache: "no-store",
          headers: {
            "X-Tenant": tenant,
            ...(job ? { "Content-Type": "application/json" } : {}),
          },
          ...(job ? { method: "POST", body } : {}),
        },
      );
      if (
        !response.ok ||
        !response.headers
          .get("Content-Type")
          ?.startsWith(format === "csv" ? "text/csv" : "application/" + format)
      )
        throw new Error();
      const blob = await response.blob();
      if (signal.aborted) return;
      const link = document.createElement("a");
      const url = URL.createObjectURL(blob);
      link.href = url;
      link.download = "issued-sales." + format;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch {
      if (!signal.aborted) {
        setLines(undefined);
        setFailure(
          "Export failed. Reload the report to check access and try again.",
        );
      }
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }
  if (failure)
    return (
      <div role="alert">
        {failure}{" "}
        <button
          onClick={() => {
            setFailure("");
            setAttempt((n) => n + 1);
          }}
        >
          Retry issued sales
        </button>
      </div>
    );
  if (!lines) return <p role="status">Loading issued sales…</p>;
  if (!lines.length)
    return <p role="status">No issued sales match these filters.</p>;
  return (
    <>
      <Comparison lines={lines} />
      <p className="sales-download">
        <button disabled={busy} onClick={() => download("csv")}>
          {busy ? "Preparing report…" : "Export all matching lines"}
        </button>
        <button disabled={busy} onClick={() => download("json")}>
          Export JSON
        </button>{" "}
        <button disabled={busy} onClick={() => download("pdf")}>
          Export PDF
        </button>
      </p>
      <small>
        PDF and JSON jobs expire after ten minutes. Save downloads securely. The
        CSV includes all matching invoices at download time, across all pages.
        Amounts are in paise.
      </small>
    </>
  );
}

export function IssuedSales({
  tenant,
  range,
  store,
}: {
  tenant: string;
  range: Range;
  store: string;
}) {
  const [open, setOpen] = useState(false);
  const [sku, setSku] = useState("");
  const query = new URLSearchParams();
  if (range.start) query.set("start", range.start);
  if (range.end) query.set("end", range.end);
  if (range.local) query.set("store_id", store);
  if (sku) query.set("sku", sku);
  return (
    <details
      className="report-options issued-sales"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>Compare issued sales</summary>
      <p className="sales-description">
        Gross sales include tax and unpaid invoices, before returns. Select a
        row to see matching invoice lines.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          setSku(
            String(new FormData(event.currentTarget).get("sku") ?? "").trim(),
          );
        }}
      >
        <label>
          Exact SKU
          <input name="sku" maxLength={80} placeholder="All products" />
        </label>
        <button>Apply SKU</button>
      </form>
      {sku && <p role="status">Showing SKU {sku}</p>}
      {open &&
        (range.local && !store ? (
          <p role="status">Select a store to compare sales.</p>
        ) : (
          <Results
            key={query.toString()}
            query={query.toString()}
            tenant={tenant}
          />
        ))}
    </details>
  );
}
