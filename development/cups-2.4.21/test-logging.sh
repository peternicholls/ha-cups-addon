#!/usr/bin/env bash
# Isolated migration checks; no CUPS daemon or printer is contacted.
set -euo pipefail

repo_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
logging_script="$repo_root/rootfs/usr/share/cups-logging.sh"
fixture_dir=$(mktemp -d)
trap 'rm -rf -- "$fixture_dir"' EXIT

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

cat > "$fixture_dir/existing.conf" <<'EOF'
# Preserve these comments, including #AccessLog /example.
SystemGroup lpadmin custom-admins
User lp
Group lp
ServerBin /custom/cups
  aCcEsSlOg /var/log/cups/access_log
ErrorLog syslog
ACCESSLOG /another/access_log
  errorlog /another/error_log
PageLog /custom/page_log
EOF
chmod 640 "$fixture_dir/existing.conf"
original_metadata=$(stat -c '%a:%u:%g' "$fixture_dir/existing.conf")

bash "$logging_script" "$fixture_dir/existing.conf"
cat > "$fixture_dir/expected.conf" <<'EOF'
# Preserve these comments, including #AccessLog /example.
SystemGroup lpadmin custom-admins
User lp
Group lp
ServerBin /custom/cups
AccessLog stderr
ErrorLog stderr
PageLog /custom/page_log
EOF
cmp -s "$fixture_dir/expected.conf" "$fixture_dir/existing.conf" \
    || fail 'existing settings or comments changed beyond managed log directives'
[ "$(stat -c '%a:%u:%g' "$fixture_dir/existing.conf")" = "$original_metadata" ] \
    || fail 'existing permissions or ownership changed'
echo 'PASS: migrate duplicate and mixed-case log settings; preserve other settings and metadata'

original_identity=$(stat -c '%i:%y:%z' "$fixture_dir/existing.conf")
bash "$logging_script" "$fixture_dir/existing.conf"
[ "$(stat -c '%i:%y:%z' "$fixture_dir/existing.conf")" = "$original_identity" ] \
    || fail 'an unchanged configuration was rewritten'
echo 'PASS: repeated startup is idempotent, including inode and modification time'

cat > "$fixture_dir/default.conf" <<'EOF'
# Packaged configuration fixture.
SystemGroup lpadmin
User lp
Group lp
PageLog /var/log/cups/page_log
EOF
chmod 640 "$fixture_dir/default.conf"
cp "$fixture_dir/default.conf" "$fixture_dir/expected-new.conf"
printf 'AccessLog stderr\nErrorLog stderr\n' >> "$fixture_dir/expected-new.conf"
bash "$logging_script" "$fixture_dir/new.conf" "$fixture_dir/default.conf"
cmp -s "$fixture_dir/expected-new.conf" "$fixture_dir/new.conf" \
    || fail 'missing configuration was not seeded from packaged defaults'
[ "$(stat -c '%a:%u:%g' "$fixture_dir/new.conf")" = "$(stat -c '%a:%u:%g' "$fixture_dir/default.conf")" ] \
    || fail 'new configuration did not inherit packaged permissions and ownership'
echo 'PASS: missing configuration inherits packaged settings and metadata'

cp "$fixture_dir/default.conf" "$fixture_dir/symlink-target.conf"
ln -s symlink-target.conf "$fixture_dir/linked.conf"
bash "$logging_script" "$fixture_dir/linked.conf" "$fixture_dir/default.conf"
[ -L "$fixture_dir/linked.conf" ] || fail 'configuration symlink was replaced'
[ "$(readlink "$fixture_dir/linked.conf")" = symlink-target.conf ] \
    || fail 'configuration symlink target changed'
cmp -s "$fixture_dir/expected-new.conf" "$fixture_dir/symlink-target.conf" \
    || fail 'symlink target was not migrated'
echo 'PASS: existing configuration symlink remains intact'

if bash "$logging_script" "$fixture_dir/absent.conf" "$fixture_dir/missing-default.conf" \
        > "$fixture_dir/error.log" 2>&1; then
    fail 'missing seed silently created an incomplete configuration'
fi
[ ! -e "$fixture_dir/absent.conf" ] || fail 'failed initialisation left a target file'
echo 'PASS: missing packaged seed fails without creating an incomplete configuration'
