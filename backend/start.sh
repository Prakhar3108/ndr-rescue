#!/bin/sh
# A mounted disk arrives owned by root. Hand it to our own user, then give up root for good.
set -e
if [ "$(id -u)" = 0 ]; then
  mkdir -p /var/data
  chown -R app:app /var/data
  exec setpriv --reuid=app --regid=app --init-groups --no-new-privs sh "$0"
fi
# One worker on purpose: the rate limiter and the conversation locks live in this process
exec uvicorn app.asgi:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1 --proxy-headers --forwarded-allow-ips '*'
