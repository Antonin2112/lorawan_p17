#!/usr/bin/env bash
# Usage: ./scripts/gen-selfsigned-cert.sh <hostname-or-ip>
set -euo pipefail
HOST="${1:-localhost}"
mkdir -p certs
if [[ "$HOST" =~ ^[0-9.]+$ ]]; then SAN="IP:$HOST"; else SAN="DNS:$HOST"; fi
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout certs/server.key -out certs/server.crt \
  -subj "/CN=$HOST" -addext "subjectAltName=$SAN"
chmod 600 certs/server.key