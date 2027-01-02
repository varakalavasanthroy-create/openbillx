import { useEffect } from "react";
import {
  clearOfflineWorkspace,
  enableOfflineWorkspace,
} from "../offline-workspace";
import {
  api,
  ApiError,
  Invoice,
  lineEstimate,
  money,
  Sale,
  Totals,
} from "../api";
import {
  pending,
  Pending,
  removePending,
  savePending,
  syncPending,
} from "../outbox";
import type { Session } from "./useSession";

export function useOfflinePos(session: Session) {
  const {
    profile,
    view,
    tenant,
    stores,
    store,
    products,
    setNotice,
    setError,
    online,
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
    customer,
    setCustomer,
    coupon,
    setCoupon,
    setLastReceipt,
    tender,
    setTender,
    offlineRestored,
    supply,
    profileRevision,
    tell,
    refresh,
  } = session;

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
    devices,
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
        item.cess_bps,
        item.reverse_charge,
      );
    }
    return Number.isSafeInteger(total) ? money(total) : null;
  }
  function sale(): Sale {
    return {
      store_id: store,
      lines: Object.entries(cart).map(([product_id, quantity]) => {
        const p = products.find((item) => item.id === product_id)!;
        const device = devices[product_id];
        const numbers = (text: string) =>
          text
            .trim()
            .split(/[\s,]+/)
            .filter(Boolean);
        return {
          ...(device?.serial && { serial_numbers: numbers(device.serial) }),
          ...(device?.imei && { imei_numbers: numbers(device.imei) }),
          ...(device?.months && { warranty_months: Number(device.months) }),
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
            ...(p.cess_bps ? { cess_bps: p.cess_bps } : {}),
            ...(p.reverse_charge ? { reverse_charge: true } : {}),
          },
        };
      }),
      tender,
      place_of_supply: supply,
      ...(customer ? { customer_id: customer } : {}),
      ...(customer && coupon ? { coupon } : {}),
    };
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
      setDevices({});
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
      setDevices({});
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

  async function enableOffline() {
    if (!profile) return;
    const selected = stores.find((row) => row.id === store);
    if (!selected) return;
    const current = profileRevision.current;
    try {
      await enableOfflineWorkspace(profile, tenant, selected, products);
      if (current !== profileRevision.current) {
        await clearOfflineWorkspace();
        return;
      }
      setNotice("Offline checkout enabled on this device.");
    } catch (reason) {
      tell(reason);
    }
  }

  function disableOffline() {
    return clearOfflineWorkspace()
      .then(() => setNotice("Offline catalog removed."))
      .catch(tell);
  }

  return {
    enableOffline,
    disableOffline,
    finishSale,
    provisionalTotal,
    sale,
    sync,
  };
}

export type OfflinePos = ReturnType<typeof useOfflinePos>;
