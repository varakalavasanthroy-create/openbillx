# Merchant module controls

Open Settings, then Open administration as an owner with access to all stores. A switch affects the entire tenant. Save the current revision with each change. On a conflict reload the latest state before retrying. A new tenant starts with the restaurant module enabled. Upgrade preserves previously used record types. Disabling a module hides its records without deleting them. Finish or cancel open kitchen tickets first.

A module permits only its local records and any separately implemented workflows. Its switch cannot authorize an external service. Use the standard checkout, return, stock and journal APIs for all financial changes. Do not use a free-form reference to store personal data or regulated identifiers.

| Module | Local exercise | Review before operational use |
|---|---|---|
| Restaurant | Open, cancel and close kitchen tickets and test disabled access | Food licensing, service charges, tax treatment, printers and aggregator reconciliation |
| Pharmacy | Toggle access to a synthetic reference | Pharmacy licensing, prescriptions, restricted drugs, batch recall, expiry and patient confidentiality |
| Electronics | Toggle an equipment reference | Serial ownership, warranty transfer, service history and privacy |
| Clothing | Toggle a garment reference | Variant-level stock, exchanges, size labelling and tax classification |
| Services | Toggle a booking reference | Cancellation rights, deposits, invoices and staff scheduling |
| Retail media | Toggle a campaign reference | Consent, labelling, advertiser verification, audience restrictions and attribution |

The module fixtures exercise each supported type and verify that toggles and reference records create no journal postings. General retail uses the shared core and has no separate switch. A reference alone cannot dispense medication, move stock, schedule staff or publish a campaign.
