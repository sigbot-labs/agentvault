#!/bin/sh
set -eu

redis-server --save '' --appendonly no --requirepass "$REDIS_PASSWORD" \
  --cluster-enabled yes --cluster-config-file /tmp/nodes.conf \
  --port 0 --tls-port 6379 --tls-cluster yes --tls-auth-clients no \
  --tls-cert-file /etc/redis/tls/tls.crt --tls-key-file /etc/redis/tls/tls.key \
  --tls-ca-cert-file /etc/redis/tls/ca.crt \
  --cluster-announce-hostname authguard-redis --cluster-preferred-endpoint-type hostname &
server=$!
trap 'kill "$server" 2>/dev/null || true' INT TERM

cluster_cli() {
  REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli --tls --cacert /etc/redis/tls/ca.crt -h authguard-redis "$@"
}
until cluster_cli ping >/dev/null 2>&1; do
  kill -0 "$server" 2>/dev/null || exit 1
  sleep 0.2
done
if ! cluster_cli cluster info | grep -q 'cluster_slots_assigned:16384'; then
  cluster_cli cluster addslotsrange 0 16383
fi
wait "$server"
