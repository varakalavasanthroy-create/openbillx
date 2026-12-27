# Operator privacy and retention draft

Identify the merchant, processing purpose, jurisdiction, retention period and operator contact. Keep receipt delivery and marketing choices separate. Export wallet data on verified request. Deletion enters operator review for identity and lawful financial retention. Automated fulfillment, legal holds, backup expiry and verified legal deadlines remain work. Adapt this draft before collecting real customer data.

## Audit access and retention

The service records an internal actor ID, tenant, timestamp, action, resource ID and, for new HTTP operations, a server-issued request ID. Metadata is limited to these fields. Do not put names, passwords, personal notes, request bodies, tokens or payment references in them. Historical rows may lack a request ID. Only tenant owners and managers with access to all stores may read the audit list, 100 rows per page. Reads are logged. A request ID filters within that tenant. Only owners can pull or acknowledge the [lifecycle queue](../../integrations/README.md).

Database triggers reject updates and deletes of audit rows. In synthetic staging retain the log with the corresponding database for the life of that test environment, then retire its encrypted snapshots and volumes together after any holds are released. There is no automatic expiry or selective erasure job. Restrict backup and restore privileges to operators separate from the runtime user. Before real data collection, obtain the operator's written schedule for audit records, events, backups and legal holds, implement expiry under that schedule, and prove access and disposal on a restored copy.
