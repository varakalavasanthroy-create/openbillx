# Security review

The file agent uses parsed HTTPS/local origins, disables redirects and retains source-event identity. The earlier URL-handler medium finding was removed by this change. Remaining Bandit findings are low and have contextual reviews in findings.csv. Full production and native scans remain pending.
