#!/usr/bin/env python3
"""Adapt the hash-pinned Debian 2.4.21-1 packaging to Bookworm's ABI.

The existing patch queue is applied by dpkg-source before this script. This
script changes packaging and one test harness; production CUPS code is left
as supplied by Debian. Each nontrivial substitution asserts its source text.
"""
from hashlib import sha256
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]).resolve()
harness = Path(sys.argv[2]).resolve()
debian = root / "debian"


def replace_once(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise SystemExit(f"Unexpected upstream content in {path}: {old!r}")
    path.write_text(text.replace(old, new))


# Build without the post-Bookworm time_t transition. Reuse the unchanged
# SONAMEs and explicit native package identities the installed drivers need.
for path in sorted(debian.rglob("*"), reverse=True):
    if path.is_file():
        data = path.read_bytes()
        # Preserve the historical Debian changelog verbatim below our entry.
        updated = data
        if path.name != "changelog":
            updated = data.replace(b"libcupsimage2t64", b"libcupsimage2")
            updated = updated.replace(b"libcups2t64", b"libcups2")
        if updated != data:
            path.write_bytes(updated)
        name = path.name.replace("libcupsimage2t64", "libcupsimage2")
        name = name.replace("libcups2t64", "libcups2")
        if name != path.name:
            target = path.with_name(name)
            if target.exists():
                raise SystemExit(f"Refusing packaging path collision: {target}")
            path.rename(target)

control = debian / "control"
replace_once(control, "Build-Depends: dpkg-dev (>= 1.22.5),",
             "Priority: optional\nBuild-Depends: dpkg-dev (>= 1.21.22),\n"
             " autoconf,\n automake,\n patch,\n po-debconf,")
replace_once(control, " pkgconf,", " pkg-config,")
for package in ("libcups2", "libcupsimage2"):
    replace_once(control, f"Package: {package}\nProvides: ${{t64:Provides}}\n"
                 f"Replaces: {package}\nBreaks: {package} (<< ${{source:Version}})\n",
                 f"Package: {package}\n")
data = control.read_text()
old = " systemd | systemd-standalone-sysusers | systemd-sysusers,"
if data.count(old) != 2:
    raise SystemExit("Unexpected systemd-sysusers dependency count")
data = data.replace(old, " adduser,")
data = data.replace("Homepage: https://github.com/OpenPrinting/cups/\n",
                    "Homepage: https://github.com/OpenPrinting/cups/\n"
                    "Rules-Requires-Root: no\n")
data = data.replace("Maintainer: Debian Printing Team <debian-printing@lists.debian.org>\n",
                    "Maintainer: HA CUPS development <noreply@localhost>\n"
                    "XSBC-Original-Maintainer: Debian Printing Team "
                    "<debian-printing@lists.debian.org>\n")
data = re.sub(r"^Uploaders:\n(?: .+\n)+", "", data, flags=re.M)
control.write_text(data)

# Keep Bookworm's service paths; s6 remains the HA service supervisor. No
# dependency on systemd-sysusers is introduced just to create lpadmin.
for name in ("rules", "cups-daemon.install", "not-installed"):
    path = debian / name
    path.write_text(path.read_text().replace("/usr/lib/systemd/system", "/lib/systemd/system")
                    .replace("\nusr/lib/systemd/system", "\nlib/systemd/system"))
replace_once(debian / "cups-daemon.postinst", 'if [ "$1" = configure ]; then\n',
             'if [ "$1" = configure ]; then\n'
             '    if ! getent group lpadmin >/dev/null; then\n'
             '        addgroup --system lpadmin\n'
             '    fi\n')
(debian / "cups-client.postinst").write_text('''#!/bin/sh
set -e
if [ "$1" = configure ] && ! getent group lpadmin >/dev/null; then
    addgroup --system lpadmin
fi
#DEBHELPER#
exit 0
''')

# Debian's generic file-output backend is for its autopkgtest. The development
# job tests use their own fixed capture destination; do not ship it in runtime.
replace_once(debian / "cups-daemon.install",
             "debian/local/testfile usr/lib/cups/backend\n", "")

# Retain Debian's strict exported-symbol comparison. Replace the root-skipped
# scheduler test target with explicit named tests, with no fail-as-pass logic.
rules = debian / "rules"
data = rules.read_text()
data, count = re.subn(
    r"^override_dh_auto_test:\n.*?(?=^override_dh_auto_clean:)",
    "override_dh_auto_test:\n\t./debian/run-ha-unit-tests\n"
    "\t[ -r cups-config ] && grep -vq $(DEB_HOST_MULTIARCH) cups-config\n\n",
    data, count=1, flags=re.M | re.S)
if count != 1:
    raise SystemExit("Could not replace the known Debian test target")
rules.write_text(data)

# The original test fixture omits CSRF credentials, and its test program
# returns zero after FAIL. Change the test only; keep CGI production validation.
test = root / "cgi-bin" / "testcgi.c"
if sha256(test.read_bytes()).hexdigest() != "52ec931d31ed5c4f59727ebba2ec386e0a95d54754882361323e122c9e05ac21":
    raise SystemExit("Unexpected original CGI test; review before replacement")
if sha256(harness.read_bytes()).hexdigest() != "d1cc13aabe1d92ca16937d94705cb5ee380676ec95f1aacfb1402e6599fa450a":
    raise SystemExit("Unexpected replacement CGI test; review before replacement")
test.write_bytes(harness.read_bytes())

changelog = debian / "changelog"
changelog.write_text('''cups (2.4.21-1~ha1+bookworm) bookworm; urgency=medium

  * Development-only native Bookworm rebuild of Debian 2.4.21-1.
  * Retain Bookworm libcups2/libcupsimage2 identities and adduser setup.
  * Exclude the Debian autopkgtest file-output backend from runtime.
  * Run explicit PPD, PWG, IPP, options and corrected CGI unit tests.
    Installed scheduler and driver tests are a separate image gate.

 -- HA CUPS development <noreply@localhost>  Mon, 14 Dec 2026 12:00:00 +0000

''' + changelog.read_text())

print("Prepared CUPS 2.4.21-1~ha1+bookworm; strict symbol checking retained")
