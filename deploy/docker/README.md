# AgentVault Docker deployment

The default topology places every AgentVault HTTP API behind AuthGuard's Envoy
edge. AgentVault uses the official SDK to verify the audience-bound Gateway
token and signed context or resolve the opaque scope over gRPC. It maps the
verified principal to the payment-domain Client and Scenario hierarchy.

```bash
cp deploy/docker/.env.example deploy/docker/.env
${EDITOR:-vi} deploy/docker/.env
bash deploy/docker/bootstrap/setup-tls.sh deploy/docker/certs
cp deploy/docker/bootstrap/authguard-authn.env.example deploy/docker/bootstrap/authguard-authn.env
cp deploy/docker/bootstrap/authguard-authz.env.example deploy/docker/bootstrap/authguard-authz.env
${EDITOR:-vi} deploy/docker/bootstrap/authguard-authn.env
${EDITOR:-vi} deploy/docker/bootstrap/authguard-authz.env
docker compose -p agentvault --env-file deploy/docker/.env \
  -f deploy/docker/docker-compose.yaml up -d --build
```

The public listener is `https://localhost:8080`: `/auth/*` belongs to
AuthGuard, `/api/v1/*` is forwarded to AgentVault, and `/` serves the Dashboard.
Management port `9091` is loopback-only. Every business SDK uses the same
standard HTTP API through this edge.

AuthGuard 6.2.0 uses verified TLS on every application hop, including the scope
gRPC service. Plain HTTP on the same public port only issues a 308 redirect.
Trust `deploy/docker/certs/ca.crt` in the development browser or use it as the
SDK CA bundle. The local bootstrap retains existing CA/leaf files, creates
independent server identities, and never mounts the signing CA private key.
Keep its directory private; replace the local CA with the platform authority
for a real deployment and roll services after renewal.

AuthN owns the canonical signing and MFA keys. AuthZ owns the API key, context
HMAC and a separate re-signing key. Set the public counterpart of the canonical
key in the AuthZ payload and the public counterpart of the re-signing key in
the AgentVault `.env`. Match the scope HMAC between AuthZ and AgentVault.
The local AuthGuard cache is a TLS Redis Cluster node serving all hash slots.

Register AgentVault route policies and RoleBindings through AuthZ before using
the protected API. The local browser uses the registered `agentvault` client and
the same-origin Hosted Login flow. The stand-alone wallet and federation
providers require their own operator configuration.

PostgreSQL, Redis and Jaeger start by default through
`COMPOSE_PROFILES=postgres,redis,jaeger` in `.env.example`. Remove a profile to
use an external instance, then set `AGENTVAULT__STORAGE__POSTGRES__URL`,
`AGENTVAULT__CACHE__REDIS__URLS` or `AGENTVAULT__MGMT__OTEL__ENDPOINT` in `.env`.
Set `AGENTVAULT__MGMT__OTEL__ENABLED=false` when tracing is not needed. Optional
dependencies do not block the backend when their profiles are disabled.
Jaeger's UI listens on `127.0.0.1:16686`; its default trace store is bounded
memory. Existing PostgreSQL image, volume name and mount path are preserved.

Both edge topologies reuse `components.yaml`. Generic process definitions live
in `middleware/`; the MarketPulse case extends those definitions and supplies
only its own credentials, images, networking and disposable data volume.

For an intentionally identity-free trusted network, use the separate open
topology. It sets `server.authguard.enabled=false`; therefore every HTTP API is
callable without identity. This is explicit and is not the normal deployment.

```bash
docker compose -p agentvault-open --env-file deploy/docker/.env \
  -f deploy/docker/docker-compose.open.yaml up -d --build
```

The Payee-owned provider and shared `agentvault.chains` entries in the single
canonical [`etc/agentvault.yaml`](../../etc/agentvault.yaml) are operator-owned
examples and must be replaced for a real network. `config/agentvault.yaml` is a
symlink to that file; deployment-specific scalar and secret values belong in
`.env`, not in a copied YAML document. Chain nodes
and the official x402 Facilitator are deliberately not embedded here; the full
disposable stack lives under `use-cases/marketpulse-feed-subscription`.

The CLI can run independent HTTP services with `serve --role payer` and
`serve --role payee`, or both role routers with `serve`. Configure distinct
API and management listeners for two processes on one host. The payee startup
path does not open wallet custody keys. Remove obsolete `agentvault.transport`
settings when upgrading; configuration rejects unknown fields.
