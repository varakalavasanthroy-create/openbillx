"use client";

import { useEffect, useState } from "react";
import { api } from "./api";
import { Form, Field, Panel, value } from "./ui";

type Status = {
  enabled: boolean;
  configured: boolean;
  backup_codes_remaining: number;
  recovery_expires: number | null;
};
type Codes = {
  setup_key?: string;
  backup_codes?: string[];
  recovery_key?: string;
};

export function CodeField({ required = false }: { required?: boolean }) {
  return (
    <Field
      label={
        required
          ? "Authenticator or backup code"
          : "Authenticator or backup code · if enabled"
      }
      name="code"
      type="password"
      required={required}
      autoComplete="one-time-code"
      maxLength={64}
    />
  );
}

export function Recover() {
  const [done, setDone] = useState(false);
  return (
    <details>
      <summary>Recover access with a saved key</summary>
      <Form
        onSubmit={async (data) => {
          await api("/auth/recover", {
            method: "POST",
            body: JSON.stringify(Object.fromEntries(data)),
          });
          setDone(true);
        }}
      >
        <Field
          label="Account email"
          name="email"
          type="email"
          autoComplete="email"
        />
        <Field
          label="Recovery key"
          name="recovery_key"
          type="password"
          autoComplete="off"
        />
        <CodeField />
        <Field
          label="New passphrase"
          name="password"
          type="password"
          minLength={12}
          maxLength={128}
          autoComplete="new-password"
        />
        <button className="button">Reset and revoke all sessions</button>
      </Form>
      {done && (
        <p role="status">
          Password reset. Sign in above with your new password and a fresh code
          if enabled.
        </p>
      )}
    </details>
  );
}

export function Protection() {
  const [status, setStatus] = useState<Status>();
  const [codes, setCodes] = useState<Codes>({});
  const [notice, setNotice] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    api<Status>("/auth/protection", { signal: controller.signal })
      .then(setStatus)
      .catch(() => {
        if (!controller.signal.aborted)
          setNotice("Unable to load security settings.");
      });
    return () => controller.abort();
  }, []);
  const act = (endpoint: string, message: string) => async (data: FormData) => {
    const response = await api<Codes>("/auth/" + endpoint, {
      method: "POST",
      body: JSON.stringify(Object.fromEntries(data)),
    });
    setCodes(response);
    setNotice(message);
    setStatus(await api<Status>("/auth/protection"));
  };
  const password = (
    <Field
      label="Verify your password"
      name="current_password"
      type="password"
      minLength={12}
      maxLength={128}
      autoComplete="current-password"
    />
  );
  return (
    <Panel title="Two-step sign-in and recovery">
      <div className="stack">
        {notice && <p role="status">{notice}</p>}
        {status && (
          <>
            <p>
              {status.enabled
                ? "Two-step sign-in is on. " +
                  status.backup_codes_remaining +
                  " backup codes remaining."
                : "Two-step sign-in is off."}
            </p>
            {codes.setup_key ? (
              <>
                <p>
                  Enter this key in your authenticator as a time-based account.
                  Confirm within ten minutes.
                </p>
                <code style={{ overflowWrap: "anywhere" }}>
                  {codes.setup_key}
                </code>
                <Form
                  onSubmit={act(
                    "authenticator/confirm",
                    "Two-step sign-in enabled. Other sessions have ended.",
                  )}
                >
                  {password}
                  <Field
                    label="Six-digit code"
                    name="code"
                    pattern="[0-9]{6}"
                    autoComplete="one-time-code"
                  />
                  <button className="primary">Confirm setup</button>
                </Form>
                <button onClick={() => setCodes({})}>Hide setup key</button>
              </>
            ) : (
              <>
                {(codes.recovery_key || codes.backup_codes) && (
                  <div className="stack">
                    <strong>
                      Save{" "}
                      {codes.recovery_key
                        ? "your recovery key"
                        : "your single-use backup codes"}{" "}
                      offline now. These are shown once.
                    </strong>
                    {(codes.backup_codes || [codes.recovery_key]).map((c) => (
                      <code style={{ overflowWrap: "anywhere" }} key={c}>
                        {c}
                      </code>
                    ))}
                    <button onClick={() => setCodes({})}>I saved them</button>
                  </div>
                )}
                {status.configured || status.enabled ? (
                  <details>
                    <summary>
                      {status.enabled
                        ? "Disable authenticator"
                        : "Set up an authenticator"}
                    </summary>
                    <Form
                      onSubmit={
                        status.enabled
                          ? act(
                              "authenticator/disable",
                              "Authenticator disabled. Other sessions have ended.",
                            )
                          : act("authenticator/start", "Setup started.")
                      }
                    >
                      {password}
                      {status.enabled && <CodeField required />}
                      <button>
                        {status.enabled
                          ? "Disable two-step sign-in"
                          : "Generate setup key"}
                      </button>
                    </Form>
                  </details>
                ) : (
                  <p>
                    The operator must configure the authenticator encryption key
                    first.
                  </p>
                )}
                <details>
                  <summary>Password recovery key</summary>
                  <p>
                    Creating a key replaces any existing key. It expires in one
                    year or on password change. Two-step sign-in still applies.
                  </p>
                  {status.recovery_expires && (
                    <p>
                      Current key expires{" "}
                      {new Date(
                        status.recovery_expires * 1000,
                      ).toLocaleDateString()}
                      .
                    </p>
                  )}
                  <Form onSubmit={act("recovery-key", "Recovery key created.")}>
                    {password}
                    {status.enabled && <CodeField required />}
                    <button>Generate recovery key</button>
                  </Form>
                </details>
              </>
            )}
          </>
        )}
      </div>
    </Panel>
  );
}
