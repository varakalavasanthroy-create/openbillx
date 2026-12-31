export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  options: RequestInit = {},
  tenant?: string,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  if (tenant) headers.set("X-Tenant", tenant);
  const response = await fetch("/api/v1" + path, {
    ...options,
    headers,
    credentials: "same-origin",
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok)
    throw new ApiError(
      typeof data.detail === "string"
        ? data.detail
        : "Please check the form fields.",
      response.status,
    );
  return data;
}
export const money = (value: number, currency = "INR") =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency }).format(
    value / 100,
  );
export type Product = {
  id: string;
  name: string;
  sku: string;
  price_minor: number;
  barcode?: string | null;
  variant_group?: string;
  variant?: string;
  category?: string;
  batch_tracking?: boolean;
  track_cost?: boolean;
  tax_inclusive?: boolean;
  tax_bps: number;
  stock: string;
  unit: string;
  reorder_level: number;
};
export type Store = { id: string; name: string };
export type Line = {
  product_id: string;
  quantity: string;
  discount_minor?: number;
  quote?: { price_minor: number; tax_bps: number; tax_inclusive: boolean };
};
export type Sale = {
  coupon?: string;
  store_id: string;
  customer_id?: string;
  lines: Line[];
  tender: "cash" | "external_pending";
  place_of_supply: string;
};
export type Totals = {
  total_minor: number;
  tax_minor: number;
  subtotal_minor: number;
  lines: {
    batch?: string;
    expires_on?: string;
    product_id: string;
    quantity: string;
    name: string;
    total_minor: number;
  }[];
};
export type Invoice = {
  id: string;
  number: string;
  total_minor: number;
  refunded_minor: number;
  payment_status: string;
  created_at: string;
  receipt_token?: string;
  snapshot: Totals & {
    template?: {
      language: "en" | "te" | "hi" | "ta";
      paper: "58" | "80";
      footer: string;
    };
    tender: Sale["tender"];
    merchant: string;
    number: string;
    issued_on: string;
  };
};
export type Wallet = {
  id: string;
  merchant: string;
  purchased_on: string;
  amount_minor: number;
  currency: string;
  category: string;
  notes: string;
  warranty_until: string | null;
  return_until: string | null;
  provenance: string;
};
export type Customer = {
  id: string;
  name: string;
  contact: string;
  tags: string;
  points: number | null;
  last_purchase_on?: string | null;
  net_spend_minor?: number;
  purchases: number;
  segment?: string;
};
export type Campaign = {
  reviewed: boolean;
  scheduled_at: number | null;
  recipient_cap: number;
  id: string;
  title: string;
  message: string;
  channel: string;
  audience: string;
  status: string;
};
export type Budget = {
  id: string;
  month: string;
  category: string;
  currency: string;
  limit_minor: number;
  spent_minor: number;
};
export type Member = { tenant_id: string; business: string; role: string };
export type Profile = {
  user: { id: string; name: string; email: string };
  memberships: Member[];
};

// Whole units only. Provisional estimates never authorize issuance.
export function lineEstimate(
  price: number,
  count: number,
  bps: number,
  inclusive: boolean,
  discount = 0,
) {
  const base = BigInt(price) * BigInt(count) - BigInt(discount);
  return Number(
    inclusive
      ? base
      : base + (base * BigInt(bps) + BigInt(5000)) / BigInt(10000),
  );
}
