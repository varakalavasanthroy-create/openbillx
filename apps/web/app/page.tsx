"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  clearOfflineWorkspace,
  enableOfflineWorkspace,
  readOfflineWorkspace,
} from "./offline-workspace";
import { BusinessSettings, NewBusiness } from "./business-settings";
import { StoreAccess } from "./store-access";
import { RegisterShifts } from "./register-shifts";
import { SponsoredDesk } from "./sponsored";
import { BillingSetup, states } from "./billing-setup";
import { HeldSales } from "./held-sales";
import { CartDictation } from "./cart-dictation";
import { LotFields, lotData } from "./lot-report";
import { StoreDefaults, type Defaults } from "./store-defaults";
import { AdjustmentReview, sendStockOrOfferRequest } from "./adjustments";
import { StoreOperations } from "./store-operations";
import { Ask, Segments } from "./insights";
import { IssuedSales } from "./issued-sales";
import { DemandReview } from "./demand";
import { Kitchen } from "./kitchen";
import {
  CampaignCalendar,
  CampaignReview,
  DirectoryPanel,
  ReceiptQueue,
  Rewards,
  Sandbox,
} from "./engagement";
import { PurchaseCare, RenewalPanel } from "./wallet-care";
import { DocumentTools } from "./document-tools";
import { ExpenseReport, ReceiptExpenses, WalletGroups } from "./expenses";
import { WalletFilters } from "./wallet-filters";
import { WalletActions, ReminderFeed } from "./wallet-actions";
import { CodeField, Recover, Protection } from "./protection";
import { AccountSecurity } from "./identity-settings";
import { InvoiceReturns } from "./invoice-returns";
import { FinancialTools } from "./financial-tools";
import { Form, Field, Panel, Empty, value, paise } from "./ui";
import {
  api,
  ApiError,
  Budget,
  Campaign,
  Customer,
  Invoice,
  lineEstimate,
  money,
  Product,
  Profile,
  Sale,
  Store,
  Totals,
  Wallet,
} from "./api";
import {
  clearPending,
  pending,
  pendingForUser,
  Pending,
  removePending,
  savePending,
  syncPending,
} from "./outbox";

type View =
  | "Overview"
  | "Checkout"
  | "Products"
  | "Inventory"
  | "Invoices"
  | "Customers"
  | "Campaigns"
  | "My wallet"
  | "Budgets"
  | "Accounting"
  | "Integrations"
  | "Settings";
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
function signalSessionChanged() {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel("openbillx-session-v1");
  channel.postMessage("refresh");
  channel.close();
}

const emptySummary = {
  gross_sales_minor: 0,
  refunds_minor: 0,
  net_sales_including_tax_minor: 0,
  invoice_count: 0,
};

