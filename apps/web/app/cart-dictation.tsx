"use client";

import { useEffect, useRef, useState } from "react";
import type { Product } from "./api";

type Recognizer = {
  processLocally: boolean;
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: (event: {
    results: { isFinal: boolean; 0: { transcript: string } }[];
  }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  start: () => void;
  abort: () => void;
};
type Engine = {
  new (): Recognizer;
  available?: (settings: {
    langs: string[];
    processLocally: true;
  }) => Promise<string>;
};

const counts = [
  "one",
  "two",
  "three",
  "four",
  "five",
  "six",
  "seven",
  "eight",
  "nine",
  "ten",
];
const clean = (s: string) =>
  s.normalize("NFKC").trim().toLowerCase().replace(/\s+/g, " ");
const fallback =
  "On-device English speech is unavailable. Type a product name or code.";
export function CartDictation({
  products,
  cart,
  update,
}: {
  products: Product[];
  cart: Record<string, string>;
  update: (next: Record<string, string>) => void;
}) {
  const [query, setQuery] = useState(""),
    [amount, setAmount] = useState("1"),
    [id, choose] = useState(""),
    [message, notify] = useState(""),
    [busy, listening] = useState(false);
  const active = useRef<Recognizer | null>(null);
  const generation = useRef(0);
  const typed = useRef<HTMLInputElement>(null);
  const timeout = useRef<number | undefined>(undefined);
  const cancel = () => {
    generation.current++;
    window.clearTimeout(timeout.current);
    const old = active.current;
    active.current = null;
    old?.abort();
  };
  function stop(note: string) {
    cancel();
    listening(false);
    notify(note);
  }
  useEffect(() => {
    const leave = () => {
      if (document.hidden) stop("Listening stopped.");
    };
    document.addEventListener("visibilitychange", leave);
    return () => {
      document.removeEventListener("visibilitychange", leave);
      cancel();
    };
  }, []);
  async function start() {
    cancel();
    const run = generation.current;
    listening(true);
    notify("Checking for an installed English speech model…");
    const w = window as Window & {
      SpeechRecognition?: Engine;
      webkitSpeechRecognition?: Engine;
    };
    const Speech = w.SpeechRecognition ?? w.webkitSpeechRecognition;
    const lang = "en-IN";
    try {
      if (!window.isSecureContext || !Speech?.available) return stop(fallback);
      timeout.current = window.setTimeout(
        () => stop("Listening timed out. Type or try again."),
        20000,
      );
      const state = await Speech.available({
        langs: [lang],
        processLocally: true,
      });
      if (run !== generation.current) return;
      if (state !== "available") return stop(fallback);
      const rec = new Speech();
      if (!("processLocally" in rec)) return stop(fallback);
      rec.processLocally = true;
      if (rec.processLocally !== true) return stop(fallback);
      active.current = rec;
      rec.lang = lang;
      rec.continuous = false;
      rec.interimResults = false;
      rec.onresult = (e) => {
        if (active.current !== rec || !e.results[0]?.isFinal) return;
        const phrase = e.results[0][0].transcript
          .trim()
          .replace(/[.?!]$/, "")
          .slice(0, 120);
        const [first, ...rest] = clean(phrase).split(" ");
        const number = counts.indexOf(first) + 1;
        const hasCount =
          rest.length > 0 &&
          (number > 0 || /^\d{1,6}(\.\d{1,3})?$/.test(first));
        setQuery(hasCount ? rest.join(" ") : phrase);
        setAmount(hasCount ? String(number || first) : "1");
        choose("");
        stop(
          "Heard “" +
            phrase +
            "”. Check the product and quantity before adding.",
        );
        typed.current?.focus();
      };
      rec.onerror = (e) => {
        if (active.current === rec)
          stop(
            e.error === "not-allowed"
              ? "Microphone access denied. Type your order instead."
              : fallback,
          );
      };
      rec.onend = () => {
        if (active.current === rec)
          stop("No speech received. Type or try again.");
      };
      notify("Listening for one product…");
      rec.start();
    } catch {
      if (generation.current === run) stop(fallback);
    }
  }
  const term = clean(query);
  const matches = term
    ? products
        .flatMap((p) => {
          const values = [
            p.name,
            p.sku,
            p.barcode ?? "",
            p.variant ?? "",
            [p.variant_group, p.variant].join(" "),
          ].map(clean);
          const rank = values.includes(term)
            ? 0
            : values.some((x) => x.startsWith(term))
              ? 1
              : values.some((x) => x.includes(term))
                ? 2
                : -1;
          return rank < 0 ? [] : [{ p, rank }];
        })
        .sort((a, b) => a.rank - b.rank)
        .slice(0, 12)
    : [];
  const selected = matches.find(({ p }) => p.id === id)?.p;
  const total =
    Math.round(Number(cart[id] || 0) * 1000) +
    Math.round(Number(amount) * 1000);
  const enough =
    !!selected && total <= Math.round(Number(selected.stock) * 1000);
  const valid =
    enough && /^\d{1,6}(\.\d{1,3})?$/.test(amount) && Number(amount) > 0;
  function reset() {
    setQuery("");
    choose("");
    setAmount("1");
  }
  return (
    <details
      onToggle={(e) => {
        if (!e.currentTarget.open) {
          stop("");
          reset();
        }
      }}
    >
      <summary>Voice or typed order</summary>
      <p>
        Say a quantity and one product, such as “two milk”. Requires an
        installed English (India) speech model. Listening uses this device only.
        You can also type.
      </p>
      {busy ? (
        <button type="button" onClick={() => stop("Listening stopped.")}>
          Stop listening
        </button>
      ) : (
        <button type="button" onClick={() => void start()}>
          Use microphone for one item
        </button>
      )}
      <p role="status">{message}</p>
      <label className="field">
        Order text
        <input
          ref={typed}
          value={query}
          disabled={busy}
          maxLength={120}
          onChange={(e) => {
            setQuery(e.target.value);
            choose("");
            notify("");
          }}
        />
      </label>
      {term && (
        <p role="status">
          {matches.length
            ? "Choose a match and verify its unit. Only the first 12 matches appear."
            : "No matching products."}
        </p>
      )}
      {term && (
        <label className="field">
          Choose product and variant
          <select
            value={id}
            disabled={busy}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="">Select a product</option>
            {matches.map(({ p }) => (
              <option key={p.id} value={p.id}>
                {p.name} · {p.variant} · {p.sku} · {p.stock} {p.unit}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="field">
        Draft quantity
        <input
          type="number"
          min="0.001"
          step="0.001"
          value={amount}
          disabled={busy}
          onChange={(e) => setAmount(e.target.value)}
        />
      </label>
      {selected && !enough && (
        <p role="alert">The total exceeds available stock.</p>
      )}
      <button
        type="button"
        disabled={!valid || busy}
        onClick={() => {
          if (valid && selected) {
            update({ ...cart, [id]: String(total / 1000) });
            reset();
            notify("Added to cart. Review before checkout.");
          }
        }}
      >
        Add reviewed item
      </button>
      <button
        type="button"
        onClick={() => {
          stop("Draft discarded.");
          reset();
        }}
      >
        Discard draft
      </button>
    </details>
  );
}
