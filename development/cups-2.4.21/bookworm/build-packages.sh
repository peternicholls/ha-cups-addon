#!/usr/bin/env bash
set -euo pipefail

tools_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
build_dir="${1:-/build}"
mkdir -p "$build_dir" /out/evidence
cd "$build_dir"

# All four digests come from the Debian 2.4.21-1 source publication. The
# upstream tarball also matches the independently pinned OpenPrinting asset.
download() {
    curl --fail --show-error --silent --location --retry 3 \
        "https://deb.debian.org/debian/pool/main/c/cups/$1" --output "$1"
}
download cups_2.4.21-1.dsc
download cups_2.4.21.orig.tar.gz
download cups_2.4.21.orig.tar.gz.asc
download cups_2.4.21-1.debian.tar.xz
sha256sum --check <<'SHA256'
43c53d04235f5ecf5d3095484cf543f231b56388fd597a43757827b2c9d3b0c3  cups_2.4.21-1.dsc
7ec48cf2a818266a31f8c38cb4c986c689f7776605de83b352a55e7281bea70f  cups_2.4.21.orig.tar.gz
944bea759e225cc552bfa0900e1f55a1bcfd1ef9e7c778a9d957d19bba65e454  cups_2.4.21.orig.tar.gz.asc
4ed2f68e224458ec96b5e8db2ad4106e0d1923079345d10cf7ca3e72a23ccdef  cups_2.4.21-1.debian.tar.xz
SHA256
gpgv --keyring /usr/share/keyrings/debian-keyring.gpg cups_2.4.21-1.dsc
dpkg-source --no-check -x cups_2.4.21-1.dsc source

# --no-check above avoids a second independent keyring lookup by dpkg-source;
# the signed .dsc and every archive have already been checked explicitly.
python3 "$tools_dir/prepare-bookworm.py" source "$tools_dir/testcgi.c"
cp "$tools_dir/run-unit-tests.sh" source/debian/run-ha-unit-tests
chmod 755 source/debian/run-ha-unit-tests
cd source
dpkg-checkbuilddeps
export HA_BUILD_EVIDENCE=/out/evidence
dpkg-buildpackage -b -us -uc -j2
cd "$build_dir"
cp ./*.buildinfo ./*.changes cups_2.4.21-1.dsc /out/evidence/

# Keep development packages available for the isolated test-image build, but
# exclude debug-symbol packages; runtime selects only its existing package set.
for package in ./*.deb; do
    case "$package" in *_dbgsym_*|*-dbgsym_*) continue ;; esac
    cp "$package" /out/
done
cd /out
sha256sum ./*.deb > evidence/packages.sha256
: > evidence/packages.tsv
for package in ./*.deb; do
    dpkg-deb --show --showformat='${Package}\t${Version}\t${Architecture}\n' "$package" \
        >> evidence/packages.tsv
    dpkg-deb --field "$package" Package Version Architecture Depends
done > evidence/package-dependencies.txt
if grep -Eq 'libcups(image)?2t64' evidence/package-dependencies.txt; then
    echo 'Unexpected time64 package dependency in Bookworm build' >&2
    exit 1
fi
cat evidence/packages.tsv
