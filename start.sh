#!/usr/bin/env bash
# Entrypoint: render nginx.conf with the platform's public PORT, then run
# supervisord (which starts nginx + Xvfb + x11vnc + websockify + the app).
set -euo pipefail

export PORT="${PORT:-7860}"
echo "[start] public port = $PORT"

# Only substitute ${PORT} so nginx's own $variables are left intact.
envsubst '${PORT}' < /app/nginx.conf.template > /etc/nginx/nginx.conf

exec supervisord -c /app/supervisord.conf
