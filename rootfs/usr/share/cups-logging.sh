#!/usr/bin/env bash
# Configure the two add-on-managed log destinations before cupsd starts.
# All other persistent cups-files.conf settings remain in place.
set -euo pipefail

if (( $# > 2 )); then
    echo "Usage: $0 [cups-files.conf [packaged-default]]" >&2
    exit 2
fi

# Resolve the file as well as its parent: /etc/cups is normally a symlink,
# and an existing cups-files.conf symlink must not be replaced by a plain file.
config_file=$(readlink -f -- "${1:-/etc/cups/cups-files.conf}")
default_file=${2:-/usr/share/cups-files.conf.default}

if [ -e "$config_file" ]; then
    if [ ! -f "$config_file" ]; then
        echo "CUPS logging configuration is not a regular file: $config_file" >&2
        exit 1
    fi
    source_file=$config_file
else
    # Seed only an absent file. Do not replace users' other file, path or
    # administration settings with the package defaults on every startup.
    if [ ! -f "$default_file" ]; then
        echo "Cannot initialise $config_file: packaged default is missing: $default_file" >&2
        exit 1
    fi
    source_file=$default_file
fi

temp_file=$(mktemp "${config_file}.logging.XXXXXX")
trap 'rm -f -- "$temp_file"' EXIT

# CUPS directive names are case-insensitive. Replace the first active setting
# and remove duplicates; leave comments and unrelated directives unchanged.
awk '
    tolower($1) == "accesslog" {
        if (!access++) print "AccessLog stderr"
        next
    }
    tolower($1) == "errorlog" {
        if (!error++) print "ErrorLog stderr"
        next
    }
    { print }
    END {
        if (!access) print "AccessLog stderr"
        if (!error) print "ErrorLog stderr"
    }
' "$source_file" > "$temp_file"

# Avoid changing timestamps/inodes on subsequent starts with the same settings.
if [ -f "$config_file" ] && cmp -s -- "$temp_file" "$config_file"; then
    exit 0
fi

# The temporary file remains private until it is complete. Preserve the
# existing (or packaged) ownership and permissions, then replace atomically.
chown --reference="$source_file" -- "$temp_file"
chmod --reference="$source_file" -- "$temp_file"
mv -fT -- "$temp_file" "$config_file"
