"use client";

import { BusinessSettings, NewBusiness } from "./business-settings";
import { StoreAccess } from "./store-access";
import { BillingSetup } from "./billing-setup";
import { StoreDefaults } from "./store-defaults";
import { Sandbox } from "./engagement";
import { Protection } from "./protection";
import { AccountSecurity } from "./identity-settings";
import { Form, Field, Panel, value } from "./ui";
import { api } from "./api";
import { useSession, type View } from "./hooks/useSession";
import { useOfflinePos } from "./hooks/useOfflinePos";
import { AuthGate } from "./components/AuthGate";
import { PosCheckoutTab } from "./components/PosCheckoutTab";
import { CatalogInventoryTab } from "./components/CatalogInventoryTab";
import { InvoicesRegisterTab } from "./components/InvoicesRegisterTab";
import { CrmLoyaltyTab } from "./components/CrmLoyaltyTab";
import { ConsumerWalletTab } from "./components/ConsumerWalletTab";
import { AccountingReportsTab } from "./components/AccountingReportsTab";

const navigation: View[] = [
  "Overview",
  "Checkout",
  "Products",
  "Inventory",
  "Invoices",
  "Customers",
  "Campaigns",
  "My wallet",
  "Budgets",
  "Accounting",
  "Integrations",
  "Settings",
];
const glyphs = ["◫", "＋", "▦", "▤", "≡", "♧", "→", "▤", "◔", "∑", "⌘", "⚙"];

