#!/bin/bash
# Run the actual add-on init against a local Supervisor API fixture.
set -euo pipefail
mkdir -p /data
if [ ! -f /data/options.json ]; then
    cat > /data/options.json <<'EOF'
{"admin_user":"print","admin_password":"ci-disposable-only","cups_log_level":"warn","default_paper_size":"A4"}
EOF
fi
python3 /opt/ha-cups-tests/mock-supervisor.py > /tmp/mock-supervisor.log 2>&1 &
for attempt in $(seq 1 50); do
    if curl -fsS http://127.0.0.1/info > /dev/null; then
        exec /init
    fi
    sleep 0.1
done
echo 'Supervisor fixture did not start' >&2
exit 1
