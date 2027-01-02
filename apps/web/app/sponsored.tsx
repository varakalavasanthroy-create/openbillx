"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { Field, Form, Panel, value } from "./ui";
import { sendStockOrOfferRequest } from "./adjustments";

type Offer = {
  sponsor: string;
  terms: string;
  through: string;
  label: string;
  referral: string;
};
type Row = Offer & {
  id: string;
  state: string;
  served: number | null;
  referred: number | null;
};
type Permission = { eligible: boolean; granted: boolean; enabled: boolean };

export function SponsoredDesk({
  tenant,
  owner,
}: {
  tenant: string;
  owner: boolean;
}) {
  const [rows, setRows] = useState<Row[]>([]);
  const [message, notify] = useState("");
  const [version, reload] = useState(0);
  useEffect(() => {
    let active = true;
    api<Row[]>("/sponsored", {}, tenant).then(
      (data) => {
        if (active) {
          setRows(data);
          notify("");
        }
      },
      () => {
        if (active) notify("Could not load offers. Retry when connected.");
      },
    );
    return () => {
      active = false;
    };
  }, [version, tenant]);
  return (
    <Panel
      title="Sponsored offers"
      action={
        <button onClick={() => reload((x) => x + 1)}>Reload offers</button>
      }
    >
      {message && <p role="alert">{message}</p>}
      <details>
        <summary>Prepare a wallet offer</summary>
        <p>
          For linked rewards members who separately allow sponsored offers.
          Plain text only. Check sponsor rights, eligibility and terms before
          owner approval. One live offer at a time, up to 30 days.
        </p>
        <Form
          onSubmit={async (d) => {
            await sendStockOrOfferRequest(tenant, "/sponsored", {
              sponsor: value(d, "sponsor"),
              terms: value(d, "terms"),
              through: value(d, "through"),
            });
            reload((x) => x + 1);
          }}
        >
          <Field
            label="Sponsor name"
            name="sponsor"
            minLength={2}
            maxLength={60}
          />
          <Field
            label="Offer and eligibility terms"
            name="terms"
            minLength={8}
            maxLength={180}
          />
          <Field label="Offer valid through" type="date" name="through" />
          <button>Save sponsored draft</button>
        </Form>
      </details>
      <p>
        Latest 100 offers. Counts measure offers served, not purchases. Totals
        are rounded down to groups of five.
      </p>
      {rows.map((row) => (
        <article key={row.id}>
          <h3>
            {row.label} · {row.sponsor} · {row.state}
          </h3>
          <p>
            {row.terms} · Valid through {row.through} IST
          </p>
          <p>
            Served {row.served ?? "under 5"} · With referral{" "}
            {row.referred ?? "under 5"}
          </p>
          {owner && row.state !== "stopped" && (
            <Form
              onSubmit={async () => {
                await api(
                  "/sponsored/" + row.id + "/decision",
                  {
                    method: "POST",
                    body: JSON.stringify({
                      action: row.state === "draft" ? "approve" : "stop",
                    }),
                  },
                  tenant,
                );
                reload((x) => x + 1);
              }}
            >
              {row.state === "draft" && (
                <label>
                  <input type="checkbox" required /> I checked the sponsor and
                  eligibility terms
                </label>
              )}
              <button>
                {row.state === "draft"
                  ? "Approve sponsored offer"
                  : "Stop sponsored offer"}
              </button>
            </Form>
          )}
        </article>
      ))}
    </Panel>
  );
}

export function WalletOffer({ id }: { id: string }) {
  const path = "/sponsored/wallet/" + id;
  const [choice, setChoice] = useState<Permission>();
  const [offer, setOffer] = useState<Offer | null>(null);
  const [message, notify] = useState("");
  const run = useRef(0);
  const [version, reload] = useState(0);
  useEffect(() => {
    const hide = () => {
      run.current++;
      setOffer(null);
      setChoice(undefined);
      notify("");
    };
    const clear = () => {
      hide();
      if (navigator.onLine && !document.hidden) reload((x) => x + 1);
    };
    const token = ++run.current;
    if (navigator.onLine && !document.hidden)
      api<Permission>(path).then(
        (s) => {
          if (run.current === token) setChoice(s);
        },
        () => {
          if (run.current === token) notify("Offer preferences unavailable.");
        },
      );
    window.addEventListener("offline", clear);
    window.addEventListener("online", clear);
    document.addEventListener("visibilitychange", clear);
    return () => {
      run.current++;
      window.removeEventListener("offline", clear);
      window.removeEventListener("online", clear);
      document.removeEventListener("visibilitychange", clear);
    };
  }, [path, version]);
  return (
    <details
      onToggle={(e) => {
        if (!e.currentTarget.open) {
          setOffer(null);
          run.current++;
        } else {
          reload((x) => x + 1);
        }
      }}
    >
      <summary>Optional sponsored offers</summary>
      <p>
        Advertising in My rewards only. Requires local marketing permission and
        your separate choice below. We count requests and shared codes in
        aggregate. We keep a day stamp to limit offers to one per merchant per
        day. Sponsors receive no purchase or contact details. You can withdraw
        here at any time.
      </p>
      {message && <p role="status">{message}</p>}
      {choice && !choice.eligible && (
        <p>Local marketing is off. Sponsored offers are hidden.</p>
      )}
      {choice &&
        [
          ...(choice.granted ? [false] : []),
          ...(choice.eligible && !choice.enabled ? [true] : []),
        ].map((granted) => (
          <Form
            key={String(granted)}
            onSubmit={async () => {
              const token = ++run.current;
              setOffer(null);
              notify("");
              const state = await api<Permission>(path, {
                method: "PUT",
                body: JSON.stringify({ granted }),
              });
              if (token === run.current) setChoice(state);
            }}
          >
            <button>
              {granted ? "Allow sponsored offers" : "Withdraw sponsored offers"}
            </button>
          </Form>
        ))}
      {choice?.enabled && !offer && (
        <Form
          onSubmit={async (d) => {
            const token = ++run.current;
            notify("");
            const result = await api<{ offer: Offer | null }>(path + "/show", {
              method: "POST",
              body: JSON.stringify({
                referral: value(d, "referral").trim().toUpperCase(),
              }),
            });
            if (token !== run.current || document.hidden || !navigator.onLine)
              return;
            setOffer(result.offer);
            if (!result.offer) notify("No eligible offer available today.");
          }}
        >
          <Field
            label="Shared offer code (optional)"
            name="referral"
            required={false}
            maxLength={10}
          />
          <button>Show today's sponsored offer</button>
        </Form>
      )}
      {choice?.enabled && offer && (
        <aside aria-label="Sponsored offer">
          <h4>
            {offer.label} · {offer.sponsor}
          </h4>
          <p>{offer.terms}</p>
          <p>Valid through {offer.through} IST</p>
          <p>Share this public code with a friend · {offer.referral}</p>
        </aside>
      )}
    </details>
  );
}
