# Coverage by source

Each row links a research input to a design decision and its primary requirement. The implementation status applies only to that requirement. It establishes neither feature parity nor verification of the original market claim. Read the [observation log](../research/verification-recovery.csv) for retrieval limits and the [tracker](traceability.csv) for the complete obligation, tests and open work.

See the [joined source matrix](source-matrix.csv) for feature scope, code, test references, live status and unresolved evidence. The [platform breakdown](evidence-summary.md) reconciles actual source counts and the [complete register](review-matrix.csv) lists each requirement.

## Priorities

| Opportunity | Priority | Platforms | Stage | Related requirement | Scope |
|---|---|---|---|---|---|
| [GAP-001 · Universal POS Print-Spooler & Webhook Interceptor](user-stories/GAP-001.md) | P0 | desktop agent, API | [12](../implementation/handoffs/stage-12.md) | REQ-INT-001 | in_progress |
| [GAP-002 · Offline-First Mobile POS & GST Billing (Rule 46)](user-stories/GAP-002.md) | P0 | web, Android, iOS | [05](../implementation/handoffs/stage-05.md) | REQ-POS-001 | in_progress |
| [GAP-003 · Dual-Path Delivery: WhatsApp Utility + App-Free QR](user-stories/GAP-003.md) | P0 | web, Android, iOS, API | [05](../implementation/handoffs/stage-05.md) | REQ-RECEIPT-001 | in_progress |
| [GAP-004 · DPDP Act 2023/2025 Native Consent & Data Ownership](user-stories/GAP-004.md) | P0 | web, API, Android, iOS | [04](../implementation/handoffs/stage-04.md) | REQ-MKT-001 | in_progress |
| [GAP-005 · Cross-Store Consumer Receipt & Warranty Wallet](user-stories/GAP-005.md) | P1 | web, Android, iOS | [08](../implementation/handoffs/stage-08.md) | REQ-WAL-003 | in_progress |
| [GAP-006 · Multilingual & Indic Receipt OCR (Telugu/Hindi/Tamil + Handwriting)](user-stories/GAP-006.md) | P1 | web, Android, iOS, OCR worker | [10](../implementation/handoffs/stage-10.md) | REQ-AI-001 | in_progress |
| [GAP-007 · 1-Tap Self-Serve B2B GSTIN Invoice Conversion](user-stories/GAP-007.md) | P1 | web, API | [05](../implementation/handoffs/stage-05.md) | REQ-S05-009 | in_progress |
| [GAP-008 · Regional-Language UI & Receipts (Telugu, Hindi, Tamil+)](user-stories/GAP-008.md) | P1 | web, Android, iOS, print | [10](../implementation/handoffs/stage-10.md) | REQ-S10-011 | in_progress |
| [GAP-009 · Vertical Automations (Pharmacy Refills, KOT/FSSAI)](user-stories/GAP-009.md) | P1 | web, API, Android, iOS | [12](../implementation/handoffs/stage-12.md) | REQ-S12-006 | in_progress |
| [GAP-010 · 1-Tap WhatsApp Bill Split + UPI Collect](user-stories/GAP-010.md) | P2 | web, Android, iOS | [11](../implementation/handoffs/stage-11.md) | REQ-WAL-001 | in_progress |
| [GAP-011 · Privacy-Preserving On-Device AI & Voice Billing](user-stories/GAP-011.md) | P2 | Android, iOS | [10](../implementation/handoffs/stage-10.md) | REQ-S10-008 | in_progress |
| [GAP-012 · AI Sales/Demand Forecasting & NL-to-SQL Analytics](user-stories/GAP-012.md) | P2 | web, API | [10](../implementation/handoffs/stage-10.md) | REQ-AI-002 | in_progress |
| [GAP-013 · Retail Media (CPG-Sponsored Receipt Coupons)](user-stories/GAP-013.md) | P2 | web, Android, iOS | [12](../implementation/handoffs/stage-12.md) | REQ-S12-008 | in_progress |
| [GAP-014 · Google/Apple Wallet Warranty & Loyalty Passes](user-stories/GAP-014.md) | P3 | Android, iOS, API | [12](../implementation/handoffs/stage-12.md) | REQ-S12-009 | in_progress |
| [GAP-015 · RBI Account Aggregator (AA) Reconciliation](user-stories/GAP-015.md) | P3 | API, web | [12](../implementation/handoffs/stage-12.md) | REQ-S12-010 | tested_synthetic_only |

