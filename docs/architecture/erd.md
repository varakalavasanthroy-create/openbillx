# Core data relationships

```mermaid
erDiagram
  USER ||--o{ MEMBERSHIP : holds
  TENANT ||--o{ MEMBERSHIP : grants
  TENANT ||--o{ STORE : owns
  TENANT ||--o{ PRODUCT : catalogs
  STORE ||--o{ STOCK_MOVEMENT : records
  STORE ||--o{ INVOICE : issues
  INVOICE ||--o{ REFUND : reverses
  INVOICE ||--o{ JOURNAL : posts
  USER ||--o{ WALLET_RECEIPT : owns
  INVOICE ||--o| WALLET_RECEIPT : claimed
  CUSTOMER ||--o{ CONSENT : chooses
```

Invoice snapshots retain issuer, line and tax values. Stock and journals preserve history. User notes and warranty dates belong to the consumer wallet and preserve the original issuer snapshot.

## Store device identities

Each tenant is an isolation boundary for one organization. Organization ID and tenant ID are distinct opaque identifiers. The organization carries the operator-supplied name and revision, while the tenant owns the business display name, tax configuration and invoice sequence. Each store belongs to one tenant. A device references that tenant and store together. A single service credential references both the device and tenant. The two composite foreign keys reject inconsistent tenant IDs. The registration owner and audit actor remain user identities. Credentials have a separate lifecycle from membership, browser login and public receipt claims.

Retry records belong to the authenticated actor and optionally to a tenant. A tenant creation receipt stores the newly created tenant but uses an account-level retry key. A private request has no tenant. The table contains digests and resource IDs only. [Business setup and device access](../ops/tenant-devices.md) documents the boundaries.
