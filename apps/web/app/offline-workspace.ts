import { seal, unseal } from "./offline-crypto";
import type { Product, Profile, Store } from "./api";

const STORAGE_KEY = "openbillx-offline-catalog-v1";
const CACHE_NAME = "openbillx-checkout-shell-v1";
const MAX_AGE = 24 * 60 * 60 * 1000;
const checkoutRoles = ["owner", "manager", "cashier"];

export type OfflineWorkspace = {
  userId: string;
  tenantId: string;
  role: string;
  store: Store;
  products: Product[];
  expires: number;
};

export async function readOfflineWorkspace(): Promise<OfflineWorkspace | null> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const saved = JSON.parse(raw);
    if (!saved?.ciphertext) {
      localStorage.removeItem(STORAGE_KEY);
      return null;
    }
    const value = await unseal<OfflineWorkspace>(saved, STORAGE_KEY);
    if (
      !value ||
      !Number.isFinite(value.expires) ||
      value.expires <= Date.now() ||
      value.expires > Date.now() + MAX_AGE ||
      !checkoutRoles.includes(value.role) ||
      !value.userId ||
      !value.tenantId ||
      !value.store?.id ||
      !Array.isArray(value.products) ||
      value.products.length > 200
    ) {
      if (localStorage.getItem(STORAGE_KEY) === raw)
        localStorage.removeItem(STORAGE_KEY);
      return null;
    }
    return value;
  } catch {
    return null;
  }
}

export async function clearOfflineWorkspace() {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {}
  if ("caches" in window) await caches.delete(CACHE_NAME);
}

export async function enableOfflineWorkspace(
  profile: Profile,
  tenantId: string,
  store: Store,
  products: Product[],
) {
  const member = profile.memberships.find((row) => row.tenant_id === tenantId);
  if (!member || !checkoutRoles.includes(member.role))
    throw new Error("A checkout role is required.");
  if (
    !navigator.onLine ||
    !window.isSecureContext ||
    !("serviceWorker" in navigator) ||
    !("caches" in window)
  )
    throw new Error(
      "Offline reload requires a secure browser and an online setup.",
    );
  if (!products.length || products.length > 200)
    throw new Error(
      "Load the current store catalog before enabling offline access.",
    );
  await navigator.serviceWorker.register("/offline-sw.js");
  const registration = await navigator.serviceWorker.ready;
  const worker = registration.active;
  if (!worker || new URL(worker.scriptURL).pathname !== "/offline-sw.js")
    throw new Error("Offline checkout could not start its service worker.");

  const resources = [
    ...performance.getEntriesByType("resource").map((entry) => entry.name),
    ...Array.from(
      document.querySelectorAll<HTMLScriptElement>("script[src]"),
    ).map((script) => script.src),
    ...Array.from(
      document.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"]'),
    ).map((link) => link.href),
  ].filter((raw) => {
    const url = new URL(raw, location.origin);
    return (
      url.origin === location.origin &&
      url.pathname.startsWith("/_next/static/")
    );
  });
  await new Promise<void>((resolve, reject) => {
    const channel = new MessageChannel();
    const timer = setTimeout(() => {
      channel.port1.close();
      reject(
        new Error("Offline files could not be saved. Stay online and retry."),
      );
    }, 18000);
    channel.port1.onmessage = (event) => {
      clearTimeout(timer);
      channel.port1.close();
      if (event.data?.ok) resolve();
      else reject(new Error("Offline files could not be saved."));
    };
    worker.postMessage(
      { type: "prime-checkout", assets: [...new Set(resources)] },
      [channel.port2],
    );
  });
  // Persist the checkout catalog and IDs, without a session token or personal receipt data.
  const row: OfflineWorkspace = {
    userId: profile.user.id,
    tenantId,
    role: member.role,
    store: { id: store.id, name: store.name },
    products: products.map(
      ({
        id,
        name,
        sku,
        price_minor,
        tax_bps,
        tax_inclusive,
        cess_bps,
        reverse_charge,
        reorder_level,
        stock,
        unit,
      }) => ({
        id,
        name,
        sku,
        price_minor,
        tax_bps,
        tax_inclusive,
        cess_bps,
        reverse_charge,
        reorder_level,
        stock,
        unit,
      }),
    ),
    expires: Date.now() + MAX_AGE,
  };
  localStorage.setItem(
    STORAGE_KEY,
    JSON.stringify(await seal(row, STORAGE_KEY)),
  );
}
