import { seal, unseal, type Envelope } from "./offline-crypto";
import { api, ApiError, Sale } from "./api";
export type Pending = {
  id: string;
  user: string;
  tenant: string;
  sale: Sale;
  created: string;
  error?: string;
};
function database(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("grove-provisional-sales", 1);
    request.onupgradeneeded = () =>
      request.result.createObjectStore("sales", { keyPath: "id" });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}
async function operation<T>(
  mode: IDBTransactionMode,
  action: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const db = await database();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction("sales", mode);
    const request = action(transaction.objectStore("sales"));
    transaction.oncomplete = () => {
      db.close();
      resolve(request.result);
    };
    transaction.onerror = () => {
      db.close();
      reject(transaction.error);
    };
    transaction.onabort = () => {
      db.close();
      reject(transaction.error);
    };
  });
}
type Stored = { id: string } & Envelope;
async function readPending() {
  const rows: (Stored | Pending)[] = await operation("readonly", (store) =>
    store.getAll(),
  );
  return Promise.all(
    rows.map(async (row) => {
      if ("ciphertext" in row) return unseal<Pending>(row, "sale:" + row.id);
      // Upgrade old outboxes without resurrecting a sale already synced by another tab.
      const encrypted = await seal(row, "sale:" + row.id);
      await operation("readwrite", (store) => {
        const read = store.get(row.id);
        read.onsuccess = () => {
          if (read.result?.sale) store.put({ id: row.id, ...encrypted });
        };
        return read;
      });
      return row;
    }),
  );
}
export async function pending(user: string, tenant: string) {
  return (await pendingForUser(user)).filter((row) => row.tenant === tenant);
}
export async function savePending(row: Pending) {
  const encrypted = await seal(row, "sale:" + row.id);
  await operation("readwrite", (store) =>
    store.put({ id: row.id, ...encrypted }),
  );
}
export async function removePending(id: string) {
  await operation("readwrite", (store) => store.delete(id));
}
export async function clearPending(user: string) {
  for (const row of await pendingForUser(user)) await removePending(row.id);
}
export async function syncPending(user: string, tenant: string) {
  for (const row of await pending(user, tenant)) {
    try {
      await api(
        "/pos/checkout",
        {
          method: "POST",
          body: JSON.stringify(row.sale),
          headers: { "Idempotency-Key": row.id, "X-Checkout-Actor": row.user },
        },
        tenant,
      );
      await removePending(row.id);
    } catch (error) {
      if (error instanceof ApiError && error.status < 500) {
        await savePending({ ...row, error: error.message });
        continue;
      }
      throw error;
    }
  }
}

export async function pendingForUser(user: string) {
  return (await readPending()).filter((row) => row.user === user);
}
