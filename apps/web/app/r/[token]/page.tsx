"use client";
import { use, useEffect, useState } from "react";
import { api, Invoice, money } from "../../api";
import { Form, Field, value } from "../../ui";

const labels = {
  en: [
    "Your digital receipt",
    "Subtotal",
    "GST",
    "Total",
    "Download PDF",
    "Print",
  ],
  hi: [
    "आपकी डिजिटल रसीद",
    "उप-योग",
    "जीएसटी",
    "कुल",
    "पीडीएफ डाउनलोड करें",
    "प्रिंट करें",
  ],
  te: ["మీ డిజిటల్ రసీదు", "ఉప మొత్తం", "జీఎస్టీ", "మొత్తం", "PDF డౌన్‌లోడ్ చేయండి", "ప్రింట్ చేయండి"],
  ta: [
    "உங்கள் டிஜிட்டல் ரசீது",
    "கூட்டுத்தொகை",
    "ஜிஎஸ்டி",
    "மொத்தம்",
    "PDF பதிவிறக்கவும்",
    "அச்சிடு",
  ],
};
export default function Receipt({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = use(params);
  const [language, setLanguage] = useState<keyof typeof labels>("en");
  const [paper, setPaper] = useState("80");
  const words = labels[language];
  const [data, setData] = useState<{
      snapshot: Invoice["snapshot"];
      payment_status: string;
      refunded_minor: number;
    } | null>(null),
    [error, setError] = useState(""),
    [message, setMessage] = useState("");
  useEffect(() => {
    api<typeof data>("/receipts/" + token)
      .then((r) => {
        setData(r);
        setLanguage(r?.snapshot.template?.language ?? "en");
        setPaper(r?.snapshot.template?.paper ?? "80");
      })
      .catch((reason) => setError(reason.message));
  }, [token]);
  return (
    <main className="public-receipt">
      <a className="wordmark" href="/">
        ◈ openbillx
      </a>
      {error ? (
        <p role="alert" className="error">
          {error}
        </p>
      ) : data ? (
        <article className="receipt-paper" data-width={paper}>
          <label className="field no-print">
            Receipt language
            <select
              value={language}
              onChange={(event) =>
                setLanguage(event.target.value as keyof typeof labels)
              }
            >
              <option value="en">English</option>
              <option value="hi">हिन्दी</option>
              <option value="te">తెలుగు</option>
              <option value="ta">தமிழ்</option>
            </select>
          </label>
          <p className="eyebrow" lang={language}>
            {words[0]}
          </p>
          <h1>{data.snapshot.merchant}</h1>
          <p>
            {data.snapshot.number}
            <br />
            {data.snapshot.issued_on}
          </p>
          <div className="receipt-lines">
            {data.snapshot.lines.map((line, index) => (
              <div key={index}>
                <span>
                  {line.quantity} × {line.name}{" "}
                  {line.warranty_months && (
                    <small> · {line.warranty_months} months warranty</small>
                  )}
                  {line.reverse_charge && (
                    <small>
                      {" "}
                      · Buyer tax {money(line.buyer_tax_minor ?? 0)}
                    </small>
                  )}
                  {line.batch && (
                    <small>
                      {" "}
                      · Batch {line.batch} · {line.expires_on}
                    </small>
                  )}
                </span>
                <strong>{money(line.total_minor)}</strong>
              </div>
            ))}
          </div>
          {data.snapshot.template?.footer && (
            <p>{data.snapshot.template.footer}</p>
          )}
          <div className="totals">
            <div>
              <span lang={language}>{words[1]}</span>
              <span>{money(data.snapshot.subtotal_minor)}</span>
            </div>
            <div>
              <span lang={language}>{words[2]}</span>
              <span>{money(data.snapshot.tax_minor)}</span>
            </div>
            <div className="total">
              <strong lang={language}>{words[3]}</strong>
              <strong>{money(data.snapshot.total_minor)}</strong>
            </div>
          </div>
          <p className="tag">
            {data.refunded_minor
              ? "Refund recorded"
              : data.payment_status.replaceAll("_", " ")}
          </p>
          <div className="stack">
            <button
              className="primary full"
              onClick={async () => {
                try {
                  await api("/wallet/claim", {
                    method: "POST",
                    body: JSON.stringify({ token }),
                  });
                  setMessage("Saved to your wallet.");
                } catch (reason) {
                  setMessage(
                    reason instanceof Error
                      ? reason.message
                      : "Please sign in first.",
                  );
                }
              }}
            >
              Save to my wallet →
            </button>
            <a
              className="button full"
              href={
                "/api/v1/receipts/" +
                token +
                "/pdf?format=" +
                (paper === "a4" ? paper : paper + "mm")
              }
            >
              <span lang={language}>{words[4]} ↓</span>
            </a>
            <label className="field">
              Print width
              <select value={paper} onChange={(e) => setPaper(e.target.value)}>
                <option value="80">80 mm</option>
                <option value="58">58 mm</option>
                <option value="a4">A4</option>
              </select>
            </label>
            <button
              className="button full"
              lang={language}
              onClick={() => window.print()}
            >
              {words[5]}
            </button>
            <details>
              <summary>Request a GSTIN correction</summary>
              <Form
                onSubmit={async (data) => {
                  await api("/receipts/" + token + "/corrections", {
                    method: "POST",
                    body: JSON.stringify({
                      buyer_gstin: value(data, "gstin").toUpperCase(),
                    }),
                  });
                  setMessage(
                    "Submitted for merchant review. Your issued invoice is unchanged.",
                  );
                }}
              >
                <Field
                  label="Buyer GSTIN"
                  name="gstin"
                  minLength={15}
                  maxLength={15}
                />
                <button className="button full">Submit for review</button>
              </Form>
            </details>
            <a className="text-button" href="/">
              Open workspace or sign in
            </a>
          </div>
          {message && <p role="status">{message}</p>}
          <p className="fine-print">
            Keep this private link secure. The merchant can revoke or replace
            it.
          </p>
        </article>
      ) : (
        <p role="status">Opening receipt…</p>
      )}
    </main>
  );
}
