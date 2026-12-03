# Azure deployment (reference, not verified live)

`main.bicep` describes the target: a Container Apps environment for the API, PostgreSQL Flexible Server,
a user-assigned managed identity and Log Analytics. Secrets come from configuration, never from source.

Not verified here: the template has not been deployed, has not been built with `az bicep build` against a
live subscription, and the API has not been run against Azure PostgreSQL. Before a real deployment:

1. Pass the database password from Key Vault and move `AUTH_KEYS` into a Key Vault secret reference.
2. Set `FIXTURE_MODE=false`.
3. Keep the API on internal ingress and expose only the UI externally.
4. Apply `deploy/init.sql`, or rely on the API's startup schema creation, then confirm `/health/ready`.
