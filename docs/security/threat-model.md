# Threat model

Trust boundaries include browser, mobile device, membership, consumer identity, API, database, private document directory, OCR subprocess and optional providers. Abuse cases include forged tenant IDs, stolen receipt capabilities, session theft, malicious uploads, replayed sales, overselling, financial tampering and forged callbacks.

Controls include membership-derived scope, role checks, core RLS, immutable history triggers, hashed session/receipt capabilities, cookie origin checks, validated image limits, parameterized queries, stable retry keys, merchant-row locks and sandbox signatures. Tests cover implemented paths. Receipt logs, queues and private files need access control. Full data-role coverage, MFA/recovery, encrypted device storage, production ingress and complete scan coverage remain open.

## Flows and trust boundaries

```mermaid
flowchart LR
  subgraph Device["Untrusted customer or merchant device"]
    Web[Merchant web]
    Wallet[Consumer wallet]
    Mobile[Native apps]
    Queue[(Encrypted local queue)]
    POS[Opt-in POS file agent]
    Mobile <--> Queue
    Web <--> Queue
  end
  subgraph Ingress["TLS boundary"]
    Proxy[Web gateway]
    API[FastAPI session and membership checks]
    Proxy --> API
  end
  Web --> Proxy
  Wallet --> Proxy
  Mobile --> Proxy
  POS -->|Approved export| Proxy
  subgraph Backend["Private services"]
    DB[(PostgreSQL and event queues)]
    F[(Private documents)]
    AI[OCR worker]
    API -->|Scoped transaction| DB
    API -->|Exclusive file creation| F
    F -->|Read only| AI
    AI -->|Review suggestion| DB
  end
  External[Provider outside deployment] -.->|Disabled by default| Proxy
  API -.->|Operator export| Backup[Encrypted isolated backup]
```

The owner migration account and backup custodian form separate administrative boundaries. The application uses a restricted role. A QR link is an independent read capability. Authentication is required to attach a receipt to a wallet. Only server acceptance can turn a local sale into an invoice.

## Risk review

Likelihood and impact are ordinal engineering judgments before controls. High impact includes cross-customer access, money loss, credential loss or unrecoverable history. Owners must verify mitigations again for their deployment.

| Abuse case | Likelihood | Impact | Remediation owner | Control and next verification |
|---|---|---|---|---|
| Tenant escape | Medium | High | Identity | Derive active membership and RLS scope. Test each new table with a restricted role. |
| IDOR | High | High | API | Scope wallet, sale and file IDs before lookup. Replay a second account's identifiers. |
| Receipt token leaks | Medium | High | Operations | Use templates in logs, short validity, no-store and revocation. Check upstream proxy logs independently. |
| Account takeover | High | High | Identity | Offer MFA and one-use recovery. Review shared rate limiting and delivery of recovery proof. |
| Privilege escalation | Medium | High | Identity | Lock role and assignment changes. Exercise last-store removal during a sale. |
| Coupon abuse | Medium | Medium | CRM | Disable unsupported issuance. Require one durable redemption per eligible customer and prove concurrent rejection before enablement. |
| Malicious uploads | High | High | Data | Limit encoded bytes and pixels, allowlist decoders, isolate OCR. Test decompression limits and parser updates. |
| SSRF | Medium | High | Integrations | Accept local approved input only. Require destination allowlists and egress controls for future outbound connectors. |
| Webhook forgery | High | High | Finance | Keep live providers off. Exercise signed local event validation and require provider-specific replay windows. |
| Invoice tampering | Medium | High | Billing | Enforce immutable invoice and journal history. Verify direct update and deletion rejection after migrations. |
| Offline replay | High | High | Mobile | Use scoped idempotency keys with payload checks. Test lost responses and conflicts on signed devices. |
| Model prompt injection | Medium | High | Data | Keep OCR untrusted and the metric grammar finite. Reject query syntax and require human review before posting. |
| Secret leakage | Medium | High | Operations | Exclude secrets from images and logs. Inspect artifacts, rotate exposed keys and retest backup decryption. |
