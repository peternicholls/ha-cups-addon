#!/bin/bash
# Run from a Docker-capable CI host. No physical devices or host ports attached.
set -euo pipefail
image=${1:?test image required}
result_dir=${2:-results}
baseline_image=${3:-}
mkdir -p "$result_dir"
container="ha-cups-boot-${GITHUB_RUN_ID:-local}"
volume="${container}-data"
cleanup() {
    docker logs "$container" > "$result_dir/startup.log" 2>&1 || true
    docker rm -f "$container" > /dev/null 2>&1 || true
    docker volume rm "$volume" > /dev/null 2>&1 || true
}
trap cleanup EXIT
docker volume create "$volume" > /dev/null
docker run -d --name "$container" --network none \
    --add-host supervisor:127.0.0.1 \
    -e SUPERVISOR_TOKEN=ci-fixture \
    -v "$volume:/data" --entrypoint /bin/bash "$image" \
    /opt/ha-cups-tests/boot-test-entrypoint.sh > /dev/null
ready() {
    for attempt in $(seq 1 60); do
        if docker exec "$container" curl -fsS http://127.0.0.1:631/printers/ > /dev/null 2>&1 \
            && docker exec "$container" curl -fsS http://127.0.0.1:8099/version.json > /dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    docker logs "$container" >&2
    return 1
}
ready
docker exec "$container" cupsd -t -c /data/cups/cupsd.conf -s /data/cups/cups-files.conf
docker exec "$container" /bin/bash -c '
    set -euo pipefail
    test -S /run/dbus/system_bus_socket
    test -S /var/run/avahi-daemon/socket
    test -L /etc/cups
    test "$(readlink /etc/cups)" = /data/cups
    test -x /usr/lib/cups/backend/usb
    ! ldd /usr/lib/cups/backend/usb | grep -q "not found"
    grep -q "^AccessLog stderr$" /etc/cups/cups-files.conf
    grep -q "^ErrorLog stderr$" /etc/cups/cups-files.conf
    grep -q "^LogLevel warn$" /etc/cups/cupsd.conf
    ! grep -Eq "^[[:space:]]*(AccessLog|ErrorLog) " /etc/cups/cupsd.conf
    model=$(lpinfo -m | awk "/Canon MX390 series.*Gutenprint/ && !selected {print \$1; selected=1}")
    test -n "$model"
    lpadmin -p PersistenceFixture -E -v socket://127.0.0.1:9 -m "$model" \
        -o PageSize=w288h432 -o MediaType=GlossyPaper
    lpadmin -p PersistenceFixture -o printer-is-shared=true
    # Queue definitions are saved asynchronously (default delay: 30 seconds).
    for attempt in $(seq 1 45); do
        if grep -Eq "^<(Default)?Printer PersistenceFixture>" /etc/cups/printers.conf 2>/dev/null; then
            break
        fi
        sleep 1
    done
    grep -Eq "^<(Default)?Printer PersistenceFixture>" /etc/cups/printers.conf
    /bin/bash /usr/share/cups-state-backup.sh
    cp /etc/cups/ppd/PersistenceFixture.ppd /data/expected.ppd
    cp /etc/cups/printers.conf /data/expected-printers.conf
    test -f /data/cups-backup/ppd/PersistenceFixture.ppd
    test -f /data/cups-backup/printers.conf
    curl -fsS http://127.0.0.1:631/admin/ | grep CUPS > /dev/null
    test "$(curl -sS -o /dev/null -w "%{http_code}" http://127.0.0.1:631/admin/conf/cupsd.conf)" = 401
    test "$(curl -sS -o /dev/null -w "%{http_code}" -u print:incorrect http://127.0.0.1:631/admin/conf/cupsd.conf)" = 401
    curl -fsS -u print:ci-disposable-only http://127.0.0.1:631/admin/conf/cupsd.conf | grep LogLevel > /dev/null
    curl -fsS http://127.0.0.1:8099/version.json \
        | jq -e '\''.version == "1.3.0-dev.1" and .slug == "cups"'\'' > /dev/null
    cupsctl LogLevel=debug2 AccessLogLevel=all
    # A successful cupsctl returns before the reload has reopened its sockets.
    curl -fsS --retry 10 --retry-connrefused --retry-delay 1 \
        --retry-max-time 15 --max-time 3 http://127.0.0.1:631/printers/ > /dev/null
    cupsctl LogLevel=warn
    curl -fsS --retry 10 --retry-connrefused --retry-delay 1 \
        --retry-max-time 15 --max-time 3 http://127.0.0.1:631/printers/ > /dev/null
    apt-get check
    test -z "$(dpkg --audit)"
