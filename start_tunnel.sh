#!/usr/bin/env bash
set -euo pipefail

CLOUDFLARED_BIN="/home/rena/.local/bin/cloudflared"
CONFIG_FILE="${HOME}/.cloudflared/config.yml"
CERT_FILE="${HOME}/.cloudflared/cert.pem"

if [[ -f "${CERT_FILE}" && -f "${CONFIG_FILE}" ]]; then
  echo "Starting persistent Named Cloudflare Tunnel via ${CONFIG_FILE}..."
  exec "${CLOUDFLARED_BIN}" --config "${CONFIG_FILE}" tunnel --no-autoupdate run
else
  echo "Named tunnel cert/config not found; starting Quick Tunnel for http://127.0.0.1:5050..."
  exec "${CLOUDFLARED_BIN}" tunnel --no-autoupdate --url http://127.0.0.1:5050
fi
