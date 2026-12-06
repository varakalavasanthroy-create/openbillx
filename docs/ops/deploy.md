# Deployment

Validate Compose, build images, run migrations and verify runtime-role behavior in staging before hosted operation. scripts/configure.py generates private local database passwords. Database ports stay internal and web binds loopback. Add HTTPS ingress, the exact public origin and secure cookies. The production override adds restart policies and secure cookies. Monitoring, encrypted backups, secrets rotation and remaining security checks require operator configuration. No production environment has been provisioned. Container assembly exceeded the current Cloud disk capacity.
