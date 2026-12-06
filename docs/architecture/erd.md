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
