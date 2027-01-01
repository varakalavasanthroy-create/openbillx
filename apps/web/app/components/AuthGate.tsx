import { CodeField, Recover } from "../protection";
import { Form, Field, value } from "../ui";
import { api } from "../api";
import { signalSessionChanged, type Session } from "../hooks/useSession";

type Props = {
  session: Pick<
    Session,
    | "registering"
    | "setRegistering"
    | "error"
    | "loadProfile"
  >;
};

export function AuthGate({ session }: Props) {
  const { registering, setRegistering, error, loadProfile } = session;

  return (
    <main className="auth-shell">
      <section className="auth-story">
        <a className="wordmark" href="/">
          ◈ openbillx
        </a>
        <div>
          <p className="eyebrow">A little order. Every day.</p>
          <h1>
            Good business.
            <br />
            Better records.
          </h1>
          <p>
            A home for your store’s sales and your customers’ receipts. Built
            to keep the everyday simple.
          </p>
          <div className="paper">
            <span>YOUR NEXT CHAPTER</span>
            <strong>Every sale has a story.</strong>
            <div className="paper-rule" />
            <p>
              Keep the details.
              <br />
              Make room for what’s next.
            </p>
            <span>OPENBILLX · OPEN SOURCE</span>
          </div>
        </div>
        <p className="auth-footer">
          Independent software for independent businesses.
        </p>
      </section>
      <section className="auth-form">
        <div>
          <p className="eyebrow">Your daily workspace</p>
          <h2>{registering ? "Make yourself at home" : "Welcome back"}</h2>
          <p>
            {registering
              ? "Create your account to get started."
              : "Sign in to pick up where you left off."}
          </p>
          <details className="public-notice">
            <summary>About this service and your data</summary>
            <p>
              This private test site uses synthetic data. Keep real names,
              payment details and customer records out of the demo.
            </p>
            <p>
              Merchants record sales and stock. Customers can claim receipts
              in a separate wallet. A receipt link grants access to its holder
              until it expires or is revoked.
            </p>
            <p>
              Use Settings to export your data or request deletion. Financial
              retention and active legal holds can limit erasure. Marketing
              permission is separate from receipt delivery.
            </p>
          </details>
          <Form
            onSubmit={async (data) => {
              const token = registering ? value(data, "invite").trim() : "";
              if (token && value(data, "business"))
                throw new Error(
                  "Leave the business name empty when joining an existing store.",
                );
              await api(
                "/auth/" +
                  (token
                    ? "accept-invitation"
                    : registering
                      ? "register"
                      : "login"),
                {
                  method: "POST",
                  body: JSON.stringify({
                    email: value(data, "email"),
                    password: value(data, "password"),
                    ...(!registering ? { code: value(data, "code") } : {}),
                    ...(registering
                      ? {
                          name: value(data, "name"),
                          ...(token ? { token } : {}),
                          business: value(data, "business") || null,
                        }
                      : {}),
                  }),
                },
              );
              await loadProfile();
              signalSessionChanged();
            }}
          >
            {registering && (
              <>
                <Field label="Your name" name="name" autoComplete="name" />
                <Field
                  label="Staff invitation code · optional"
                  name="invite"
                  type="password"
                  required={false}
                  autoComplete="off"
                />
                <Field
                  label="Business name · optional for shoppers"
                  name="business"
                  required={false}
                />
              </>
            )}
            <Field
              label="Email address"
              name="email"
              type="email"
              autoComplete="email"
            />
            <Field
              label="Password · at least 12 characters"
              name="password"
              type="password"
              minLength={12}
              maxLength={128}
              autoComplete={registering ? "new-password" : "current-password"}
            />
            {!registering && <CodeField />}
            <button className="primary full">
              {registering ? "Create account" : "Sign in"}{" "}
              <span aria-hidden="true">→</span>
            </button>
          </Form>
          {!registering && <Recover />}
          <button
            className="text-button"
            onClick={() => setRegistering(!registering)}
          >
            {registering
              ? "Already have an account? Sign in"
              : "New here? Create an account"}
          </button>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
        </div>
      </section>
    </main>
  );
}