'
echo 'PASS: s6, CUPS web/CGI/admin auth, ingress, D-Bus, Avahi and USB backend availability'
docker restart --time 20 "$container" > /dev/null
ready
docker exec "$container" /bin/bash -c '
    set -euo pipefail
    cmp /data/expected.ppd /etc/cups/ppd/PersistenceFixture.ppd
    lpstat -p PersistenceFixture
    lpoptions -p PersistenceFixture -l | grep "PageSize/.*\\*w288h432"
    lpoptions -p PersistenceFixture -l | grep "MediaType/.*\\*GlossyPaper"
    test -f /data/cups-backup/printers.conf
    cupsd -t -c /data/cups/cupsd.conf -s /data/cups/cups-files.conf
'
echo 'PASS: persisted queue, PPD and photo defaults survive full container restart'
docker logs "$container" > "$result_dir/startup.log" 2>&1
grep -q 'GET /printers/' "$result_dir/startup.log"
grep -q 'cupsdReadClient' "$result_dir/startup.log"
! grep -Eq 'Unknown LogLevel|Unable to change (ownership|permissions).*Bad file descriptor' "$result_dir/startup.log"
echo 'PASS: foreground access and diagnostic logs are visible in container logs'

if [ -n "$baseline_image" ]; then
    # Exercise both directions with the same disposable saved configuration.
    # This compares CUPS package versions; it is not an HA backup restore test.
    for next_image in "$baseline_image" "$image"; do
        docker stop --time 20 "$container" > /dev/null
        docker logs "$container" >> "$result_dir/transition-startup.log" 2>&1
        docker rm "$container" > /dev/null
        docker run -d --name "$container" --network none \
            --add-host supervisor:127.0.0.1 -e SUPERVISOR_TOKEN=ci-fixture \
            -v "$volume:/data" --entrypoint /bin/bash "$next_image" \
            /opt/ha-cups-tests/boot-test-entrypoint.sh > /dev/null
        ready
        docker exec "$container" /bin/bash -c '
            set -euo pipefail
            cupsd -t -c /data/cups/cupsd.conf -s /data/cups/cups-files.conf
            cmp /data/expected.ppd /etc/cups/ppd/PersistenceFixture.ppd
            lpstat -p PersistenceFixture
            lpoptions -p PersistenceFixture -l | grep "PageSize/.*\\*w288h432"
            lpoptions -p PersistenceFixture -l | grep "MediaType/.*\\*GlossyPaper"
            dpkg-query -W cups-daemon
        '
    done
    echo 'PASS: queue, PPD and photo defaults survive old/new CUPS image transitions'
fi

# Simulate missing printer configuration only after the service has stopped;
# a running scheduler would otherwise write its in-memory queues back to disk.
docker stop --time 20 "$container" > /dev/null
docker run --rm --network none -v "$volume:/data" \
    --entrypoint /bin/bash "$image" -c '
        set -euo pipefail
        test -f /data/cups-backup/printers.conf
        test -f /data/cups-backup/ppd/PersistenceFixture.ppd
        rm -f /data/cups/printers.conf /data/cups/classes.conf
        rm -f /data/cups/ppd/PersistenceFixture.ppd
    '
docker start "$container" > /dev/null
ready
docker exec "$container" /bin/bash -c '
    set -euo pipefail
    cmp /data/expected.ppd /etc/cups/ppd/PersistenceFixture.ppd
    lpstat -p PersistenceFixture
    cupsd -t -c /data/cups/cupsd.conf -s /data/cups/cups-files.conf
'
echo 'PASS: missing queue definitions are restored from the app backup'
