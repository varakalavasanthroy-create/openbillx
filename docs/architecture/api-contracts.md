# API contracts

OpenAPI and generated TypeScript declarations live in packages/api-client. Regenerate with make schema. Fields ending in minor contain integer currency minor units. Quantities are decimal strings. Checkout and refund require Idempotency-Key. X-Tenant selects an authenticated membership. Consumer ownership comes from the session. Safe errors use a detail field. Providers have explicit local, sandbox or disabled states.
