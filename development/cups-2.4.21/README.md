# CUPS 2.4.21 development candidate

Updated 14 December 2026. Branch: `dev/cups-2.4.21`.

**Status: complete amd64 candidate CI passed, including native packages,
print comparisons, startup and saved-state recovery. No release, merge,
registry publication or live upgrade has been performed.** The add-on
version is `1.3.0-dev.1`, with CUPS packages `2.4.21-1~ha1+bookworm`.

## Why this change

The installed Canon MX390-series Gutenprint queue advertises A4, 4×6 and
nominal 100×150 mm correctly, but the owner reports that client-selected paper
sizes are only honoured after changing the server default. The job that fails
has not been captured, and a physical print test is currently unavailable.

[CUPS #1125](https://github.com/OpenPrinting/cups/issues/1125),
[#1375](https://github.com/OpenPrinting/cups/issues/1375) and
[PR #1651](https://github.com/OpenPrinting/cups/pull/1651) address relevant
IPP/PPD media translation and explicit option precedence. This candidate uses
[CUPS 2.4.21](https://github.com/OpenPrinting/cups/releases/tag/v2.4.21).
These fixes make the upgrade relevant; they do not prove that the reported
printer fault has the same cause.

## Implementation

The production Dockerfile on this development branch now builds native
Bookworm packages from hash-pinned, signed Debian source. It retains the
current HA Debian base 7.1.0, Bookworm library identities, print filters and
printer drivers. It installs the matched package set through apt, preserving
normal dependency checks and strict exported-symbol checks. See
[packaging notes](bookworm/PACKAGING-NOTES.md) for exact source hashes,
patch provenance and the scoped compatibility changes.

Logging now uses `AccessLog stderr` and `ErrorLog stderr` in persistent
`cups-files.conf`. The migration preserves unrelated settings, ownership,
permissions and symlinks. A missing file inherits the packaged defaults.
The service runs CUPS in the foreground and now resolves the persisted
configuration paths before launch. This lets CUPS check the real `/data/cups`
directory's ownership and permissions while retaining the `/etc/cups` symlink
for clients and backups. An explicit custom `ServerRoot` directive still
overrides CUPS's inferred directory. Queue defaults are not changed by the
migration.

The foreground D-Bus service now uses `--nopidfile`; s6 already supervises its
process. This fixes the full-container restart failure reproduced when the
old launch left `/run/dbus/pid` behind and consequently blocked Avahi and CUPS.

The upstream CGI test omitted the required session credentials and returned
success after printing a failure. The replacement changes only the test,
checks both acceptance and rejection, and returns a failure status on any
mismatch. Production session validation is unchanged. See the
[CGI receipt](CGI-TEST-RECEIPT.md).

## Validation and limitations

The original [source proof run](https://github.com/peternicholls/ha-cups-addon/actions/runs/49280067361)
verified the upstream archive and compilation on Bookworm. Its explicit
PPD/PWG/IPP/options step printed 86 passes and no failures; a separate CGI
fixture failure in the broader compile was not propagated by upstream make.
The CGI receipt records the reproduced defect and corrected local tests.

The final [candidate run](https://github.com/peternicholls/ha-cups-addon/actions/runs/49291789592)
passed all 90 explicit upstream/test-harness assertions, all five logging
migration checks, all 15 candidate print cases, and the complete startup and
saved-state checks. Its old-package baseline passed 13 cases and failed
two: standard `PageSize=4x6` and 4×6 `media` combined with `PageSize=A4` both
produced A4 raster output. The candidate produced 4×6 for both. The
[verification receipt](VERIFICATION.md) records the tested commit, artifact
digest, individual cases, startup evidence, earlier failures and limitations.

The development workflow now builds the actual packages and image, then runs:

- Explicit upstream PPD, PWG, IPP, options and corrected CGI tests. A printed
  failed assertion or nonzero test status fails the package build.
- Persistent logging migration tests, including duplicate directives,
  metadata, missing configuration, symlinks and repeated starts.
- Installed scheduler tests using generated Canon MX390 Gutenprint and
  Brother HL-1110 brlaser PPDs, real PDF/raster/driver execution, captured raster
  dimensions and effective options, and a backend that only counts bytes.
- The same job cases against the old Bookworm CUPS packages for comparison.
  Baseline mismatches are recorded; candidate mismatches fail the workflow.
- Normal s6 startup with a local Supervisor API fixture, CUPS web/CGI and
  administration access, ingress, D-Bus/Avahi availability, logging and queue
  persistence across a full container restart. The extended test also checks
  old/new package image transitions and recovery of missing printer definitions
  from the app's rolling backup.

No test container receives host ports or USB devices. The isolated scheduler
and startup containers use `--network none`. No job can reach either home
printer. Test tools and capture backends are excluded from the add-on image.

These tests do not substitute for HA Supervisor acceptance, network discovery
from an Apple client, physical USB printing, margins, colour or photo quality.
The baseline is the Bookworm package revision installed during CI, not a copy
of the owner's running container. The current automated target is amd64;
other configured architectures remain unverified by this candidate workflow.

## Reproduce on a Docker build machine

From the repository root:

```sh
docker build --platform linux/amd64 --target cups-build -t ha-cups-build:dev .
docker build --platform linux/amd64 -t ha-cups-candidate:dev .
docker build --platform linux/amd64 --target runtime-base -t ha-cups-baseline:dev .
docker build -f development/cups-2.4.21/Dockerfile.tests \
  --build-arg TEST_BASE=ha-cups-candidate:dev -t ha-cups-candidate-tests:dev .
mkdir -p results
docker run --rm --network none -v "$PWD/results:/results" \
  --entrypoint python3 ha-cups-candidate-tests:dev \
  /opt/ha-cups-tests/test-printing.py
bash development/cups-2.4.21/test-boot.sh ha-cups-candidate-tests:dev results
```

The workflow retains build/test evidence for 14 days. It never pushes an image
or creates a release. The tag-triggered production release workflow is
unchanged. Do not tag or install this development version until the candidate
is reviewed and a live trial is authorised.

## Live trial and recovery

Before an authorised trial, take a Home Assistant backup including this app,
record the currently installed image/revision, and retain the current image.
The app's rolling `/data/cups-backup` is useful for missing queue definitions
but is not an immutable pre-upgrade backup; startup and shutdown refresh it.
For rollback, restore the saved app backup with its matching previous image,
rather than relying on changes made inside a running container.

Physical acceptance should include Canon A4 → explicit 4×6 → A4 with the queue
default unchanged; nominal 100×150 mm as a separate case; the original sending
application; and Brother A4/A5. Compare requested job attributes, effective
filter options and the resulting sheet/feed. Restore normal `warn` logging
after diagnostic capture. The user's live queue defaults and printers have
not been altered by this development work.