## Benchmark and competitors

The [benchmark](../research/benchmark.csv) covers 29 separate areas. Source lines refer to the archived research report. An observation of pricing or metadata alone cannot establish implementation behavior.

| Entry | Source line | Observation | Decision | Requirement | Implementation evidence or handoff |
|---|---|---|---|---|---|
| [B000 · Billbox](../research/competitors/B000.md) | 4 | B000-2 · publisher_metadata | parity | REQ-RECEIPT-001 | [grove](../../services/api/grove) · `test_receipt_claim_revocation_privacy_and_pdf`, `test_concurrent_receipt_claim_has_one_owner` |
| [C001 · ReceiptHero](../research/competitors/C001.md) | 77 | C001 · official_documentation | adopt | REQ-RECEIPT-001 | [grove](../../services/api/grove) · `test_receipt_claim_revocation_privacy_and_pdf`, `test_concurrent_receipt_claim_has_one_owner` |
| [C002 · Flux (tryflux.com)](../research/competitors/C002.md) | 78 | C002 · historical_partner | lesson | REQ-S05-006 | [main.py](../../services/api/grove/main.py) · `test_link_expiry_and_rotation`, `test_receipt_claim_revocation_privacy_and_pdf`, `test_concurrent_receipt_claim_has_one_owner` |
| [C003 · Yocuda](../research/competitors/C003.md) | 79 | C003 · publisher_announcement | adopt | REQ-RECEIPT-001 | [grove](../../services/api/grove) · `test_receipt_claim_revocation_privacy_and_pdf`, `test_concurrent_receipt_claim_has_one_owner` |
| [C004 · anybill](../research/competitors/C004.md) | 80 | C004 · publisher_marketing | adopt | REQ-S05-006 | [main.py](../../services/api/grove/main.py) · `test_link_expiry_and_rotation`, `test_receipt_claim_revocation_privacy_and_pdf`, `test_concurrent_receipt_claim_has_one_owner` |
| [C005 · Slyp](../research/competitors/C005.md) | 81 | C005 · publisher_marketing | adopt | REQ-WAL-001 | [grove](../../services/api/grove) · `test_wallet_budget_split_and_share_revocation` |
| [C006 · e.pop (ePOP AI)](../research/competitors/C006.md) | 82 | C006 · store_listing | lesson | REQ-WAL-001 | [grove](../../services/api/grove) · `test_wallet_budget_split_and_share_revocation` |
| [C007 · GreenBill](../research/competitors/C007.md) | 83 | C007 · publisher_marketing | adopt | REQ-S05-009 | [Stage 05 · in_progress](../implementation/handoffs/stage-05.md) |
| [C008 · Razorpay BillMe](../research/competitors/C008.md) | 84 | C008 · publisher_marketing | adopt | REQ-S05-008 | [Stage 05 · in_progress](../implementation/handoffs/stage-05.md) |
| [C009 · Billfree](../research/competitors/C009.md) | 85 | C009 · publisher_marketing | adopt | REQ-CRM-001 | [main.py](../../services/api/grove/main.py) · `test_mixed_pricing_discount_and_customer_net_spend` |
| [C010 · refive](../research/competitors/C010.md) | 86 | C010 · publisher_marketing | adopt | REQ-S05-006 | [main.py](../../services/api/grove/main.py) · `test_link_expiry_and_rotation`, `test_receipt_claim_revocation_privacy_and_pdf`, `test_concurrent_receipt_claim_has_one_owner` |
| [C011 · fiskaly](../research/competitors/C011.md) | 87 | C011 · publisher_marketing | adopt | REQ-BILL-001 | [grove](../../services/api/grove) · `test_checkout_replay_refund_balanced` |
| [C012 · KillBills](../research/competitors/C012.md) | 88 | C012 · unresolved_identity | adopt | REQ-S05-006 | [main.py](../../services/api/grove/main.py) · `test_link_expiry_and_rotation`, `test_receipt_claim_revocation_privacy_and_pdf`, `test_concurrent_receipt_claim_has_one_owner` |
| [C013 · Square](../research/competitors/C013.md) | 94 | C013-2 · official_documentation | adopt | REQ-POS-001 | [grove](../../services/api/grove) · `test_last_unit_concurrency_and_no_duplicates` |
| [C014 · Shopify POS](../research/competitors/C014.md) | 95 | C014 · regional_pricing | adopt | REQ-INT-001 | [agent.py](../../services/pos-agent/agent.py) · `test_agent_canonical_duplicate_and_invalid_input`, `test_tally_and_mapped_vyapar_marg_watch`, `test_print_tee_always_forwards_but_never_issues`, `test_daemon_preserves_pending_on_disconnect` |
| [C015 · Lightspeed](../research/competitors/C015.md) | 96 | C015 · retrieval_limited | adopt | REQ-INV-003 | [store_operations.py](../../services/api/grove/store_operations.py) · `test_transfer_moves_stock_only_at_dispatch_and_receipt` |
| [C016 · Loyverse](../research/competitors/C016.md) | 97 | C016 · official_pricing | adopt | REQ-INV-004 | [store_operations.py](../../services/api/grove/store_operations.py) · `test_stocktake_rejects_stale_count_and_replays_once` |
| [C017 · Toast](../research/competitors/C017.md) | 98 | C017 · official_pricing | adopt | REQ-VERT-001 | [kitchen.py](../../services/api/grove/kitchen.py) · `test_kitchen_ticket_cancel_split_and_isolation` |
| [C018 · Clover (Fiserv)](../research/competitors/C018.md) | 99 | C018 · publisher_metadata | adopt | REQ-PAY-001 | [grove](../../services/api/grove) · `test_sandbox_signature_amount_replay_and_terminal_state` |
| [C019 · SumUp](../research/competitors/C019.md) | 100 | C019 · regional_pricing | adopt | REQ-PAY-001 | [grove](../../services/api/grove) · `test_sandbox_signature_amount_replay_and_terminal_state` |
| [C020 · Foodics](../research/competitors/C020.md) | 101 | C020 · regional_pricing | adopt | REQ-VERT-001 | [kitchen.py](../../services/api/grove/kitchen.py) · `test_kitchen_ticket_cancel_split_and_isolation` |
| [C021 · Qashier](../research/competitors/C021.md) | 102 | C021 · store_listing | adopt | REQ-POS-001 | [grove](../../services/api/grove) · `test_last_unit_concurrency_and_no_duplicates` |
| [C022 · Vyapar](../research/competitors/C022.md) | 103 | C022 · publisher_marketing | adopt | REQ-POS-001 | [grove](../../services/api/grove) · `test_last_unit_concurrency_and_no_duplicates` |
| [C023 · myBillBook](../research/competitors/C023.md) | 104 | C023 · official_pricing | adopt | REQ-GST-001 | [grove](../../services/api/grove) · `test_interstate_fractional_rounding_and_discount` |
| [C024 · Khatabook](../research/competitors/C024.md) | 105 | C024 · store_listing | adopt | REQ-S10-011 | [Stage 10 · in_progress](../implementation/handoffs/stage-10.md) |
| [C025 · Zoho Books](../research/competitors/C025.md) | 106 | C025 · regional_pricing | adopt | REQ-ACC-001 | [grove](../../services/api/grove) · `test_checkout_replay_refund_balanced` |
| [C026 · Zoho Invoice](../research/competitors/C026.md) | 107 | C026-2 · official_documentation | adopt | REQ-S05-009 | [Stage 05 · in_progress](../implementation/handoffs/stage-05.md) |
| [C027 · TallyPrime](../research/competitors/C027.md) | 108 | C027 · official_pricing | adopt | REQ-S11-008 | [Stage 11 · in_progress](../implementation/handoffs/stage-11.md) |
| [C028 · Petpooja](../research/competitors/C028.md) | 109 | C028 · publisher_marketing | adopt | REQ-VERT-001 | [kitchen.py](../../services/api/grove/kitchen.py) · `test_kitchen_ticket_cancel_split_and_isolation` |
| [C029 · GoFrugal](../research/competitors/C029.md) | 110 | C029 · official_pricing | adopt | REQ-INV-003 | [store_operations.py](../../services/api/grove/store_operations.py) · `test_transfer_moves_stock_only_at_dispatch_and_receipt` |
| [C030 · Marg ERP](../research/competitors/C030.md) | 111 | C030-4 · publisher_metadata | adopt | REQ-S12-006 | [Stage 12 · in_progress](../implementation/handoffs/stage-12.md) |
| [C031 · Swipe](../research/competitors/C031.md) | 112 | C031 · official_pricing | adopt | REQ-S05-009 | [Stage 05 · in_progress](../implementation/handoffs/stage-05.md) |
| [C032 · Refrens](../research/competitors/C032.md) | 113 | C032 · official_pricing | adopt | REQ-S11-009 | [event_relay](../../integrations/event_relay) · `test_relay_delivery_retry_signature_replay_and_unsubscribe`, `test_relay_failure_budget_no_redirect_and_expiry`, `test_relay_real_owner_pull_ack_and_recovery`, `test_relay_routes_never_connect_on_forbidden_resolution`, `test_relay_scoped_read_quota_rotation_and_binding` |
| [C033 · DotPe / Rista](../research/competitors/C033.md) | 114 | C033 · publisher_marketing | adopt | REQ-VERT-001 | [kitchen.py](../../services/api/grove/kitchen.py) · `test_kitchen_ticket_cancel_split_and_isolation` |
| [C034 · Pine Labs / Qwikcilver](../research/competitors/C034.md) | 115 | C034 · publisher_marketing | adopt | REQ-S07-007 | [Stage 07 · in_progress](../implementation/handoffs/stage-07.md) |
| [C035 · Razorpay POS (Ezetap)](../research/competitors/C035.md) | 116 | C035 · publisher_article | adopt | REQ-PAY-001 | [grove](../../services/api/grove) · `test_sandbox_signature_amount_replay_and_terminal_state` |
| [C036 · Reelo](../research/competitors/C036.md) | 117 | C036 · official_pricing | adopt | REQ-S07-006 | [main.py](../../services/api/grove/main.py) · `test_adjustment_expiration_and_return_preserve_spent_points`, `test_concurrent_coupon_limits_scope_replay_and_return`, `test_multiple_coupon_uses_and_partial_return_boundaries` |
| [C037 · Interakt (interakt.shop)](../research/competitors/C037.md) | 123 | C037 · official_pricing | adopt | REQ-MKT-001 | [grove](../../services/api/grove) · `test_consent_at_dispatch_and_dedup` |
| [C038 · WATI](../research/competitors/C038.md) | 124 | C038-2 · official_documentation | adopt | REQ-MKT-001 | [grove](../../services/api/grove) · `test_consent_at_dispatch_and_dedup` |
| [C039 · AiSensy](../research/competitors/C039.md) | 125 | C039 · regional_pricing | adopt | REQ-S07-004 | [Stage 07 · in_progress](../implementation/handoffs/stage-07.md) |
| [C040 · Gupshup](../research/competitors/C040.md) | 126 | C040 · official_documentation | adopt | REQ-S07-004 | [Stage 07 · in_progress](../implementation/handoffs/stage-07.md) |
| [C041 · CleverTap](../research/competitors/C041.md) | 127 | C041 · official_documentation | adopt | REQ-S07-002 | [insights.py](../../services/api/grove/insights.py) · `test_rfm_segmentation_recomputes_and_excludes_refunds`, `test_segment_refresh_job_scope_and_audit` |
| [C042 · WebEngage](../research/competitors/C042.md) | 128 | C042 · official_documentation | adopt | REQ-S07-002 | [insights.py](../../services/api/grove/insights.py) · `test_rfm_segmentation_recomputes_and_excludes_refunds`, `test_segment_refresh_job_scope_and_audit` |
| [C043 · MoEngage](../research/competitors/C043.md) | 129 | C043 · official_pricing | adopt | REQ-S07-002 | [insights.py](../../services/api/grove/insights.py) · `test_rfm_segmentation_recomputes_and_excludes_refunds`, `test_segment_refresh_job_scope_and_audit` |
| [C044 · Gallabox](../research/competitors/C044.md) | 130 | C044 · official_pricing | adopt | REQ-S07-005 | [main.py](../../services/api/grove/main.py) · `test_assigned_inbox_masks_contacts_and_forbids_role_escalation`, `test_reward_link_preferences_feedback_attribution_and_delete` |
| [C045 · Respond.io](../research/competitors/C045.md) | 131 | C045 · official_pricing | adopt | REQ-S07-005 | [main.py](../../services/api/grove/main.py) · `test_assigned_inbox_masks_contacts_and_forbids_role_escalation`, `test_reward_link_preferences_feedback_attribution_and_delete` |
| [C046 · Expensify](../research/competitors/C046.md) | 132 | C046 · official_pricing | adopt | REQ-AI-001 | [ocr.py](../../services/api/grove/ocr.py) · `test_cpu_ocr_synthetic_total[png]`, `test_cpu_ocr_synthetic_total[jpeg]`, `test_language_fallback`, `test_automatic_retries_are_durable_and_terminal`, `test_structured_engine_requires_opt_in_per_call`, `test_local_device_receipt[1 Year-2025-02-28-29-Feb-2024]` |
| [C047 · Dext](../research/competitors/C047.md) | 133 | C047 · official_pricing | adopt | REQ-AI-001 | [ocr.py](../../services/api/grove/ocr.py) · `test_cpu_ocr_synthetic_total[png]`, `test_cpu_ocr_synthetic_total[jpeg]`, `test_language_fallback`, `test_automatic_retries_are_durable_and_terminal`, `test_structured_engine_requires_opt_in_per_call`, `test_local_device_receipt[1 Year-2025-02-28-29-Feb-2024]` |
| [C048 · Veryfi](../research/competitors/C048.md) | 134 | C048 · official_pricing | adopt | REQ-AI-001 | [ocr.py](../../services/api/grove/ocr.py) · `test_cpu_ocr_synthetic_total[png]`, `test_cpu_ocr_synthetic_total[jpeg]`, `test_language_fallback`, `test_automatic_retries_are_durable_and_terminal`, `test_structured_engine_requires_opt_in_per_call`, `test_local_device_receipt[1 Year-2025-02-28-29-Feb-2024]` |
| [C049 · Wave](../research/competitors/C049.md) | 135 | C049 · official_pricing | adopt | REQ-ACC-001 | [grove](../../services/api/grove) · `test_checkout_replay_refund_balanced` |
| [C050 · QuickBooks Online](../research/competitors/C050.md) | 136 | C050 · publisher_marketing | adopt | REQ-S11-008 | [Stage 11 · in_progress](../implementation/handoffs/stage-11.md) |
| [C051 · Xero](../research/competitors/C051.md) | 137 | C051 · official_pricing | adopt | REQ-S11-008 | [Stage 11 · in_progress](../implementation/handoffs/stage-11.md) |
| [C052 · FreshBooks](../research/competitors/C052.md) | 138 | C052 · official_documentation | adopt | REQ-ACC-002 | [grove](../../services/api/grove) · `test_period_lock_blocks_invoice_and_refund` |
| [C053 · Zoho Expense](../research/competitors/C053.md) | 139 | C053 · official_documentation | adopt | REQ-WAL-001 | [grove](../../services/api/grove) · `test_wallet_budget_split_and_share_revocation` |
| [C054 · Fetch](../research/competitors/C054.md) | 140 | C054 · publisher_faq | adopt | REQ-S12-008 | [offers.py](../../services/api/grove/offers.py) · `test_sponsored_placement_without_third_party_tracking`, `test_sponsored_placement_restricted_postgres`, `test_aggregate_reporting_frequency_and_expiry` |
| [C055 · Wallet (BudgetBakers)](../research/competitors/C055.md) | 141 | C055 · publisher_marketing | adopt | REQ-WAL-002 | [main.py](../../services/api/grove/main.py) · `test_return_quantity_and_budget_reflect_recorded_partial_return` |
| [C056 · Splitwise](../research/competitors/C056.md) | 142 | C056 · official_documentation | adopt | REQ-WAL-001 | [grove](../../services/api/grove) · `test_wallet_budget_split_and_share_revocation` |
| [C057 · Axio (ex-Walnut)](../research/competitors/C057.md) | 143 | C057 · publisher_announcement | adopt | REQ-S08-001 | [care.py](../../services/api/grove/care.py) · `test_receipt_claim_revocation_privacy_and_pdf`, `test_concurrent_receipt_claim_has_one_owner`, `test_runtime_role_checkout_and_consumer_claim`, `test_manual_line_totals_completed_return_and_separate_deadlines`, `test_confirm_scan_exactly_once`, `test_reviewed_item_warranty_proof_revision_and_private_export` |
| [C058 · Fold Money](../research/competitors/C058.md) | 144 | C058 · publisher_faq | adopt | REQ-WAL-001 | [grove](../../services/api/grove) · `test_wallet_budget_split_and_share_revocation` |
| [C059 · Ramp](../research/competitors/C059.md) | 145 | C059 · official_pricing | adopt | REQ-S11-008 | [Stage 11 · in_progress](../implementation/handoffs/stage-11.md) |
| [C060 · Brex](../research/competitors/C060.md) | 146 | C060 · official_pricing | adopt | REQ-S11-008 | [Stage 11 · in_progress](../implementation/handoffs/stage-11.md) |
| [C061 · Spendesk](../research/competitors/C061.md) | 147 | C061 · publisher_marketing | adopt | REQ-S11-008 | [Stage 11 · in_progress](../implementation/handoffs/stage-11.md) |
| [C062 · Pleo](../research/competitors/C062.md) | 148 | C062 · official_documentation | adopt | REQ-S11-008 | [Stage 11 · in_progress](../implementation/handoffs/stage-11.md) |
| [C063 · ERPNext](../research/competitors/C063.md) | 149 | C063 · official_documentation | adopt | REQ-ACC-001 | [grove](../../services/api/grove) · `test_checkout_replay_refund_balanced` |
| [C064 · Odoo](../research/competitors/C064.md) | 150 | C064 · license_text | adopt | REQ-S11-008 | [Stage 11 · in_progress](../implementation/handoffs/stage-11.md) |
| [C065 · Invoice Ninja](../research/competitors/C065.md) | 151 | C065 · license_text | adopt | REQ-BILL-001 | [grove](../../services/api/grove) · `test_checkout_replay_refund_balanced` |
| [C066 · Akaunting](../research/competitors/C066.md) | 152 | C066 · license_text | adopt | REQ-ACC-001 | [grove](../../services/api/grove) · `test_checkout_replay_refund_balanced` |
| [C067 · Dolibarr](../research/competitors/C067.md) | 153 | C067 · license_text | adopt | REQ-INV-001 | [grove](../../services/api/grove) · `test_purchase_receive_is_idempotent_and_stock_atomic` |
| [C068 · Crater / InvoiceShelf](../research/competitors/C068.md) | 154 | C068 · repository_metadata | lesson | REQ-SEC-005 | [grove](../../services/api/grove) · `test_database_blocks_issued_invoice_tampering` |
