"use client";

import { useState } from "react";
import { Field, value, paise } from "./ui";

export function WalletFilters({
  query,
  onApply,
}: {
  query: string;
  onApply: (query: string) => void;
}) {
  const [error, setError] = useState("");
  const q = new URLSearchParams(query);
  const amount = (key: string) =>
    q.has(key) ? (Number(q.get(key)) / 100).toFixed(2) : "";
  return (
    <details className="wallet-filter">
      <summary>
        {query
          ? "Filters applied · change or clear"
          : "Filter and sort receipts"}
      </summary>
      <form
        key={query}
        onSubmit={(e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          const params = new URLSearchParams();
          try {
            for (const key of [
              "start",
              "end",
              "category",
              "source",
              "currency",
              "sort",
            ]) {
              const raw = value(data, key).trim();
              if (raw && (key !== "sort" || raw !== "newest"))
                params.set(key, key === "currency" ? raw.toUpperCase() : raw);
            }
            for (const key of ["min_minor", "max_minor"]) {
              if (value(data, key)) params.set(key, String(paise(data, key)));
            }
            if (
              params.get("start") &&
              params.get("end") &&
              value(data, "start") > value(data, "end")
            )
              throw new Error("Choose an end date on or after the start date.");
            if (
              params.has("min_minor") &&
              params.has("max_minor") &&
              Number(params.get("min_minor")) > Number(params.get("max_minor"))
            )
              throw new Error("The minimum amount exceeds the maximum.");
            if (
              (params.has("min_minor") ||
                params.has("max_minor") ||
                ["highest", "lowest"].includes(value(data, "sort"))) &&
              !params.has("currency")
            )
              throw new Error("Enter one currency code to compare amounts.");
            setError("");
            onApply(params.toString());
          } catch (e) {
            setError(e instanceof Error ? e.message : "Check the filters.");
          }
        }}
      >
        <p>
          Amounts use the original purchase total, before refunds. Enter a
          currency code to compare prices.
        </p>
        <div className="wallet-options">
          <Field
            label="Purchased from"
            type="date"
            name="start"
            defaultValue={q.get("start") || ""}
            required={false}
          />
          <Field
            label="Purchased through"
            type="date"
            name="end"
            defaultValue={q.get("end") || ""}
            required={false}
          />
          <Field
            label="Minimum amount"
            type="number"
            step="0.01"
            min={0}
            name="min_minor"
            defaultValue={amount("min_minor")}
            required={false}
          />
          <Field
            label="Maximum amount"
            type="number"
            step="0.01"
            min={0}
            name="max_minor"
            defaultValue={amount("max_minor")}
            required={false}
          />
          <Field
            label="Currency code"
            name="currency"
            placeholder="INR"
            defaultValue={q.get("currency") || ""}
            pattern="[a-zA-Z]{3}"
            maxLength={3}
            required={false}
          />
          <Field
            label="Filter by category"
            name="category"
            defaultValue={q.get("category") || ""}
            maxLength={60}
            required={false}
          />
          <label className="field">
            Receipt source
            <select name="source" defaultValue={q.get("source") || ""}>
              <option value="">All sources</option>
              <option value="manual">Personal entry</option>
              <option value="issuer">Merchant issued</option>
              <option value="reviewed_scan">Reviewed scan</option>
            </select>
          </label>
          <label className="field">
            Sort receipts
            <select name="sort" defaultValue={q.get("sort") || "newest"}>
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="merchant">Merchant name</option>
              <option value="highest">Highest amount</option>
              <option value="lowest">Lowest amount</option>
            </select>
          </label>
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <div className="receipt-pager">
          <button type="submit">Apply filters</button>
          <button
            className="text-button"
            type="reset"
            onClick={() => {
              setError("");
              onApply("");
            }}
          >
            Clear filters
          </button>
        </div>
      </form>
    </details>
  );
}
