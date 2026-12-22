// A browser-held key protects copied records. Same-origin scripts can use it.
const encoder = new TextEncoder();
let cached: Promise<CryptoKey> | undefined;

async function deviceKey(): Promise<CryptoKey> {
  const candidate = await crypto.subtle.generateKey(
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
  return new Promise((resolve, reject) => {
    const open = indexedDB.open("openbillx-offline-keys", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("keys");
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const db = open.result;
      // Serialize first use across tabs so concurrent writers share the winning key.
      const tx = db.transaction("keys", "readwrite");
      const store = tx.objectStore("keys");
      const read = store.get("device");
      read.onsuccess = () => {
        if (!read.result) store.add(candidate, "device");
      };
      tx.oncomplete = () => {
        db.close();
        resolve(read.result ?? candidate);
      };
      tx.onabort = () => {
        db.close();
        reject(tx.error);
      };
    };
  });
}
function key() {
  return (cached ??= deviceKey().catch((error) => {
    cached = undefined;
    throw error;
  }));
}
export type Envelope = { iv: number[]; ciphertext: string };
export async function seal(value: unknown, purpose: string): Promise<Envelope> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const bytes = new Uint8Array(
    await crypto.subtle.encrypt(
      { name: "AES-GCM", iv, additionalData: encoder.encode(purpose) },
      await key(),
      encoder.encode(JSON.stringify(value)),
    ),
  );
  let binary = "";
  for (let i = 0; i < bytes.length; i += 8192)
    binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return { iv: Array.from(iv), ciphertext: btoa(binary) };
}
export async function unseal<T>(value: Envelope, purpose: string): Promise<T> {
  const raw = await crypto.subtle.decrypt(
    {
      name: "AES-GCM",
      iv: new Uint8Array(value.iv),
      additionalData: encoder.encode(purpose),
    },
    await key(),
    Uint8Array.from(atob(value.ciphertext), (c) => c.charCodeAt(0)),
  );
  return JSON.parse(new TextDecoder().decode(raw));
}
