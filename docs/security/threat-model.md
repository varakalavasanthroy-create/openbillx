# Threat model

Trust boundaries include browser, mobile device, membership, consumer identity, API, database, private document directory, OCR subprocess and optional providers. Abuse cases include forged tenant IDs, stolen receipt capabilities, session theft, malicious uploads, replayed sales, overselling, financial tampering and forged callbacks.

Controls include membership-derived scope, role checks, core RLS, immutable history triggers, hashed session/receipt capabilities, cookie origin checks, validated image limits, parameterized queries, stable retry keys, merchant-row locks and sandbox signatures. Tests cover implemented paths. Receipt logs, queues and private files need access control. Full data-role coverage, MFA/recovery, encrypted device storage, production ingress and complete scan coverage remain open.
