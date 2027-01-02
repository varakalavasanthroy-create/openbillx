"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";

type Evidence = {
  value: string | number | null;
  confidence: number | null;
  reason: string | null;
  box: { left: number; top: number; width: number; height: number } | null;
};

export function DocumentTools({
  id,
  state,
  onChange,
}: {
  id: string;
  state: string;
  onChange: () => Promise<void>;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [url, setUrl] = useState("");
  const [fields, setFields] = useState<[string, Evidence][]>([]);
  const active = useRef<AbortController | null>(null);
  function clear() {
    active.current?.abort();
    setUrl("");
    setFields([]);
    setBusy(false);
  }
  useEffect(
    () => () => {
      active.current?.abort();
    },
    [],
  );
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url],
  );
  useEffect(() => {
    const hide = () => {
      if (document.hidden) clear();
    };
    document.addEventListener("visibilitychange", hide);
    return () => document.removeEventListener("visibilitychange", hide);
  }, []);
  const base = "/documents/" + id;
  async function show() {
    setBusy(true);
    setError("");
    const ac = new AbortController();
    active.current = ac;
    const signal = ac.signal;
    try {
      const { ticket } = await api<{ ticket: string }>(base + "/access", {
        method: "POST",
        signal,
      });
      const result = await fetch("/api/v1" + base + "/preview", {
        method: "POST",
        body: JSON.stringify({ ticket }),
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        signal,
      });
      if (!result.ok)
        throw new Error("Preview unavailable. Request a new preview.");
      const blob = await result.blob();
      if (!signal.aborted) setUrl(URL.createObjectURL(blob));
      const evidence = await api<Record<string, unknown>>(
        base + "/extraction",
        { signal },
      ).catch(() => null);
      if (!signal.aborted && evidence)
        setFields(
          Object.entries(evidence).filter(
            (pair): pair is [string, Evidence] =>
              !!pair[1] && typeof pair[1] === "object" && "value" in pair[1],
          ),
        );
    } catch (e) {
      if (!signal.aborted)
        setError(e instanceof Error ? e.message : "Preview unavailable.");
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }
  async function remove() {
    if (
      !confirm(
        "Remove this private file and its extracted text? Your saved purchase stays in your wallet.",
      )
    )
      return;
    clear();
    setBusy(true);
    try {
      await api(base, { method: "DELETE" });
      await onChange();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Removal failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="document-tools">
      {["imported", "review_required"].includes(state) && (
        <button
          className="text-button"
          disabled={busy}
          onClick={() => (url ? clear() : show())}
        >
          {url ? "Hide preview" : "Preview private copy"}
        </button>
      )}
      <button className="text-button" disabled={busy} onClick={remove}>
        Remove file
      </button>
      {url && (
        <>
          <img
            src={url}
            alt="Private receipt for comparison with scanned values"
          />
          {fields.length > 0 && (
            <details>
              <summary>Check recognized fields</summary>
              <p>
                Amounts are in minor units. Percentages report the lowest word
                confidence on the line. Verify all values.
              </p>
              <dl>
                {fields.map(([name, item]) => (
                  <div key={name}>
                    <dt>{name.replaceAll("_", " ")}</dt>
                    <dd>
                      {item.value ?? item.reason?.replaceAll("_", " ")}
                      {item.confidence != null
                        ? " · " + Math.round(item.confidence) + "%"
                        : ""}
                    </dd>
                  </div>
                ))}
              </dl>
            </details>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