export default function Workspace() {
  const session = useSession();
  const checkout = useOfflinePos(session);
  const {
    loading,
    profile,
    view,
    setView,
    tenant,
    setTenant,
    stores,
    setStores,
    store,
    setStore,
    setProducts,
    notice,
    setNotice,
    error,
    setError,
    online,
    setDiscounts,
    setDevices,
    setPractice,
    setSupply,
    setCart,
    setSearch,
    offlineRestored,
    setPreferences,
    setCatalogStore,
    integrations,
    activeDefaults,
    current,
    role,
    merchant,
    canManage,
    canReport,
    tell,
    loadProfile,
    refresh,
    mutate,
    signOut,
  } = session;

  if (loading) return <main className="loading">Opening your workspace…</main>;
  if (!profile) return <AuthGate session={session} />;
  const active = { ...session, profile };
  const visible = navigation.filter((item) => {
    if (offlineRestored) return item === "Checkout";
    if (["My wallet", "Budgets", "Settings"].includes(item)) return true;
    if (!merchant) return false;
    if (item === "Inventory")
      return ["owner", "manager", "inventory"].includes(role);
    if (["Campaigns", "Integrations"].includes(item)) return canManage;
    if (item === "Accounting" || item === "Overview") return canReport;
    return true;
  });
  return (
    <div className="workspace">
      <aside className="sidebar">
        <a href="/" className="wordmark">
          ◈ <span>openbillx</span>
        </a>
        <p className="nav-caption">WORKSPACE</p>
        <nav aria-label="Main navigation">
          {visible.map((item) => (
            <button
              key={item}
              aria-current={view === item ? "page" : undefined}
              className={view === item ? "active" : ""}
              onClick={() => {
                setView(item);
                setNotice("");
                setError("");
                setSearch("");
              }}
            >
              <span aria-hidden="true">{glyphs[navigation.indexOf(item)]}</span>
              {item}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <span className="avatar">{profile.user.name.slice(0, 1)}</span>
          <div>
            <strong>{profile.user.name}</strong>
            <small>{role}</small>
          </div>
          <button aria-label="Sign out" title="Sign out" onClick={signOut}>
            ↪
          </button>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <span>{current?.business || "Your personal wallet"}</span>
          <div className="top-controls">
            {profile.memberships.length > 1 && (
              <label className="sr-only" htmlFor="business">
                Business
              </label>
            )}
            {profile.memberships.length > 1 && (
              <select
                id="business"
                value={tenant}
                onChange={(event) => setTenant(event.target.value)}
              >
                {profile.memberships.map((row) => (
                  <option value={row.tenant_id} key={row.tenant_id}>
                    {row.business}
                  </option>
                ))}
              </select>
            )}
            {merchant && (
              <select
                aria-label="Store"
                value={store}
                onChange={(event) => {
                  setProducts([]);
                  setCatalogStore("");
                  setPreferences(null);
                  setStore(event.target.value);
                  setCart({});
                  setDiscounts({});
                  setDevices({});
                  setPractice(false);
                  setSupply("");
                }}
              >
                {stores.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.name}
                  </option>
                ))}
              </select>
            )}
            <button className="mobile-signout" onClick={signOut}>
              Sign out
            </button>
            <span className={"connection " + (!online ? "offline" : "")}>
              <i />
              {online ? "Online" : "Offline"}
            </span>
          </div>
        </header>
        <main className="content">
          <div className="page-heading">
            <div>
              <p className="eyebrow">
                {new Intl.DateTimeFormat("en-IN", { dateStyle: "full" }).format(
                  new Date(),
                )}
              </p>
              <h1>
                {view === "Overview"
                  ? `A good day to grow, ${profile.user.name.split(" ")[0]}.`
                  : view}
              </h1>
              <p>
                {
                  {
                    Overview:
                      "Your store at a glance. Every number comes from your records.",
                    Checkout:
                      "A simple checkout, from first item to final receipt.",
                    Products:
                      "Your shelves, organised. Keep an eye on what’s running low.",
                    Inventory:
                      "Manage purchase receipts, transfers and stock counts.",
                    Invoices: "A clear record of every sale and return.",
                    Customers: "Familiar faces. Thoughtful relationships.",
                    Campaigns:
                      "Create a local campaign preview for customers who opted in.",
                    "My wallet":
                      "The things you bought. The details worth keeping.",
                    Budgets: "Make a little more room in your monthly plan.",
                    Accounting:
                      "Balanced books, built from your invoice and refund records.",
                    Integrations:
                      "Connect services when your merchant accounts are ready.",
                    Settings: "Your account, your data, your choices.",
                  }[view]
                }
              </p>
            </div>
            {view === "Overview" && (
              <button className="primary" onClick={() => setView("Checkout")}>
                ＋ New sale
              </button>
            )}
          </div>
          {error && (
            <div className="banner error" role="alert">
              {error}
              <button aria-label="Dismiss error" onClick={() => setError("")}>
                ×
              </button>
            </div>
          )}
          {notice && (
            <div className="banner success" role="status">
              {notice}
              <button
                aria-label="Dismiss notification"
                onClick={() => setNotice("")}
              >
                ×
              </button>
            </div>
          )}
          <PosCheckoutTab session={active} checkout={checkout} />
          <CatalogInventoryTab session={active} />
          <InvoicesRegisterTab session={active} />
          <CrmLoyaltyTab session={active} />
          <ConsumerWalletTab session={active} />
          <AccountingReportsTab session={active} />
          {view === "Integrations" && (
            <div className="integration-grid">
              {integrations.map((row) => (
                <Panel
                  key={row.name}
                  title={row.name}
                  action={<span className="tag">{row.state}</span>}
                >
                  <p>{row.requires}</p>
                  <small>
                    Last sync ·{" "}
                    {row.last_sync
                      ? new Date(row.last_sync).toLocaleString()
                      : "Never"}
                  </small>
                  <p>{row.setup}</p>
                  {role === "owner" && row.version !== undefined && (
                    <Sandbox
                      tenant={tenant}
                      version={row.version}
                      state={row.state}
                      refresh={refresh}
                    />
                  )}
                </Panel>
              ))}
            </div>
          )}
          {view === "Settings" && role === "owner" && (
            <>
              {store && (
                <BillingSetup
                  key={"BillingSetup:" + tenant + ":" + store}
                  tenant={tenant}
                  store={store}
                  refresh={loadProfile}
                />
              )}
              <Panel title="Merchant administration">
                <p>
                  Check store and membership counts, review pending events and
                  manage optional modules.
                </p>
                <a
                  className="button"
                  href={"/admin#" + encodeURIComponent(tenant)}
                >
                  Open administration
                </a>
              </Panel>
              {store && (
                <StoreDefaults
                  key={"StoreDefaults:" + tenant + ":" + store}
                  location={
                    stores.find((x) => x.id === store)?.name ??
                    "Selected location"
                  }
                  tenant={tenant}
                  defaults={activeDefaults}
                  refresh={refresh}
                />
              )}
              <BusinessSettings
                key={profile.user.id + tenant}
                tenant={tenant}
                stores={stores}
                refresh={loadProfile}
              />
              <StoreAccess key={tenant} stores={stores} tenant={tenant} />
            </>
          )}
          {view === "Settings" && (
            <Protection key={"protection" + profile.user.id} />
          )}
          {view === "Settings" && <AccountSecurity key={profile.user.id} />}
          {view === "Settings" && (
            <div className="split-layout">
              <Panel title="Account & privacy">
                <NewBusiness key={profile.user.id} refresh={loadProfile} />
                <details>
                  <summary>Join another business</summary>
                  <Form
                    onSubmit={async (data) => {
                      await api("/memberships/join", {
                        method: "POST",
                        body: JSON.stringify({ token: value(data, "token") }),
                      });
                      await loadProfile();
                      setNotice(
                        "Business added. Choose it from the business menu.",
                      );
                    }}
                  >
                    <Field
                      name="token"
                      label="Private code for this account"
                      type="password"
                      autoComplete="off"
                    />
                    <button>Accept invitation</button>
                  </Form>
                </details>
                <dl className="details">
                  <dt>Name</dt>
                  <dd>{profile.user.name}</dd>
                  <dt>Email</dt>
                  <dd>{profile.user.email}</dd>
                  <dt>Role</dt>
                  <dd>{role}</dd>
                </dl>
                <button
                  className="button"
                  onClick={async () => {
                    try {
                      const data = await api("/privacy/export");
                      const url = URL.createObjectURL(
                        new Blob([JSON.stringify(data, null, 2)], {
                          type: "application/json",
                        }),
                      );
                      const link = document.createElement("a");
                      link.href = url;
                      link.download = "openbillx-personal-export.json";
                      link.click();
                      URL.revokeObjectURL(url);
                    } catch (reason) {
                      tell(reason);
                    }
                  }}
                >
                  Download personal data ↓
                </button>
                <button
                  className="text-button danger"
                  onClick={async () => {
                    if (
                      !window.confirm(
                        "Submit an account deletion request for operator review?",
                      )
                    )
                      return;
                    try {
                      await api("/privacy-requests?kind=delete", {
                        method: "POST",
                      });
                      setNotice(
                        "Deletion request submitted for identity and retention review.",
                      );
                    } catch (reason) {
                      tell(reason);
                    }
                  }}
                >
                  Request account deletion
                </button>
              </Panel>
              {canManage && (
                <Panel title="Add store">
                  <Form
                    onSubmit={async (data) => {
                      await mutate("/stores", {
                        name: value(data, "name"),
                        address: value(data, "address"),
                      });
                      setStores(await api("/stores", {}, tenant));
                      setNotice("Store added.");
                    }}
                  >
                    <Field label="Store name" name="name" />
                    <Field
                      label="Address · optional"
                      name="address"
                      required={false}
                    />
                    <button className="primary full">Add store</button>
                  </Form>
                </Panel>
              )}
            </div>
          )}
          <footer className="page-footer">
            <span>OpenBillX</span>
            <span>Local core · external services disabled</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
