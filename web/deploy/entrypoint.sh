#!/bin/sh
set -eu

if [ "${1:-}" = nginx ]; then
  runtime=/tmp/agentvault-nginx
  mkdir -p "$runtime"
  enabled=${AGENTVAULT_WEB_AUTHGUARD_ENABLED:-false}
  issuer=
  client_id=
  if [ "$enabled" = true ]; then
    issuer=${AGENTVAULT_WEB_AUTHGUARD_ISSUER:-}
    client_id=${AGENTVAULT_WEB_AUTHGUARD_OIDC_CLIENT_ID:-}
    case "$issuer$client_id" in
      *[!a-zA-Z0-9._:/-]*)
        echo "AuthGuard runtime values contain invalid characters" >&2
        exit 1
        ;;
    esac
    if [ -n "$issuer" ] && ! printf '%s\n' "$issuer" | grep -Eq '^https://[a-zA-Z0-9.-]+(:[0-9]+)?$'; then
      echo "AuthGuard issuer must be an HTTPS origin" >&2
      exit 1
    fi
    if ! printf '%s\n' "$client_id" | grep -Eq '^[a-zA-Z0-9._-]*$'; then
      echo "AuthGuard OIDC client ID contains invalid characters" >&2
      exit 1
    fi
  else
    enabled=false
  fi
  printf '{"enabled":%s,"issuer":"%s","oidcClientId":"%s"}\n' \
    "$enabled" "$issuer" "$client_id" > "$runtime/agentvault-runtime.json"

  if [ "${AGENTVAULT_WEB_TLS_ENABLED:-false}" = true ] || [ -n "$issuer" ]; then
    cp /etc/nginx/conf.d/default.conf "$runtime/site.conf"
    if [ "${AGENTVAULT_WEB_TLS_ENABLED:-false}" = true ]; then
      sed -i 's#listen 8080;#listen 8080 ssl;\n  ssl_certificate /run/agentvault/tls/tls.crt;\n  ssl_certificate_key /run/agentvault/tls/tls.key;\n  ssl_protocols TLSv1.2 TLSv1.3;#' "$runtime/site.conf"
    fi
    if [ -n "$issuer" ]; then
      sed -i "s#connect-src 'self';#connect-src 'self' $issuer;#" "$runtime/site.conf"
    fi
    sed "s#include /etc/nginx/conf.d/\*.conf;#include $runtime/site.conf;#" \
      /etc/nginx/nginx.conf > "$runtime/nginx.conf"
    set -- "$@" -c "$runtime/nginx.conf"
  fi
fi
exec /docker-entrypoint.sh "$@"
