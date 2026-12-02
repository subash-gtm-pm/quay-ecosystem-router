#!/bin/sh
set -eu
mkdir -p /data
chown -R quay:quay /data
cd /app
exec su quay -s /bin/sh -c 'alembic upgrade head && python -m quay.demo.run --if-empty --metrics /tmp/quay-demo-metrics.json && exec uvicorn quay.main:app --host 0.0.0.0 --port 8741'