export default function Workspace() {
  const [profile, setProfile] = useState<Profile | null>(null),
    [loading, setLoading] = useState(true),
    [registering, setRegistering] = useState(false);
  const [view, setView] = useState<View>("Overview"),
    [tenant, setTenant] = useState(""),
    [stores, setStores] = useState<Store[]>([]),
    [store, setStore] = useState("");
  const [products, setProducts] = useState<Product[]>([]),
    [invoices, setInvoices] = useState<Invoice[]>([]),
    [customers, setCustomers] = useState<Customer[]>([]),
    [campaigns, setCampaigns] = useState<Campaign[]>([]),
    [wallet, setWallet] = useState<Wallet[]>([]),
    [budgets, setBudgets] = useState<Budget[]>([]);
  const [notice, setNotice] = useState(""),
    [error, setError] = useState(""),
    [online, setOnline] = useState(true),
    [queue, setQueue] = useState<Pending[]>([]),
    [busy, setBusy] = useState(false);
  const [discounts, setDiscounts] = useState<Record<string, string>>({});
  const [practice, setPractice] = useState(false);
  const [selectedSupply, setSupply] = useState("");
  const [cart, setCart] = useState<Record<string, string>>({}),
    [totals, setTotals] = useState<Totals | null>(null),
    [search, setSearch] = useState(""),
    [customer, setCustomer] = useState(""),
    [coupon, setCoupon] = useState(""),
    [lastReceipt, setLastReceipt] = useState("");
  const [walletQuery, setWalletQuery] = useState("");
  const [filters, setFilters] = useState("");
  const [receiptPage, setReceiptPage] = useState(0);
  const [moreReceipts, setMoreReceipts] = useState(false);
  const [kitchenEnabled, setKitchenEnabled] = useState(false);
  const [tender, setTender] = useState<Sale["tender"]>("cash");
  const [reportRange, setReportRange] = useState({
    start: "",
    end: "",
    local: false,
  });
  const refreshIndex = useRef(0);
  const [summary, setSummary] = useState(emptySummary);
  const [offlineRestored, setOfflineRestored] = useState(false);
  const [preferences, setPreferences] = useState<Defaults | null>(null);
  const activeDefaults =
    preferences?.store_id === store ? preferences : undefined;
  const supply = selectedSupply || activeDefaults?.state_code || "36";
  const [catalogStore, setCatalogStore] = useState("");
  const profileRevision = useRef(0);
  const accountId = useRef<string | null>(null);
  const scope = useRef({ tenant, store, view });
  scope.current = { tenant, store, view };
  const [accounts, setAccounts] = useState<
      {
        account: string;
        debit_minor: number;
        credit_minor: number;
        balance_minor: number;
      }[]
    >([]),
    [integrations, setIntegrations] = useState<
      {
        name: string;
        state: string;
        requires: string;
        last_sync: string | null;
        setup: string;
        version?: number;
      }[]
    >([]);
  const current = profile?.memberships.find((row) => row.tenant_id === tenant),
    role = current?.role || "consumer";
  const merchant = !!current,
    canManage = ["owner", "manager"].includes(role),
    canReport = ["owner", "manager", "accountant"].includes(role);
  const tell = useCallback((reason: unknown) => {
    setError(
      reason instanceof Error
        ? reason.message
        : "An unexpected error occurred.",
    );
  }, []);
  const clearSessionView = useCallback(() => {
    setStores([]);
    setStore("");
    setProducts([]);
    setCatalogStore("");
    setPreferences(null);
    setInvoices([]);
    setCustomers([]);
    setCampaigns([]);
    setWallet([]);
    setBudgets([]);
    setQueue([]);
    setCart({});
    setDiscounts({});
    setPractice(false);
    setSupply("");
    setCustomer("");
    setCoupon("");
    setTotals(null);
    setLastReceipt("");
    setNotice("");
    setError("");
    setSummary(emptySummary);
    setWalletQuery("");
    setFilters("");
    setReceiptPage(0);
    setMoreReceipts(false);
    setKitchenEnabled(false);
    setReportRange({ start: "", end: "", local: false });
    setTender("cash");
    setAccounts([]);
    setIntegrations([]);
  }, []);
  const loadProfile = useCallback(async () => {
    const revision = ++profileRevision.current;
    try {
      const row = await api<Profile>("/me");
      if (revision !== profileRevision.current) return;
      if (accountId.current !== row.user.id) {
        clearSessionView();
        setView(row.memberships.length ? "Overview" : "My wallet");
      }
      accountId.current = row.user.id;
      const cached = await readOfflineWorkspace();
      if (revision !== profileRevision.current) return;
      if (cached && cached.userId !== row.user.id)
        void clearOfflineWorkspace().catch(() => {});
      setOfflineRestored(false);
      setNotice((previous) =>
        previous.startsWith("Offline checkout restored")
          ? "Session verified. Review and sync provisional sales."
          : previous,
      );
      setProfile(row);
      setTenant((previous) =>
        row.memberships.some((member) => member.tenant_id === previous)
          ? previous
          : row.memberships[0]?.tenant_id || "",
      );
    } catch (reason) {
      if (revision !== profileRevision.current) return;
      if (reason instanceof ApiError && [401, 403].includes(reason.status)) {
        accountId.current = null;
        setOfflineRestored(false);
        void clearOfflineWorkspace().catch(() => {});
        clearSessionView();
        setProfile(null);
        setTenant("");
        return;
      }
      if (!navigator.onLine) {
        const cached = await readOfflineWorkspace();
        if (revision !== profileRevision.current) return;
        if (cached) {
          clearSessionView();
          accountId.current = cached.userId;
          setOfflineRestored(true);
          setProfile({
            user: { id: cached.userId, name: "Offline checkout", email: "" },
            memberships: [
              {
                tenant_id: cached.tenantId,
                business: "Saved merchant",
                role: cached.role,
              },
            ],
          });
          setTenant(cached.tenantId);
          setStores([cached.store]);
          setStore(cached.store.id);
          setView("Checkout");
          setProducts(cached.products);
          setCatalogStore(cached.store.id);
          setNotice(
            "Offline checkout restored. Verify the session online before issuing invoices.",
          );
          return;
        }
      }
      throw reason;
    }
  }, [clearSessionView]);
  useEffect(() => {
    loadProfile()
      .catch(() => {})
      .finally(() => setLoading(false));
    setOnline(navigator.onLine);
    const update = () => setOnline(navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    const channel =
      typeof BroadcastChannel === "undefined"
        ? null
        : new BroadcastChannel("openbillx-session-v1");
    if (channel)
      channel.onmessage = (event) => {
        if (event.data !== "refresh") return;
        profileRevision.current++;
        accountId.current = null;
        setOfflineRestored(false);
        void clearOfflineWorkspace().catch(() => {});
        clearSessionView();
        setProfile(null);
        setTenant("");
        loadProfile().catch(tell);
      };
    return () => {
      profileRevision.current++;
      channel?.close();
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, [loadProfile, clearSessionView, tell]);
  useEffect(() => {
    if (online && offlineRestored) loadProfile().catch(tell);
  }, [online, offlineRestored, loadProfile, tell]);
  useEffect(() => {
    if (offlineRestored) return;
    setCart({});
    setDiscounts({});
    setPractice(false);
    setSupply("");
    setStore("");
    setStores([]);
    setProducts([]);
    setCatalogStore("");
    setPreferences(null);
    setInvoices([]);
    setCustomers([]);
    setCampaigns([]);
    setQueue([]);
    setCustomer("");
    setCoupon("");
    setLastReceipt("");
    setSummary(emptySummary);
    setWalletQuery("");
    setFilters("");
    setReceiptPage(0);
    setMoreReceipts(false);
    setKitchenEnabled(false);
    setReportRange({ start: "", end: "", local: false });
    setTender("cash");
    setAccounts([]);
    setIntegrations([]);
    if (!tenant || !profile) return;
    const controller = new AbortController();
    const expected = profile.user.id;
    api<Store[]>("/stores", { signal: controller.signal }, tenant)
      .then((rows) => {
        if (
          controller.signal.aborted ||
          accountId.current !== expected ||
          scope.current.tenant !== tenant
        )
          return;
        setStores(rows);
        setStore(rows[0]?.id || "");
      })
      .catch((reason) => {
        if (!controller.signal.aborted) tell(reason);
      });
    return () => controller.abort();
  }, [tenant, profile?.user.id, offlineRestored, tell]);
  useEffect(() => {
    if (
      !tenant ||
      !online ||
      offlineRestored ||
      view !== "Checkout" ||
      !["owner", "manager", "cashier"].includes(role)
    )
      return;
    const c = new AbortController();
    setKitchenEnabled(false);
    api<{ enabled: string[] }>("/modules", { signal: c.signal }, tenant)
      .then((r) => {
        if (!c.signal.aborted)
          setKitchenEnabled(r.enabled.includes("restaurant"));
      })
      .catch((e) => {
        if (!c.signal.aborted) tell(e);
      });
    return () => c.abort();
  }, [online, offlineRestored, view, tenant, role, tell]);
  const refresh = useCallback(async () => {
    if (!profile) return;
    const expected = profile.user.id;
    const sequence = ++refreshIndex.current;
    const current = () =>
      sequence === refreshIndex.current &&
      accountId.current === expected &&
      scope.current.tenant === tenant &&
      scope.current.store === store &&
      scope.current.view === view;
    if (!current()) return;
    if (offlineRestored || !navigator.onLine) {
      if (tenant) {
        const rows = await pending(expected, tenant);
        if (current()) setQueue(rows);
      }
      return;
    }
    setError("");
    async function read<T>(
      path: string,
      update: (data: T) => void,
      merchantScope?: string,
    ) {
      try {
        const data = await api<T>(path, {}, merchantScope);
        if (current()) update(data);
      } catch (reason) {
        if (current()) throw reason;
      }
    }
    if (view === "My wallet") {
      const params = new URLSearchParams(filters);
      params.set("q", walletQuery);
      params.set("offset", String(receiptPage * 12));
      params.set("limit", "13");
      await read<Wallet[]>("/wallet?" + params.toString(), (rows) => {
        setMoreReceipts(rows.length > 12);
        setWallet(rows.slice(0, 12));
      });
    }
    if (
      tenant &&
      store &&
      ["Overview", "Settings", "Products", "Checkout"].includes(view)
    )
      await read<Defaults>(
        "/stores/" + store + "/preferences",
        setPreferences,
        tenant,
      );
    if (view === "Budgets") await read<Budget[]>("/budgets", setBudgets);
    if (
      tenant &&
      store &&
      ["Products", "Checkout", "Overview", "Inventory"].includes(view)
    )
      await read<Product[]>(
        "/products?store_id=" + store,
        (rows) => {
          setProducts(rows);
          setCatalogStore(store);
        },
        tenant,
      );
    if (tenant && ["Invoices", "Overview", "Accounting"].includes(view))
      await read<Invoice[]>("/invoices", setInvoices, tenant);
    if (tenant && ["Customers", "Checkout"].includes(view))
      await read<Customer[]>("/customers", setCustomers, tenant);
    if (tenant && view === "Campaigns")
      await read<Campaign[]>("/campaigns", setCampaigns, tenant);
    if (tenant && view === "Overview" && canReport) {
      const query = new URLSearchParams();
      if (reportRange.start) query.set("start", reportRange.start);
      if (reportRange.end) query.set("end", reportRange.end);
      if (reportRange.local && store) query.set("store_id", store);
      await read<typeof emptySummary>(
        "/reports/summary?" + query,
        setSummary,
        tenant,
      );
    }
    if (tenant && view === "Accounting")
      await read<{ accounts: typeof accounts }>(
        "/accounting/trial-balance",
        (result) => setAccounts(result.accounts),
        tenant,
      );
    if (tenant && view === "Integrations")
      await read<typeof integrations>("/integrations", setIntegrations, tenant);
    if (tenant) {
      const rows = await pending(expected, tenant);
      if (current()) setQueue(rows);
    }
  }, [
    profile,
    view,
    store,
    tenant,
    canReport,
    offlineRestored,
    walletQuery,
    receiptPage,
    filters,
    reportRange,
  ]);
  useEffect(() => {
    refresh().catch(tell);
  }, [refresh, tell]);
  useEffect(() => {
    if (
      !online ||
      offlineRestored ||
      !tenant ||
      !store ||
      !Object.keys(cart).length
    ) {
      setTotals(null);
      return;
    }
    const controller = new AbortController();
    setTotals(null);
    if (Object.keys(cart).some((id) => !products.some((p) => p.id === id)))
      return;
    api<Totals>(
      "/pos/preview",
      {
        method: "POST",
        body: JSON.stringify(sale()),
        signal: controller.signal,
      },
      tenant,
    )
      .then(setTotals)
      .catch((reason) => {
        if (reason.name !== "AbortError") {
          setTotals(null);
          if (navigator.onLine) tell(reason);
        }
      });
    return () => controller.abort();
  }, [
    cart,
    discounts,
    supply,
    store,
    tenant,
    customer,
    coupon,
    online,
    offlineRestored,
    tender,
    products,
  ]);
  useEffect(() => {
    if (view !== "Checkout") return;
    function shortcut(e: KeyboardEvent) {
      if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      const target =
        e.code === "KeyF"
          ? document.getElementById("catalog-search")
          : e.code === "KeyQ"
            ? document.querySelector(
                ".cart-item input[aria-label^='Quantity for']",
              )
            : null;
      if (target instanceof HTMLInputElement) {
        e.preventDefault();
        target.focus();
        target.select();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [view]);
  function provisionalTotal() {
    let total = 0;
    if (coupon) return null;
    for (const [id, qty] of Object.entries(cart)) {
      const item = products.find((p) => p.id === id),
        count = Number(qty),
        discount = Math.round(Number(discounts[id] || 0) * 100);
      if (
        !item ||
        !Number.isInteger(count) ||
        count < 1 ||
        count > 100000 ||
        !Number.isSafeInteger(discount) ||
        discount < 0 ||
        discount > item.price_minor * count
      )
        return null;
      total += lineEstimate(
        item.price_minor,
        count,
        item.tax_bps,
        item.tax_inclusive === true,
        discount,
      );
    }
    return Number.isSafeInteger(total) ? money(total) : null;
  }
  function sale(): Sale {
    return {
      store_id: store,
      lines: Object.entries(cart).map(([product_id, quantity]) => {
        const p = products.find((item) => item.id === product_id)!;
        return {
          product_id,
          quantity,
          ...(discounts[product_id]
            ? {
                discount_minor: Math.round(Number(discounts[product_id]) * 100),
              }
            : {}),
          quote: {
            price_minor: p.price_minor,
            tax_bps: p.tax_bps,
            tax_inclusive: p.tax_inclusive === true,
          },
        };
      }),
      tender,
      place_of_supply: supply,
      ...(customer ? { customer_id: customer } : {}),
      ...(customer && coupon ? { coupon } : {}),
    };
  }
  async function mutate(path: string, data: unknown, method = "POST") {
    return api(path, { method, body: JSON.stringify(data) }, tenant);
  }
  async function finishSale() {
    if (
      !profile ||
      !Object.keys(cart).length ||
      Object.keys(cart).some((id) => !products.some((p) => p.id === id)) ||
      busy ||
      (offlineRestored && navigator.onLine)
    )
      return;
    if (
      coupon &&
      (!navigator.onLine || !totals || !/^[0-9a-f]{32}$/.test(coupon))
    ) {
      setError("Validate the coupon online before checkout.");
      return;
    }
    setBusy(true);
    setError("");
    if (practice) {
      try {
        if (!navigator.onLine)
          throw new Error("Practice checkout needs a connection.");
        const result = await api<{ totals: Totals }>(
          "/pos/practice",
          { method: "POST", body: JSON.stringify(sale()) },
          tenant,
        );
        setNotice(
          "Sandbox total " +
            money(result.totals.total_minor) +
            ". No invoice, payment or stock movement was recorded.",
        );
      } catch (e) {
        tell(e);
      } finally {
        setBusy(false);
      }
      return;
    }
    const row: Pending = {
      id: crypto.randomUUID(),
      user: profile.user.id,
      tenant,
      sale: sale(),
      created: new Date().toISOString(),
    };
    try {
      if (
        Object.values(discounts).some(
          (d) => d && !/^\d{1,13}(\.\d{1,2})?$/.test(d),
        )
      )
        throw new Error(
          "Discounts must be positive amounts with up to two decimal places.",
        );
      await savePending(row);
      setCart({});
      setDiscounts({});
      setPractice(false);
      setSupply("");
      setTender("cash");
      setCustomer("");
      setCoupon("");
      setLastReceipt("");
      if (navigator.onLine) {
        try {
          const issued = await api<Invoice>(
            "/pos/checkout",
            {
              method: "POST",
              body: JSON.stringify(row.sale),
              headers: {
                "Idempotency-Key": row.id,
                "X-Checkout-Actor": row.user,
              },
            },
            tenant,
          );
          await removePending(row.id);
          setLastReceipt(issued.receipt_token || "");
          setNotice("Sale recorded. Your receipt is ready.");
        } catch (reason) {
          if (reason instanceof ApiError) {
            await savePending({ ...row, error: reason.message });
            throw reason;
          }
          setNotice("Provisional sale saved. Reconnect to issue the invoice.");
        }
      } else
        setNotice(
          "Provisional sale saved on this device. Reconnect to issue the invoice.",
        );
      setCart({});
      setDiscounts({});
      setPractice(false);
      setSupply("");
      await refresh();
    } catch (reason) {
      tell(reason);
      setQueue(await pending(profile.user.id, tenant));
    } finally {
      setBusy(false);
    }
  }
  async function sync() {
    if (!profile || offlineRestored || !navigator.onLine) return;
    setBusy(true);
    try {
      await syncPending(profile.user.id, tenant);
      await refresh();
      setNotice("Sync finished. Review any sales requiring attention.");
    } catch (reason) {
      tell(reason);
    } finally {
      setBusy(false);
    }
  }
  async function signOut() {
    const unsynced = profile ? await pendingForUser(profile.user.id) : [];
    if (
      profile &&
      unsynced.length &&
      !window.confirm(
        "Signing out clears provisional sales stored on this device. Continue?",
      )
    )
      return;
    try {
      await api("/auth/logout", { method: "POST" });
      if (profile) await clearPending(profile.user.id);
      await clearOfflineWorkspace().catch(() => {});
      setOfflineRestored(false);
      profileRevision.current++;
      accountId.current = null;
      clearSessionView();
      setProfile(null);
      setTenant("");
      signalSessionChanged();
      setCart({});
      setDiscounts({});
      setPractice(false);
      setSupply("");
      setLastReceipt("");
    } catch (reason) {
      tell(reason);
    }
  }
  if (loading) return <main className="loading">Opening your workspace…</main>;
  if (!profile)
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
          {queue.length > 0 && (
            <section className="queue">
              <div>
                <strong>
                  {queue.length} provisional{" "}
                  {queue.length === 1 ? "sale" : "sales"} on this device
                </strong>
                <p>
                  Invoices are issued after the server confirms stock and
                  totals.
                </p>
              </div>
              <button
                disabled={busy || !online || offlineRestored}
                onClick={sync}
              >
                Sync now
              </button>
              {queue.map((row) => (
                <div className="queue-row" key={row.id}>
                  <span>
                    {new Date(row.created).toLocaleString()} ·{" "}
                    {row.error
                      ? "Needs review · " + row.error
                      : busy && online
                        ? "Syncing…"
                        : "Waiting to sync"}
                  </span>
                  <button
                    onClick={() => {
                      const lines = row.sale.lines.map((item, index) => {
                        const name =
                          products.find(
                            (product) => product.id === item.product_id,
                          )?.name || "Item " + (index + 1);
                        const price = item.quote
                          ? " at " + money(item.quote.price_minor) + " per unit"
                          : "";
                        return (
                          name.replace(/[\r\n]/g, " ") +
                          " × " +
                          item.quantity +
                          price +
                          " · discount " +
                          money(item.discount_minor || 0)
                        );
                      });
                      const summary = [
                        "PROVISIONAL SALE",
                        "Waiting for server confirmation. No receipt or payment confirmation is available yet.",
                        new Date(row.created).toISOString(),
                        ...lines,
                        "Final stock, taxes and totals require sync.",
                      ].join("\n");
                      const link = document.createElement("a");
                      const url = URL.createObjectURL(
                        new Blob([summary], {
                          type: "text/plain;charset=utf-8",
                        }),
                      );
                      link.download = "provisional-sale.txt";
                      link.href = url;
                      link.click();
                      setTimeout(() => URL.revokeObjectURL(url), 30000);
                    }}
                  >
                    Download provisional copy
                  </button>
                  <button
                    onClick={async () => {
                      if (window.confirm("Discard this provisional sale?")) {
                        await removePending(row.id);
                        await refresh();
                      }
                    }}
                  >
                    Discard
                  </button>
                </div>
              ))}
            </section>
          )}
          {view === "Inventory" &&
            store &&
            ["owner", "manager", "inventory"].includes(role) && (
              <StoreOperations
                key={"StoreOperations:" + tenant + ":" + store}
                tenant={tenant}
                store={store}
                stores={stores}
                products={products}
                role={role}
                onChange={refresh}
              />
            )}
          {view === "Overview" && (
            <>
              {role === "owner" && (
                <details className="report-options">
                  <summary>First sale checklist</summary>
                  <ol>
                    <li>
                      <button
                        className="text-button"
                        onClick={() => setView("Settings")}
                      >
                        Seller profile, receipt design, devices and staff
                      </button>
                    </li>
                    <li>
                      <button
                        className="text-button"
                        onClick={() => setView("Products")}
                      >
                        Products, prices and tax rates
                      </button>
                    </li>
                    <li>
                      <button
                        className="text-button"
                        onClick={() => setView("Inventory")}
                      >
                        Suppliers, purchases and stock
                      </button>
                    </li>
                    <li>
                      <button
                        className="text-button"
                        onClick={() => setView("Checkout")}
                      >
                        Practise a sale with the sandbox tender
                      </button>
                    </li>
                    <li>
                      <button
                        className="text-button"
                        onClick={() => setView("Accounting")}
                      >
                        Review sales and ledger reports
                      </button>
                    </li>
                  </ol>
                </details>
              )}
              {activeDefaults?.low_stock_alerts &&
                catalogStore === store &&
                products.some((p) => Number(p.stock) < p.reorder_level) && (
                  <p role="status" className="notice">
                    Below reorder level ·{" "}
                    {products
                      .filter((p) => Number(p.stock) < p.reorder_level)
                      .slice(0, 5)
                      .map((p) => p.name)
                      .join(", ")}
                  </p>
                )}
              {canReport && (
                <details className="report-options">
                  <summary>Filter sales by date or store</summary>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      const data = new FormData(e.currentTarget);
                      const start = value(data, "start"),
                        end = value(data, "end");
                      if (start && end && end < start) {
                        setError("Start must be on or before end.");
                        return;
                      }
                      setReportRange({ start, end, local: data.has("local") });
                    }}
                  >
                    <Field
                      label="Issued from"
                      name="start"
                      type="date"
                      defaultValue={reportRange.start}
                      required={false}
                    />
                    <Field
                      label="Issued through"
                      name="end"
                      type="date"
                      defaultValue={reportRange.end}
                      required={false}
                    />
                    <label>
                      <input
                        type="checkbox"
                        name="local"
                        defaultChecked={reportRange.local}
                      />{" "}
                      Current store only
                    </label>
                    <button className="button">Apply filters</button>
                  </form>
                  <small>
                    Sales, invoice count and credits use the original issue date
                    in India and include later returns. Recent sales and stock
                    stay unfiltered.
                  </small>
                </details>
              )}
              {(reportRange.start || reportRange.end || reportRange.local) && (
                <p role="status">
                  {reportRange.local ? "Current store" : "All assigned stores"}{" "}
                  · {reportRange.start || "First invoice"} to{" "}
                  {reportRange.end || "today"}
                </p>
              )}
              <div className="metrics">
                {[
                  [
                    "Net sales",
                    money(summary.net_sales_including_tax_minor),
                    "Including tax, after refunds",
                  ],
                  [
                    "Invoices",
                    String(summary.invoice_count),
                    "Issued in this period",
                  ],
                  [
                    "Refunds",
                    money(summary.refunds_minor),
                    "Recorded credit notes",
                  ],
                  [
                    "Low stock",
                    String(
                      products.filter(
                        (row) => Number(row.stock) < row.reorder_level,
                      ).length,
                    ),
                    "Below reorder level here",
                  ],
                ].map(([label, total, note]) => (
                  <section className="metric" key={label}>
                    <span>{label}</span>
                    <strong>{total}</strong>
                    <small>{note}</small>
                  </section>
                ))}
              </div>
              {canReport && store && (
                <IssuedSales
                  key={JSON.stringify([
                    profile.user.id,
                    tenant,
                    reportRange,
                    store,
                  ])}
                  tenant={tenant}
                  range={reportRange}
                  store={store}
                />
              )}
              <Ask key={tenant} tenant={tenant} />
              {store && ["owner", "manager"].includes(role) && (
                <DemandReview
                  key={"DemandReview:" + tenant + store}
                  tenant={tenant}
                  store={store}
                  products={products}
                />
              )}
              <div className="overview-grid">
                <Panel
                  title="Recent sales"
                  action={
                    <button
                      className="text-button"
                      onClick={() => setView("Invoices")}
                    >
                      View all →
                    </button>
                  }
                >
                  {invoices.length ? (
                    <div className="rows">
                      {invoices.slice(0, 6).map((row) => (
                        <div className="row" key={row.id}>
                          <span className="receipt-symbol" aria-hidden="true">
                            ▤
                          </span>
                          <div>
                            <strong>{row.number}</strong>
                            <small>
                              {new Date(row.created_at).toLocaleDateString(
                                "en-IN",
                              )}
                            </small>
                          </div>
                          <div className="right">
                            <strong>{money(row.total_minor)}</strong>
                            <small>
                              {row.refunded_minor
                                ? row.refunded_minor === row.total_minor
                                  ? "Fully returned"
                                  : "Partially returned"
                                : row.payment_status.replaceAll("_", " ")}
                            </small>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <Empty>Your first sale will appear here.</Empty>
                  )}
                </Panel>
                <section className="green-card">
                  <p className="eyebrow">FROM COUNTER TO CUSTOMER</p>
                  <h2>
                    A receipt they
                    <br />
                    can keep.
                  </h2>
                  <p>
                    Every checkout creates a private QR receipt. Customers can
                    save it to their own wallet.
                  </p>
                  <button onClick={() => setView("Checkout")}>
                    Open checkout <span aria-hidden="true">→</span>
                  </button>
                  <div className="green-art" aria-hidden="true">
                    ▤
                  </div>
                </section>
              </div>
              <Panel
                title="On your shelves"
                action={
                  <button
                    className="text-button"
                    onClick={() => setView("Products")}
                  >
                    Manage products →
                  </button>
                }
              >
                {products.length ? (
                  <div className="shelf">
                    {products.slice(0, 5).map((row) => (
                      <div key={row.id}>
                        <span className="product-letter" aria-hidden="true">
                          {row.name.slice(0, 1)}
                        </span>
                        <strong>{row.name}</strong>
                        <small>
                          {row.stock} {row.unit} in stock
                        </small>
                        <span>{money(row.price_minor)}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <Empty>
                    Add products and opening stock to start selling.
                  </Empty>
                )}
              </Panel>
            </>
          )}
          {view === "Checkout" &&
            online &&
            !offlineRestored &&
            ["owner", "manager", "cashier"].includes(role) && (
              <Panel title="Offline checkout">
                <p>
                  Save this store catalog on this device for 24 hours. Sales
                  saved offline stay provisional until you reconnect.
                </p>
                <button
                  disabled={catalogStore !== store || !products.length}
                  onClick={async () => {
                    const selected = stores.find((row) => row.id === store);
                    if (!selected) return;
                    const current = profileRevision.current;
                    try {
                      await enableOfflineWorkspace(
                        profile,
                        tenant,
                        selected,
                        products,
                      );
                      if (current !== profileRevision.current) {
                        await clearOfflineWorkspace();
                        return;
                      }
                      setNotice("Offline checkout enabled on this device.");
                    } catch (reason) {
                      tell(reason);
                    }
                  }}
                >
                  Enable offline checkout
                </button>
                <button
                  onClick={() =>
                    clearOfflineWorkspace()
                      .then(() => setNotice("Offline catalog removed."))
                      .catch(tell)
                  }
                >
                  Remove offline catalog
                </button>
              </Panel>
            )}
          {view === "Checkout" &&
            kitchenEnabled &&
            online &&
            !offlineRestored &&
            store &&
            ["owner", "manager", "cashier"].includes(role) && (
              <Kitchen
                key={"Kitchen:" + tenant + store}
                store={store}
                tenant={tenant}
                sale={sale}
                hasCart={catalogStore === store && Object.keys(cart).length > 0}
              />
            )}
          {view === "Checkout" &&
            store &&
            online &&
            !offlineRestored &&
            ["owner", "manager", "cashier"].includes(role) && (
              <RegisterShifts
                key={"RegisterShifts:" + tenant + ":" + store}
                tenant={tenant}
                store={store}
                manager={role !== "cashier"}
              />
            )}
          {view === "Checkout" && (
            <div className="pos-layout">
              <Panel title="Choose your items">
                {catalogStore === store && (
                  <CartDictation
                    key={"CartDictation:" + tenant + ":" + store}
                    products={products}
                    cart={cart}
                    update={setCart}
                  />
                )}
                <label className="search-label">
                  Search catalog
                  <input
                    id="catalog-search"
                    aria-keyshortcuts="Alt+F"
                    onKeyDown={(event) => {
                      if (
                        event.key !== "Enter" ||
                        event.repeat ||
                        !search.trim()
                      )
                        return;
                      event.preventDefault();
                      const item = products.find(
                        (p) =>
                          p.barcode === search.trim() ||
                          p.sku === search.trim(),
                      );
                      if (!item || Number(item.stock) <= 0) {
                        setError("Scan an in-stock SKU or barcode.");
                        return;
                      }
                      setCart((previous) => ({
                        ...previous,
                        [item.id]: String(Number(previous[item.id] || 0) + 1),
                      }));
                      setSearch("");
                      setError("");
                    }}
                    placeholder="Product name or SKU"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                  />
                </label>
                <p className="fine-print">
                  Alt + F to search · Enter to add an exact SKU or barcode · Alt
                  + Q for quantity
                </p>
                <div className="product-grid">
                  {products
                    .filter((row) =>
                      [
                        row.name,
                        row.sku,
                        row.variant_group,
                        row.variant,
                        row.barcode,
                      ]
                        .join(" ")
                        .toLowerCase()
                        .includes(search.toLowerCase()),
                    )
                    .map((row) => (
                      <button
                        className="product-card"
                        disabled={Number(row.stock) <= 0}
                        key={row.id}
                        onClick={() =>
                          setCart({
                            ...cart,
                            [row.id]: String(Number(cart[row.id] || 0) + 1),
                          })
                        }
                      >
                        <span className="product-letter" aria-hidden="true">
                          {row.name.slice(0, 1)}
                        </span>
                        <strong>{row.name}</strong>
                        <small>
                          {row.stock} {row.unit} available
                        </small>
                        <span>
                          {money(row.price_minor)}{" "}
                          <small>
                            {row.tax_inclusive ? "includes" : "+"}{" "}
                            {row.tax_bps / 100}% tax
                          </small>
                        </span>
                      </button>
                    ))}
                </div>
                {!products.length && (
                  <Empty>Add a product and stock before checkout.</Empty>
                )}
              </Panel>
              <Panel title="Current sale">
                <label className="field">
                  Customer · optional
                  <select
                    value={customer}
                    onChange={(event) => {
                      setCustomer(event.target.value);
                      setCoupon("");
                    }}
                  >
                    <option value="">Walk-in customer</option>
                    {customers.map((row) => (
                      <option value={row.id} key={row.id}>
                        {row.name}
                      </option>
                    ))}
                  </select>
                </label>
                {customer && (
                  <label className="field">
                    Customer coupon · optional
                    <input
                      value={coupon}
                      autoComplete="off"
                      maxLength={32}
                      onChange={(e) =>
                        setCoupon(e.target.value.trim().toLowerCase())
                      }
                    />
                    <small>
                      Online validation required. Full returns restore one use.
                    </small>
                  </label>
                )}
                {Object.keys(cart).length ? (
                  <>
                    <div className="cart-items">
                      {Object.entries(cart).map(([id, quantity]) => (
                        <div className="cart-item" key={id}>
                          <div>
                            <strong>
                              {products.find((row) => row.id === id)?.name}
                            </strong>
                            {totals?.lines
                              .filter((l) => l.product_id === id && l.batch)
                              .map((l) => (
                                <small key={l.product_id}>
                                  Batch {l.batch} · expires {l.expires_on}
                                </small>
                              ))}
                            <small>
                              {money(
                                products.find((row) => row.id === id)
                                  ?.price_minor || 0,
                              )}{" "}
                              each,{" "}
                              {products.find((row) => row.id === id)
                                ?.tax_inclusive
                                ? "including tax"
                                : "before tax"}
                            </small>
                            {canManage && (
                              <label className="discount-field">
                                Discount · INR
                                <input
                                  aria-label={
                                    "Discount for " +
                                    products.find((p) => p.id === id)?.name
                                  }
                                  type="number"
                                  min="0"
                                  step="0.01"
                                  inputMode="decimal"
                                  value={discounts[id] || ""}
                                  placeholder="0.00"
                                  onChange={(e) =>
                                    setDiscounts({
                                      ...discounts,
                                      [id]: e.target.value,
                                    })
                                  }
                                />
                              </label>
                            )}
                          </div>
                          <input
                            aria-keyshortcuts="Alt+Q"
                            aria-label={
                              "Quantity for " +
                              products.find((row) => row.id === id)?.name
                            }
                            type="number"
                            min="0.001"
                            step="0.001"
                            value={quantity}
                            onChange={(event) =>
                              setCart({ ...cart, [id]: event.target.value })
                            }
                          />
                          <button
                            aria-label="Remove item"
                            onClick={() => {
                              const copy = { ...cart };
                              delete copy[id];
                              const next = { ...discounts };
                              delete next[id];
                              setDiscounts(next);
                              setCart(copy);
                            }}
                          >
                            ×
                          </button>
                        </div>
                      ))}
                    </div>
                    {totals ? (
                      <div
                        className="totals"
                        role="status"
                        aria-live="polite"
                        aria-atomic="true"
                      >
                        <div>
                          <span>Subtotal</span>
                          <span>{money(totals.subtotal_minor)}</span>
                        </div>
                        <div>
                          <span>GST</span>
                          <span>{money(totals.tax_minor)}</span>
                        </div>
                        <div className="total">
                          <strong>Total</strong>
                          <strong>{money(totals.total_minor)}</strong>
                        </div>
                      </div>
                    ) : (
                      <p className="muted">
                        {online
                          ? "Checking totals…"
                          : provisionalTotal()
                            ? "Estimated " +
                              provisionalTotal() +
                              " · server totals will be confirmed on sync."
                            : "Server totals will be confirmed on sync."}
                      </p>
                    )}
                    <label className="field">
                      Payment
                      <select
                        value={practice ? "practice" : tender}
                        onChange={(e) => {
                          setPractice(e.target.value === "practice");
                          if (e.target.value !== "practice")
                            setTender(e.target.value as Sale["tender"]);
                        }}
                      >
                        <option value="cash">Cash received</option>
                        <option value="external_pending">
                          Unpaid · collect later
                        </option>
                        <option value="practice">
                          Sandbox · practice only
                        </option>
                      </select>
                    </label>
                    <label className="field">
                      Place of supply · state code
                      <select
                        value={supply}
                        onChange={(e) => setSupply(e.target.value)}
                      >
                        {states.map((code) => (
                          <option value={code} key={code}>
                            {code === "36" ? "36 · Telangana" : code}
                          </option>
                        ))}
                      </select>
                    </label>
                    <p className="fine-print">
                      {practice
                        ? "Practice checks prices and stock online. No money or inventory moves."
                        : "Confirm the state code. Offline sales stay provisional until accepted."}
                    </p>
                    <button
                      className="primary full"
                      disabled={
                        busy ||
                        !store ||
                        (practice && !online) ||
                        (online && (!totals || offlineRestored))
                      }
                      onClick={finishSale}
                    >
                      {busy
                        ? "Saving…"
                        : practice
                          ? "Run practice checkout"
                          : online
                            ? tender === "cash"
                              ? "Record cash sale"
                              : "Issue unpaid invoice"
                            : "Save provisional sale"}{" "}
                      →
                    </button>
                  </>
                ) : (
                  <Empty>Your basket is ready for its first item.</Empty>
                )}
                {lastReceipt && (
                  <div className="receipt-ready">
                    <strong>Receipt ready</strong>
                    <img
                      alt="QR code for the new receipt"
                      src={"/api/v1/receipts/" + lastReceipt + "/qr"}
                    />
                    <a
                      className="button"
                      href={"/r/" + lastReceipt}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Open customer receipt →
                    </a>
                  </div>
                )}
              </Panel>
            </div>
          )}
          {view === "Checkout" &&
            online &&
            !offlineRestored &&
            store &&
            ["owner", "manager", "cashier"].includes(role) && (
              <HeldSales
                key={"HeldSales:" + tenant + ":" + store}
                store={store}
                tenant={tenant}
                sale={
                  totals &&
                  !practice &&
                  Object.keys(cart).length > 0 &&
                  Object.keys(cart).every((id) =>
                    products.some((p) => p.id === id),
                  )
                    ? sale()
                    : null
                }
                busy={busy}
                setBusy={setBusy}
                onSaved={() => {
                  setCart({});
                  setDiscounts({});
                  setCustomer("");
                  setCoupon("");
                  setLastReceipt("");
                  setTender("cash");
                  setSupply("");
                }}
                onIssue={(token) => {
                  setLastReceipt(token);
                  refresh().catch(tell);
                }}
              />
            )}
          {view === "Products" && (
            <div className="split-layout">
              <Panel title="Product catalog">
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Product</th>
                        <th>SKU</th>
                        <th>Price</th>
                        <th>GST</th>
                        <th>Stock</th>
                      </tr>
                    </thead>
                    <tbody>
                      {products.map((row) => (
                        <tr key={row.id}>
                          <td>
                            <strong>{row.name}</strong>
                          </td>
                          <td>{row.sku}</td>
                          <td>{money(row.price_minor)}</td>
                          <td>
                            {row.tax_bps / 100}%{" "}
                            {row.tax_inclusive ? "included" : "extra"}
                          </td>
                          <td>
                            <span
                              className={
                                Number(row.stock) < row.reorder_level
                                  ? "low-stock"
                                  : ""
                              }
                            >
                              {row.stock}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {!products.length && (
                  <Empty>Your product catalog starts here.</Empty>
                )}
              </Panel>
              {["owner", "manager", "inventory"].includes(role) && (
                <div className="stack">
                  <Panel
                    key={store + ":" + activeDefaults?.revision}
                    title="Add a product"
                  >
                    <Form
                      onSubmit={async (data) => {
                        await mutate("/products", {
                          name: value(data, "name"),
                          sku: value(data, "sku"),
                          price_minor: paise(data, "price"),
                          track_cost: data.has("track_cost"),
                          tax_inclusive: data.has("tax_inclusive"),
                          tax_bps: Math.round(Number(value(data, "tax")) * 100),
                          unit: value(data, "unit"),
                          category: value(data, "category"),
                          variant_group: value(data, "variant_group"),
                          variant: value(data, "variant"),
                          barcode: value(data, "barcode") || null,
                          pack_unit: value(data, "pack_unit"),
                          pack_size: value(data, "pack_size") || "1",
                          batch_tracking: data.has("batch_tracking"),
                        });
                        await refresh();
                        setNotice("Product added. Add opening stock below.");
                      }}
                    >
                      <Field label="Product name" name="name" />
                      <Field label="SKU or barcode" name="sku" />
                      <div className="form-pair">
                        <Field
                          label="Unit price · INR"
                          name="price"
                          type="number"
                          min="0"
                          step="0.01"
                        />
                        <Field
                          label="GST rate · %"
                          name="tax"
                          type="number"
                          min="0"
                          max="100"
                          step="0.01"
                          defaultValue={
                            (activeDefaults?.default_tax_bps ?? 0) / 100
                          }
                        />
                      </div>
                      <label>
                        <input
                          type="checkbox"
                          name="tax_inclusive"
                          defaultChecked={
                            activeDefaults?.price_includes_tax ?? false
                          }
                        />{" "}
                        Price includes GST
                      </label>
                      <Field label="Unit" name="unit" defaultValue="unit" />
                      <details className="batch-input">
                        <summary>Variants, packs and expiry</summary>
                        <Field
                          label="Inventory category"
                          name="category"
                          required={false}
                        />
                        <Field
                          label="Alternate barcode"
                          name="barcode"
                          maxLength={64}
                          required={false}
                        />
                        <div className="form-pair">
                          <Field
                            label="Variant group"
                            name="variant_group"
                            required={false}
                          />
                          <Field
                            label="Variant option"
                            name="variant"
                            required={false}
                          />
                        </div>
                        <div className="form-pair">
                          <Field
                            label="Pack unit"
                            name="pack_unit"
                            required={false}
                          />
                          <Field
                            label="Base units per pack"
                            name="pack_size"
                            type="number"
                            step=".001"
                            min=".001"
                            required={false}
                          />
                        </div>
                        <label>
                          <input type="checkbox" name="batch_tracking" /> Track
                          batches and expiry dates
                        </label>
                        <p>
                          Enter prices and costs per base unit. Each sale uses
                          the earliest unexpired batch with enough units.
                        </p>
                      </details>
                      <label>
                        <input name="track_cost" type="checkbox" /> Track
                        average cost per store
                      </label>
                      <p className="fine-print">
                        Choose at creation. Costed products require a cost for
                        opening stock and purchases.
                      </p>
                      <button className="primary full">Add product</button>
                    </Form>
                  </Panel>
                  <Panel title="Adjust stock">
                    <Form
                      onSubmit={async (data) => {
                        await sendStockOrOfferRequest(
                          tenant,
                          canManage
                            ? "/inventory/adjust"
                            : "/inventory/adjustments",
                          {
                            ...lotData(data),
                            input_unit: value(data, "input_unit") || null,
                            store_id: store,
                            product_id: value(data, "product"),
                            quantity: value(data, "quantity"),
                            ...(value(data, "unit_cost")
                              ? { unit_cost_minor: paise(data, "unit_cost") }
                              : {}),
                            reason: value(data, "reason"),
                          },
                        );
                        await refresh();
                        setNotice(
                          canManage
                            ? "Stock adjustment recorded."
                            : "Sent for manager approval.",
                        );
                      }}
                    >
                      <label className="field">
                        Product
                        <select aria-label="Product" name="product" required>
                          <option value="">Choose product</option>
                          {products.map((row) => (
                            <option key={row.id} value={row.id}>
                              {row.name}
                            </option>
                          ))}
                        </select>
                      </label>
                      <Field
                        label="Quantity change · use minus to reduce"
                        name="quantity"
                        type="number"
                        step="0.001"
                      />
                      <Field
                        label="Unit cost · INR for costed additions"
                        name="unit_cost"
                        type="number"
                        min="0"
                        step="0.01"
                        required={false}
                      />
                      <Field
                        label="Pack unit · leave blank for base units"
                        name="input_unit"
                        required={false}
                      />
                      <LotFields />
                      <Field label="Reason" name="reason" minLength={3} />
                      <button className="button full">
                        {canManage ? "Record adjustment" : "Request adjustment"}
                      </button>
                    </Form>
                  </Panel>
                  {canManage && (
                    <AdjustmentReview
                      key={"AdjustmentReview:" + tenant + ":" + store}
                      tenant={tenant}
                      store={store}
                      refresh={refresh}
                    />
                  )}
                </div>
              )}
            </div>
          )}
          {view === "Invoices" && (
            <Panel
              title="Invoice register"
              action={
                <a
                  className="button"
                  href="/api/v1/export/invoices.csv"
                  onClick={async (event) => {
                    event.preventDefault();
                    try {
                      const response = await fetch(
                        "/api/v1/export/invoices.csv",
                        { headers: { "X-Tenant": tenant } },
                      );
                      if (!response.ok) throw new Error("Export failed");
                      const url = URL.createObjectURL(await response.blob());
                      const link = document.createElement("a");
                      link.href = url;
                      link.download = "invoices.csv";
                      link.click();
                      URL.revokeObjectURL(url);
                    } catch (reason) {
                      tell(reason);
                    }
                  }}
                >
                  Export CSV ↓
                </a>
              }
            >
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Invoice</th>
                      <th>Date</th>
                      <th>Amount</th>
                      <th>Payment</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoices.map((row) => (
                      <tr key={row.id}>
                        <td>
                          <strong>{row.number}</strong>
                        </td>
                        <td>{row.snapshot.issued_on}</td>
                        <td>{money(row.total_minor)}</td>
                        <td>
                          {row.refunded_minor
                            ? row.refunded_minor === row.total_minor
                              ? "Fully returned"
                              : "Partially returned"
                            : row.payment_status.replaceAll("_", " ")}
                        </td>
                        <td className="table-actions">
                          <button
                            onClick={async () => {
                              try {
                                const link = await api<{
                                  receipt_token: string;
                                }>(
                                  "/invoices/" + row.id + "/receipt-link",
                                  { method: "POST" },
                                  tenant,
                                );
                                setLastReceipt(link.receipt_token);
                                setNotice(
                                  "New receipt link created. Previous link has expired.",
                                );
                              } catch (reason) {
                                tell(reason);
                              }
                            }}
                          >
                            Receipt
                          </button>
                          <ReceiptQueue
                            key={tenant + row.id}
                            tenant={tenant}
                            id={row.id}
                          />
                          {canManage && (
                            <InvoiceReturns
                              key={tenant + row.id + row.refunded_minor}
                              invoice={row}
                              tenant={tenant}
                              onChanged={refresh}
                            />
                          )}
                          {canManage && !row.refunded_minor && (
                            <button
                              onClick={async () => {
                                const reason = window.prompt(
                                  "Reason for full return. Sellable stock will be restored. Record any cash payout separately.",
                                );
                                if (!reason) return;
                                try {
                                  await api(
                                    "/invoices/" + row.id + "/refund",
                                    {
                                      method: "POST",
                                      body: JSON.stringify({
                                        reason,
                                        restock: true,
                                      }),
                                      headers: {
                                        "Idempotency-Key": crypto.randomUUID(),
                                      },
                                    },
                                    tenant,
                                  );
                                  await refresh();
                                  setNotice(
                                    "Return recorded and stock restored. Check payout status under Returns.",
                                  );
                                } catch (reason) {
                                  tell(reason);
                                }
                              }}
                            >
                              Refund
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {!invoices.length && (
                <Empty>Issued invoices will appear here.</Empty>
              )}
              {lastReceipt && (
                <p className="receipt-link">
                  <a
                    href={"/r/" + lastReceipt}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open latest receipt link →
                  </a>
                </p>
              )}
            </Panel>
          )}
          {view === "Customers" && (
            <div className="split-layout">
              <Panel title="Customer directory">
                <div className="rows">
                  {customers.map((row) => (
                    <div className="row" key={row.id}>
                      <span className="avatar">{row.name[0]}</span>
                      <div>
                        <strong>{row.name}</strong>
                        <small>
                          {row.contact || "No contact details"} ·{" "}
                          {row.purchases} purchases{" "}
                          {row.segment &&
                            " · " + row.segment.replaceAll("_", " ")}
                        </small>
                      </div>
                      <div className="right">
                        {row.points !== null && (
                          <strong>{row.points} pts</strong>
                        )}
                        {row.net_spend_minor !== undefined && (
                          <small>
                            Net spend {money(row.net_spend_minor)}
                            {row.last_purchase_on &&
                              " · Last purchase " + row.last_purchase_on}
                          </small>
                        )}
                        {canManage && (
                          <>
                            {[true, false].map((granted) => (
                              <button
                                key={String(granted)}
                                onClick={async () => {
                                  if (
                                    !window.confirm(
                                      granted
                                        ? "Record this customer’s explicit marketing opt-in?"
                                        : "Withdraw this customer’s marketing permission?",
                                    )
                                  )
                                    return;
                                  try {
                                    await mutate("/consents", {
                                      customer_id: row.id,
                                      purpose: "marketing",
                                      granted,
                                      policy_version: "operator-v1",
                                    });
                                    setNotice("Consent choice recorded.");
                                  } catch (reason) {
                                    tell(reason);
                                  }
                                }}
                              >
                                {granted
                                  ? "Record consent"
                                  : "Withdraw consent"}
                              </button>
                            ))}
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
                {canManage && <Segments key={tenant} tenant={tenant} />}
                {!customers.length && (
                  <Empty>
                    Add customers when they choose to share their details.
                  </Empty>
                )}
              </Panel>
              <Panel title="Add customer">
                <Form
                  onSubmit={async (data) => {
                    await mutate("/customers", {
                      name: value(data, "name"),
                      contact: value(data, "contact"),
                      tags: value(data, "tags"),
                    });
                    await refresh();
                  }}
                >
                  <Field label="Name" name="name" />
                  <Field
                    label="Email or phone · optional"
                    name="contact"
                    required={false}
                  />
                  <Field label="Tags · optional" name="tags" required={false} />
                  <p className="fine-print">
                    Creating a profile leaves marketing consent pending.
                  </p>
                  <button className="primary full">Add customer</button>
                </Form>
              </Panel>
              {(canManage || role === "support") && (
                <DirectoryPanel
                  key={tenant + role}
                  tenant={tenant}
                  owner={role === "owner"}
                  support={role === "support"}
                  refresh={refresh}
                />
              )}
            </div>
          )}
          {view === "Campaigns" && (
            <div className="split-layout">
              <Panel title="Local previews">
                <div className="rows">
                  {campaigns.map((row) => (
                    <div className="campaign" key={row.id}>
                      <div>
                        <strong>{row.title}</strong>
                        <small>
                          {row.status.replaceAll("_", " ")} ·{" "}
                          {row.audience.replaceAll("_", " ")}
                        </small>
                      </div>
                      <p>{row.message}</p>
                      <p>
                        Up to {row.recipient_cap} recipients
                        {row.scheduled_at
                          ? " · Available from " +
                            new Date(row.scheduled_at * 1000).toLocaleString()
                          : ""}
                      </p>
                      {!row.reviewed && (
                        <>
                          {row.status !== "paused" && (
                            <CampaignReview
                              tenant={tenant}
                              id={row.id}
                              refresh={refresh}
                            />
                          )}
                          <Form
                            onSubmit={async () => {
                              await api(
                                "/campaigns/" +
                                  row.id +
                                  "/state?state=" +
                                  (row.status === "paused"
                                    ? "resume"
                                    : "pause"),
                                { method: "POST" },
                                tenant,
                              );
                              await refresh();
                            }}
                          >
                            <button>
                              {row.status === "paused"
                                ? "Resume previews"
                                : "Pause previews"}
                            </button>
                          </Form>
                          <button
                            className="button"
                            onClick={async () => {
                              try {
                                const result = await api<{
                                  local_previews: number;
                                }>(
                                  "/campaigns/" + row.id + "/preview-send",
                                  { method: "POST" },
                                  tenant,
                                );
                                setNotice(
                                  result.local_previews +
                                    " local previews created. Live messages sent 0.",
                                );
                                await refresh();
                              } catch (reason) {
                                tell(reason);
                              }
                            }}
                          >
                            Create eligible previews
                          </button>
                        </>
                      )}
                    </div>
                  ))}
                </div>
                {!campaigns.length && (
                  <Empty>Create a campaign to preview your message.</Empty>
                )}
              </Panel>
              <Panel title="New campaign">
                <Form
                  onSubmit={async (data) => {
                    await mutate("/campaigns", {
                      title: value(data, "title"),
                      message: value(data, "message"),
                      channel: value(data, "channel"),
                      audience: value(data, "audience"),
                      scheduled_at: value(data, "scheduled")
                        ? Math.floor(
                            new Date(value(data, "scheduled")).getTime() / 1000,
                          )
                        : null,
                      recipient_cap: Number(value(data, "cap")),
                    });
                    await refresh();
                  }}
                >
                  <label className="field">
                    Test channel
                    <select name="channel">
                      {["local", "email", "sms", "whatsapp", "push"].map(
                        (c) => (
                          <option key={c}>{c}</option>
                        ),
                      )}
                    </select>
                  </label>
                  <Field label="Campaign title" name="title" />
                  <Field
                    label="Recipient limit"
                    name="cap"
                    type="number"
                    min={1}
                    max={10000}
                    defaultValue={1000}
                  />
                  <Field
                    label="Allow manual previews from · local time"
                    name="scheduled"
                    type="datetime-local"
                    required={false}
                  />
                  <label className="field">
                    Audience
                    <select name="audience">
                      <option value="all">All eligible customers</option>
                      <option value="high_value">
                        High value · ₹1,000 or more
                      </option>
                      <option value="regular">
                        Regular · 2 or more purchases
                      </option>
                      <option value="new">New · 1 purchase</option>
                      <option value="lapsed">Lapsed · over 90 days</option>
                      <option value="no_purchase">No purchases</option>
                    </select>
                  </label>
                  <small>
                    Returns reduce spend. Lapsed takes priority, then high
                    value, then frequency.
                  </small>
                  <label className="field">
                    Message
                    <textarea name="message" required maxLength={1000} />
                  </label>
                  <p className="fine-print">
                    Enable local messaging in Integrations before scheduling.
                    Every channel runs in the local sandbox.
                  </p>
                  <button className="primary full">Save campaign</button>
                </Form>
              </Panel>
              <SponsoredDesk
                key={tenant}
                tenant={tenant}
                owner={role === "owner"}
              />
              <CampaignCalendar
                onConflict={(message) => {
                  if (
                    accountId.current === profile.user.id &&
                    scope.current.tenant === tenant &&
                    scope.current.view === view
                  )
                    setError(message);
                }}
                key={
                  tenant +
                  JSON.stringify(
                    campaigns.map((c) => [c.id, c.status, c.reviewed]),
                  )
                }
                tenant={tenant}
                owner={role === "owner"}
                refresh={refresh}
              />
            </div>
          )}
          {view === "My wallet" && (
            <div className="split-layout">
              <Panel
                title="Saved receipts"
                action={
                  <span className="muted" role="status">
                    {wallet.length} on page {receiptPage + 1}
                  </span>
                }
              >
                <label className="field">
                  Search your receipts
                  <input
                    type="search"
                    value={walletQuery}
                    placeholder="Merchant, item, SKU, date or notes"
                    maxLength={200}
                    onChange={(e) => {
                      setReceiptPage(0);
                      setWalletQuery(e.target.value);
                    }}
                  />
                </label>
                <WalletFilters
                  query={filters}
                  onApply={(next) => {
                    setReceiptPage(0);
                    setFilters(next);
                  }}
                />
                <div className="wallet-grid">
                  {wallet.map((row) => (
                    <article className="wallet-card" key={row.id}>
                      <div>
                        <span className="receipt-symbol" aria-hidden="true">
                          ▤
                        </span>
                        <span className="tag">
                          {row.provenance === "issuer"
                            ? "Merchant issued"
                            : row.provenance === "reviewed_scan"
                              ? "Reviewed scan"
                              : "Personal entry"}
                        </span>
                      </div>
                      <h3>{row.merchant}</h3>
                      <a
                        className="text-button"
                        href={"/api/v1/wallet/" + row.id + "/portable"}
                        download
                      >
                        Download JSON with private notes
                      </a>
                      <p>
                        {row.purchased_on} · {row.category}
                      </p>
                      <strong>{money(row.amount_minor, row.currency)}</strong>
                      <PurchaseCare row={row} />
                      {row.warranty_until && (
                        <p className="warranty">
                          Warranty recorded through {row.warranty_until}
                        </p>
                      )}
                      {row.notes && <p>{row.notes}</p>}
                      {row.return_until && <p>Return by {row.return_until}</p>}
                      <details>
                        <summary>Edit dates and notes</summary>
                        <Form
                          key={JSON.stringify(row)}
                          onSubmit={async (data) => {
                            await api("/wallet/" + row.id, {
                              method: "PATCH",
                              body: JSON.stringify({
                                warranty_until: value(data, "warranty") || null,
                                return_until: value(data, "deadline") || null,
                                category: value(data, "category"),
                                notes: value(data, "notes"),
                              }),
                            });
                            await refresh();
                          }}
                        >
                          <Field
                            label="Return by"
                            name="deadline"
                            type="date"
                            required={false}
                            defaultValue={row.return_until || ""}
                          />
                          <Field
                            label="Warranty through"
                            name="warranty"
                            type="date"
                            required={false}
                            defaultValue={row.warranty_until || ""}
                          />
                          <Field
                            label="Expense category"
                            name="category"
                            maxLength={60}
                            defaultValue={row.category}
                          />
                          <label className="field">
                            Receipt notes
                            <textarea
                              name="notes"
                              maxLength={2000}
                              defaultValue={row.notes}
                            />
                          </label>
                          <button type="submit">Save receipt details</button>
                        </Form>
                      </details>
                      <ReceiptExpenses id={row.id} />
                      <WalletActions
                        id={row.id}
                        currency={row.currency}
                        warranty={!!row.warranty_until}
                        deadline={!!row.return_until}
                      />
                    </article>
                  ))}
                </div>
                {!wallet.length && (
                  <Empty>
                    {walletQuery || filters
                      ? "No matching receipts. Try changing the filters."
                      : "Claim a QR receipt or add a purchase to keep it here."}
                  </Empty>
                )}
                {(receiptPage > 0 || moreReceipts) && (
                  <nav aria-label="Receipt pages" className="receipt-pager">
                    <button
                      className="secondary"
                      disabled={!receiptPage}
                      onClick={() => setReceiptPage((n) => Math.max(0, n - 1))}
                    >
                      Previous receipts
                    </button>
                    <button
                      disabled={!moreReceipts}
                      onClick={() => setReceiptPage((n) => n + 1)}
                    >
                      Next receipts
                    </button>
                  </nav>
                )}
              </Panel>
              <div className="stack">
                <Rewards key={"rewards-" + profile.user.id} />
                <RenewalPanel key={"renewals-" + profile.user.id} />
                <ReminderFeed
                  key={profile.user.id}
                  revision={JSON.stringify(
                    wallet.map((r) => [r.id, r.return_until, r.warranty_until]),
                  )}
                />
                <Panel title="Add a purchase">
                  <Form
                    onSubmit={async (data) => {
                      const purchase = {
                        merchant: value(data, "merchant"),
                        purchased_on: value(data, "date"),
                        amount_minor: paise(data, "amount"),
                        currency: value(data, "currency"),
                      };
                      const suggestion = await api<{
                        duplicates: string[];
                        basis: string;
                        category: string;
                        truncated: boolean;
                      }>("/wallet/suggestions", {
                        method: "POST",
                        body: JSON.stringify(purchase),
                      });
                      if (
                        (suggestion.duplicates.length ||
                          suggestion.truncated) &&
                        !window.confirm(
                          suggestion.duplicates.length
                            ? "This merchant, date and amount match another purchase in your wallet. Save a separate purchase?"
                            : "Could not check every matching purchase. Save anyway?",
                        )
                      )
                        throw new Error(
                          "No purchase was added. You can review your entries above.",
                        );
                      let category = value(data, "category").trim();
                      if (!category && suggestion.basis === "saved_rule")
                        category = suggestion.category;
                      if (
                        !category &&
                        suggestion.category !== "Other" &&
                        window.confirm(
                          "Use the suggested category “" +
                            suggestion.category +
                            "”? Cancel to use Other.",
                        )
                      )
                        category = suggestion.category;
                      else if (!category && suggestion.category !== "Other")
                        category = "Other";
                      await api("/wallet", {
                        method: "POST",
                        body: JSON.stringify({
                          ...purchase,
                          ...(category ? { category } : {}),
                          notes: value(data, "notes"),
                        }),
                      });
                      await refresh();
                    }}
                  >
                    <Field label="Merchant" name="merchant" />
                    <label className="field">
                      Purchase currency
                      <select name="currency" defaultValue="INR">
                        {["INR", "USD", "EUR", "GBP", "AUD", "CAD"].map((c) => (
                          <option key={c}>{c}</option>
                        ))}
                      </select>
                    </label>
                    <Field label="Purchase date" name="date" type="date" />
                    <Field
                      label="Total · two decimal places"
                      name="amount"
                      type="number"
                      min="0"
                      step="0.01"
                    />
                    <Field
                      label="Category · leave blank for rules"
                      name="category"
                      required={false}
                    />
                    <Field
                      label="Notes · optional"
                      name="notes"
                      required={false}
                    />
                    <button className="primary full">Save purchase</button>
                  </Form>
                </Panel>
                <Panel title="Scan a receipt">
                  <Form
                    onSubmit={async (data) => {
                      await api("/documents", { method: "POST", body: data });
                      setNotice(
                        "Queued for OCR. Refresh the job list and review the result before saving.",
                      );
                    }}
                  >
                    <Field
                      label="Receipt · JPEG, PNG or one PDF page up to 5 MB"
                      name="file"
                      type="file"
                      accept="image/jpeg,image/png,application/pdf"
                    />
                    <button className="button full">Upload for review</button>
                  </Form>
                  <DocumentReview onError={tell} onSaved={refresh} />
                </Panel>
              </div>
            </div>
          )}
          {view === "Budgets" && (
            <div className="split-layout">
              <div className="stack">
                <Panel title="Monthly plans">
                  {budgets.map((row) => (
                    <div className="budget" key={row.id}>
                      <div>
                        <strong>{row.category}</strong>
                        <span>{row.month}</span>
                      </div>
                      <p>
                        {money(row.spent_minor, row.currency)} of{" "}
                        {money(row.limit_minor, row.currency)}
                      </p>
                      <progress
                        aria-label={row.category + " budget used"}
                        value={row.spent_minor}
                        max={row.limit_minor || 1}
                      />
                    </div>
                  ))}
                  {!budgets.length && (
                    <Empty>
                      Set a budget for a category to follow your spending.
                    </Empty>
                  )}
                </Panel>
                <WalletGroups key={profile.user.id} />
              </div>
              <div className="stack">
                <Panel title="Set a budget">
                  <Form
                    onSubmit={async (data) => {
                      await api("/budgets", {
                        method: "POST",
                        body: JSON.stringify({
                          month: value(data, "month"),
                          category: value(data, "category"),
                          limit_minor: paise(data, "amount"),
                          currency: value(data, "currency"),
                        }),
                      });
                      await refresh();
                    }}
                  >
                    <label className="field">
                      Budget currency
                      <select name="currency" defaultValue="INR">
                        {["INR", "USD", "EUR", "GBP", "AUD", "CAD"].map((c) => (
                          <option key={c}>{c}</option>
                        ))}
                      </select>
                    </label>
                    <Field label="Month" name="month" type="month" />
                    <Field
                      label="Category · match your receipt category"
                      name="category"
                    />
                    <Field
                      label="Monthly limit"
                      name="amount"
                      type="number"
                      min="0"
                      step="0.01"
                    />
                    <button className="primary full">Save budget</button>
                  </Form>
                </Panel>
                <ExpenseReport key={profile.user.id} />
              </div>
            </div>
          )}
          {view === "Accounting" && (
            <div className="stack">
              <Panel title="Trial balance · INR">
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Account</th>
                        <th>Debits</th>
                        <th>Credits</th>
                        <th>Balance</th>
                      </tr>
                    </thead>
                    <tbody>
                      {accounts.map((row) => (
                        <tr key={row.account}>
                          <td>{row.account.replaceAll("_", " ")}</td>
                          <td>{money(row.debit_minor)}</td>
                          <td>{money(row.credit_minor)}</td>
                          <td>{money(row.balance_minor)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {!accounts.length && (
                  <Empty>
                    Checkout and refunds create balanced journal entries.
                  </Empty>
                )}
                <p className="fine-print">
                  Accrual records include cost of goods sold for costed
                  products. Supplier invoices and statutory reports require
                  further implementation and accounting review.
                </p>
              </Panel>
              {["owner", "accountant"].includes(role) && (
                <FinancialTools
                  key={tenant}
                  tenant={tenant}
                  invoices={invoices}
                  refresh={refresh}
                />
              )}
            </div>
          )}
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
function DocumentReview({
  onError,
  onSaved,
}: {
  onError: (reason: unknown) => void;
  onSaved: () => Promise<void>;
}) {
  const [documents, setDocuments] = useState<
    {
      id: string;
      state: string;
      result: {
        text?: string;
        attempts?: number;
        error?: string;
        suggested_total_minor?: number | null;
        suggested_purchased_on?: string | null;
        suggested_items?: {
          name: string;
          quantity: number;
          total_minor: number;
        }[];
        warnings?: string[];
      };
    }[]
  >([]);
  async function load() {
    try {
      setDocuments(await api("/documents"));
    } catch (error) {
      onError(error);
    }
  }
  return (
    <div>
      <button className="text-button" onClick={load}>
        Refresh OCR jobs ↻
      </button>
      {documents.map((row) => (
        <div className="ocr-result" key={row.id}>
          <strong>{row.state.replaceAll("_", " ")}</strong>
          {row.state === "failed" && (
            <>
              <p role="alert">{row.result.error || "Scan failed."}</p>
              {(row.result.attempts ?? 1) < 3 ? (
                <Form
                  onSubmit={async () => {
                    await api("/documents/" + row.id + "/retry", {
                      method: "POST",
                      body: JSON.stringify({
                        attempts: row.result.attempts ?? 1,
                      }),
                    });
                    await load();
                  }}
                >
                  <button>Retry saved scan</button>
                </Form>
              ) : (
                <p>
                  Three attempts failed. Upload a clearer image or enter this
                  receipt manually.
                </p>
              )}
            </>
          )}
          <DocumentTools id={row.id} state={row.state} onChange={load} />
          {row.result.warnings?.some(
            (w) =>
              w.includes("mismatch") ||
              w.includes("inconsistent") ||
              w.includes("check_inclusive"),
          ) && (
            <p role="alert">
              The line amounts, tax or total may disagree. Compare the preview
              before saving.
            </p>
          )}
          {row.result.text && (
            <details>
              <summary>Extracted text · review required</summary>
              <pre>{row.result.text}</pre>
            </details>
          )}
          {row.result.suggested_total_minor != null && (
            <p>
              Suggested total in minor units ·{" "}
              {row.result.suggested_total_minor}
            </p>
          )}
          {row.result.suggested_purchased_on && (
            <p>Suggested date {row.result.suggested_purchased_on}</p>
          )}
          {(row.result.suggested_items?.length ?? 0) > 0 && (
            <details>
              <summary>Suggested items</summary>
              <ul>
                {row.result.suggested_items?.map((item, i) => (
                  <li key={i}>
                    {item.quantity} × {item.name} · {item.total_minor} minor
                    units
                  </li>
                ))}
              </ul>
            </details>
          )}
          {row.result.warnings?.includes("line_arithmetic_mismatch") && (
            <p>One or more lines did not add up. Check the original.</p>
          )}
          {row.state === "review_required" && (
            <Form
              onSubmit={async (data) => {
                await api("/documents/" + row.id + "/review", {
                  method: "POST",
                  body: JSON.stringify({
                    merchant: value(data, "merchant"),
                    purchased_on: value(data, "date"),
                    amount_minor: paise(data, "amount"),
                    currency: value(data, "currency").toUpperCase(),
                    category: value(data, "category"),
                    confirmed: data.has("confirmed"),
                  }),
                });
                await load();
                await onSaved();
              }}
            >
              <Field label="Scanned merchant" name="merchant" />
              <Field label="Date on receipt" type="date" name="date" />
              <Field
                label="Reviewed currency"
                name="currency"
                minLength={3}
                maxLength={3}
                pattern="[a-zA-Z]{3}"
                placeholder="INR"
              />
              <Field
                label="Reviewed total"
                type="number"
                name="amount"
                min="0"
                step="0.01"
                placeholder="Enter the printed total"
              />
              <Field
                label="Expense category"
                name="category"
                defaultValue="Other"
              />
              <label>
                <input name="confirmed" type="checkbox" required /> I checked
                these details against the receipt.
              </label>
              <button className="primary full">Save reviewed receipt</button>
            </Form>
          )}
          {row.state === "imported" && (
            <p role="status">Saved to your wallet.</p>
          )}
        </div>
      ))}
    </div>
  );
}
