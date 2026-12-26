"use client";

import { useEffect, useState, type FormEvent } from "react";
import { CodeField } from "./protection";
import { api } from "./api";
import { Field, Panel } from "./ui";

type Session = {
  id: string;
  created_at: string;
  expires_at: number;
  current: boolean;
};

const sessionDate = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

export function AccountSecurity() {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api<Session[]>("/auth/sessions", { signal: controller.signal })
      .then(setSessions)
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setError(
            reason instanceof Error
              ? reason.message
              : "Unable to load sessions.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, []);

  async function perform(action: () => Promise<void>, message: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(message);
      setSessions(await api<Session[]>("/auth/sessions"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Please try again.");
    } finally {
      setBusy(false);
    }
  }

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const next = data.get("new_password");
    if (next !== data.get("confirmation")) {
      setNotice("");
      setError("New passwords do not match.");
      return;
    }
    await perform(async () => {
      await api("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: data.get("current_password"),
          new_password: next,
          code: data.get("code"),
        }),
      });
      form.reset();
    }, "Password updated. Other sessions have ended.");
  }

  return (
    <Panel title="Account security">
      <div className="stack">
        {error && <p role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        <h3>Change password</h3>
        <form onSubmit={changePassword}>
          <fieldset disabled={busy}>
            <Field
              label="Current password"
              name="current_password"
              type="password"
              autoComplete="current-password"
              minLength={12}
              maxLength={128}
            />
            <Field
              label="New password"
              name="new_password"
              type="password"
              autoComplete="new-password"
              minLength={12}
              maxLength={128}
            />
            <Field
              label="Confirm new password"
              name="confirmation"
              type="password"
              autoComplete="new-password"
              minLength={12}
              maxLength={128}
            />
            <CodeField />
            <button type="submit" className="button">
              Change password
            </button>
          </fieldset>
        </form>
        <h3>Active sessions</h3>
        {loading && <p role="status">Loading sessions…</p>}
        <ul>
          {sessions.map((session) => (
            <li key={session.id}>
              Started {sessionDate.format(new Date(session.created_at))}
              {session.current ? (
                " · This session"
              ) : (
                <button
                  className="text-button"
                  disabled={busy}
                  onClick={() =>
                    void perform(async () => {
                      await api(`/auth/sessions/${session.id}`, {
                        method: "DELETE",
                      });
                    }, "Session ended.")
                  }
                >
                  End session
                </button>
              )}
            </li>
          ))}
        </ul>
        {sessions.some((session) => !session.current) && (
          <button
            className="button"
            disabled={busy}
            onClick={() =>
              void perform(async () => {
                await api("/auth/revoke-other-sessions", { method: "POST" });
              }, "Other sessions have ended.")
            }
          >
            End all other sessions
          </button>
        )}
        <p>
          <a href="/api/v1/account/export" download>
            Download account data
          </a>
        </p>
      </div>
    </Panel>
  );
}
