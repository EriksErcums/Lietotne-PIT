#!/bin/sh
# Konteinera "lietotne" ieejas skripts (PPA 2.3.5.):
# fonā palaiž K4 plānotāju, pēc tam ar exec - Gunicorn (PID 1 signāli nonāk Gunicorn).
set -e

python -m uzdevumi.planotajs &

exec gunicorn "app.wsgi:aplikacija" \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-3}" \
    --timeout 30 \
    --forwarded-allow-ips "${UZTICAMIE_STARPNIEKI:-127.0.0.1}" \
    --access-logfile -
