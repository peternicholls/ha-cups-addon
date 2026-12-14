#!/usr/bin/env bash
# This is the declared package-build test scope. The disposable installed
# scheduler/filter tests run separately against the candidate image.
set -euo pipefail
source_dir="$(pwd)"
evidence_dir="${HA_BUILD_EVIDENCE:-${source_dir}/debian/ha-test-logs}"
mkdir -p "$evidence_dir"
make -C cups testppd testpwg testipp testoptions
make -C cgi-bin testcgi

run_test() {
    local label="$1" directory="$2"
    shift 2
    (cd "$directory" && "$@") 2>&1 | tee "$evidence_dir/$label.log"
    if grep -Eq '(^|[[:space:]])FAIL([[:space:]:]|$)' "$evidence_dir/$label.log"; then
        echo "$label printed a failed assertion" >&2
        return 1
    fi
}
run_test testppd cups ./testppd
run_test testpwg cups ./testpwg test.ppd
run_test testipp cups ./testipp
run_test testoptions cups ./testoptions
run_test testcgi cgi-bin ./testcgi
