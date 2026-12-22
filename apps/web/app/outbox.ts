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
export async function pending(user: string, tenant: string) {
  return (
    (await operation("readonly", (store) => store.getAll())) as Pending[]
  ).filter((row) => row.user === user && row.tenant === tenant);
}
export async function savePending(row: Pending) {
  await operation("readwrite", (store) => store.put(row));
}
export async function removePending(id: string) {
  await operation("readwrite", (store) => store.delete(id));
}
export async function clearPending(user: string) {
  const all = (await operation("readonly", (store) =>
    store.getAll(),
  )) as Pending[];
  for (const row of all.filter((row) => row.user === user))
    await removePending(row.id);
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
  return (
    (await operation("readonly", (store) => store.getAll())) as Pending[]
  ).filter((row) => row.user === user);
}
