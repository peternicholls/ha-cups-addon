# CUPS 2.4.21 native Bookworm package preparation

Prepared 14 December 2026. This records source preparation and packaging
decisions. Native amd64 packages and their installed image have now built in
CI; this record does not authorise deployment.

## Source provenance checked

The source is Debian's `cups_2.4.21-1.dsc` publication and its three referenced
archives, all retrieved from the [Debian pool](https://deb.debian.org/debian/pool/main/c/cups/).
The upstream archive is byte-identical to the OpenPrinting 2.4.21 source
asset pinned in the earlier development proof.

| File | SHA-256 |
| --- | --- |
| cups_2.4.21-1.dsc | 43c53d04235f5ecf5d3095484cf543f231b56388fd597a43757827b2c9d3b0c3 |
| cups_2.4.21.orig.tar.gz | 7ec48cf2a818266a31f8c38cb4c986c689f7776605de83b352a55e7281bea70f |
| cups_2.4.21.orig.tar.gz.asc | 944bea759e225cc552bfa0900e1f55a1bcfd1ef9e7c778a9d957d19bba65e454 |
| cups_2.4.21-1.debian.tar.xz | 4ed2f68e224458ec96b5e8db2ad4106e0d1923079345d10cf7ca3e72a23ccdef |

`gpgv` accepted the .dsc signature using the keyring from Bookworm's
`debian-keyring_2022.12.24_all.deb`. The signer is Debian maintainer Thorsten
Alteholz, fingerprint `6201FBFFDBBDE07822EABB9696FCAC0D387B5847`; signature date
8 December 2026. This was checked locally with Bookworm's
`gpgv_2.2.40-1.1+deb12u2_amd64.deb` extracted into an isolated directory.
The builder repeats signature and file-hash verification before extraction.

`dpkg-source` successfully extracted the verified source and applied all 13
Debian patches. Their current revisions match 2.4.21; old Bookworm security
backport patches are not reapplied over the newer source.

## Bookworm adaptation

The packages build natively on the add-on's Debian base 7.1.0. They retain
Debian's package split and configure choices, including `/usr/lib/cups`,
`/etc/cups`, `/run/cups`, CUPS group `lp`, system groups `root lpadmin`,
GnuTLS, Avahi, libusb, GSSAPI and PAM. Debian's checks against exported
library-symbol manifests remain at level 4.

The deterministic preparation script makes these scoped adjustments:

- Restore `libcups2` and `libcupsimage2` package names and references,
  remove their time64-transition replacement/conflict clauses, and use
  Bookworm build tools and libc rather than unstable binary packages.
- Restore `adduser`-based `lpadmin` creation in the daemon/client maintainer
  scripts. Do not add systemd-sysusers as a runtime dependency.
- Use Bookworm's `/lib/systemd/system` package paths. HA still runs its
  existing s6 services; this does not change its service supervision.
- Exclude Debian's general-purpose `testfile` backend from the shipped
  daemon package. The image tests supply their own capture mechanism.
- Mark the custom package version `2.4.21-1~ha1+bookworm`, identify its local
  maintainer, and preserve Debian's historical changelog below the new entry.
- Replace only the upstream CGI **test harness**, with its known original
  hash checked before replacement. Production CGI validation is unchanged.

The Bookworm and current Debian symbol lists differ by one new public
`libcups` API (`cupsHMACData`, introduced in 2.4.7), two formerly optional
private GnuTLS symbols marked missing, and package names. The public
`libcupsimage` symbol list is unchanged. This comparison supports the
backport approach but does not replace the strict binary symbol checks or
installed-driver execution tests.

## Test scope and honest reporting

The Debian scheduler test script includes a root-run skip and a patch that
turns an environment-dependent warning-count failure into a pass. This
build does **not** use that script as its acceptance gate.

Instead its explicit `override_dh_auto_test` runs upstream `testppd`,
`testpwg test.ppd`, `testipp`, `testoptions`, and the corrected `testcgi`.
Every direct test run must return success and print no failed assertion.
The CGI harness checks valid CSRF credentials and rejection of absent or
mismatched credentials. The separate installed-image tests must cover the
scheduler, filters/drivers, real media options, logging and web pages.

Initial local validation: all source digests and Debian signature accepted;
all Debian patches applied; preparation transformations and resulting
package/control/install names checked; Python and shell syntax passed.
The corrected CGI harness was separately compiled by its author against
the same upstream release on Debian 13, with four cases passing. Native
Bookworm compilation and package installation subsequently passed, including
the complete final [CI run 49291789592](https://github.com/peternicholls/ha-cups-addon/actions/runs/49291789592),
including strict exported-symbol checks and all 90 explicit unit assertions
(50 PPD, 20 PWG, 14 IPP, 2 option and 4 CGI checks). Apt dependency checks and
dpkg audit passed in the installed image. The final run also passed all 15
candidate print cases and the complete startup and saved-state checks. The
combined result and exact evidence identity are recorded in the
[development verification receipt](../VERIFICATION.md).

The builder puts normal `.deb` packages and evidence in `/out`. Runtime
should install only its existing CUPS runtime package set. Development
packages may be used in a disposable test image to compile the raster
inspector; they are not needed in the final add-on image. No debug-symbol
packages are copied to `/out`.
