import { useCallback, useEffect, useRef, useState } from "react";
import {
  clearOfflineWorkspace,
  readOfflineWorkspace,
} from "../offline-workspace";
import { type Defaults } from "../store-defaults";
import {
  api,
  ApiError,
  Budget,
  Campaign,
  Customer,
  Invoice,
  Product,
  Profile,
  Sale,
  Store,
  Totals,
  Wallet,
} from "../api";
import { clearPending, pending, pendingForUser, Pending } from "../outbox";

export type View =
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

export function signalSessionChanged() {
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

export function useSession() {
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
  const [devices, setDevices] = useState<
    Record<
      string,
      {
        serial?: string;
        imei?: string;
        months?: string;
      }
    >
  >({});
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
  const profileRequest = useRef<AbortController | null>(null);
  const viewRequest = useRef<AbortController | null>(null);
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
    viewRequest.current?.abort();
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
    setDevices({});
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
    profileRequest.current?.abort();
    const controller = new AbortController();
    profileRequest.current = controller;
    try {
      const row = await api<Profile>("/me", { signal: controller.signal });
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
      profileRequest.current?.abort();
      viewRequest.current?.abort();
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
    setDevices({});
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
    // A late callback must not cancel a new account's in-flight catalog fetch.
    if (
      accountId.current !== expected ||
      scope.current.tenant !== tenant ||
      scope.current.store !== store ||
      scope.current.view !== view
    )
      return;
    const sequence = ++refreshIndex.current;
    viewRequest.current?.abort();
    const controller = new AbortController();
    viewRequest.current = controller;
    const current = () =>
      !controller.signal.aborted &&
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
        const data = await api<T>(
          path,
          { signal: controller.signal },
          merchantScope,
        );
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
  async function mutate(path: string, data: unknown, method = "POST") {
    return api(path, { method, body: JSON.stringify(data) }, tenant);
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
      profileRequest.current?.abort();
      accountId.current = null;
      clearSessionView();
      setProfile(null);
      setTenant("");
      signalSessionChanged();
      setCart({});
      setDiscounts({});
      setDevices({});
      setPractice(false);
      setSupply("");
      setLastReceipt("");
    } catch (reason) {
      tell(reason);
    }
  }

  return {
    profile,
    loading,
    registering,
    setRegistering,
    view,
    setView,
    tenant,
    setTenant,
    stores,
    setStores,
    store,
    setStore,
    products,
    setProducts,
    invoices,
    customers,
    campaigns,
    wallet,
    budgets,
    notice,
    setNotice,
    error,
    setError,
    online,
    queue,
    setQueue,
    busy,
    setBusy,
    discounts,
    setDiscounts,
    devices,
    setDevices,
    practice,
    setPractice,
    setSupply,
    cart,
    setCart,
    totals,
    setTotals,
    search,
    setSearch,
    customer,
    setCustomer,
    coupon,
    setCoupon,
    lastReceipt,
    setLastReceipt,
    walletQuery,
    setWalletQuery,
    filters,
    setFilters,
    receiptPage,
    setReceiptPage,
    moreReceipts,
    kitchenEnabled,
    tender,
    setTender,
    reportRange,
    setReportRange,
    summary,
    offlineRestored,
    setPreferences,
    catalogStore,
    setCatalogStore,
    accounts,
    integrations,
    activeDefaults,
    supply,
    profileRevision,
    accountId,
    scope,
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
  };
}

export type Session = ReturnType<typeof useSession>;
export type ActiveSession = Session & { profile: Profile };
