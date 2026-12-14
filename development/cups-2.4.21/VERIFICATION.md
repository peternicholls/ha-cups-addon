# CUPS 2.4.21 development verification

Date: 14 December 2026. Target: amd64 Home Assistant app image.

**Result: PASS.** The complete amd64 candidate workflow succeeded on
14 December 2026 at 13:04 UTC. Its downloaded artifact was verified against
GitHub's SHA-256 digest, then its unit logs, print reports and startup logs
were inspected. Physical printing and real HA deployment remain pending.

## Revisions and evidence

| Item | Identity |
| --- | --- |
| Unchanged main baseline | `185c4706185be6de61846eaa94ca6e6d13b27d0a` |
| Candidate code and tests | `06efca9ecab870bead76bac46ca3034e80ceff67` |
| Development branch | `dev/cups-2.4.21` |
| App version | `1.3.0-dev.1` |
| CI run | [49291789592](https://github.com/peternicholls/ha-cups-addon/actions/runs/49291789592) |
| Artifact | [16751509761](https://github.com/peternicholls/ha-cups-addon/actions/runs/49291789592/artifacts/16751509761), 425,533 bytes |
| Artifact SHA-256 | `95c5a9437af9fbd5c754ae155c786ffe5ca27265172a808016ea80e203745aec` |

The workflow publishes evidence as a GitHub Actions artifact retained for
14 days (this artifact expires on 28 December 2026). It does not publish
container images or releases. This receipt
preserves the test scope and material observations after the artifact expires.
Documentation-only commits after the tested revision do not change executable
code, build instructions or test cases.

## Environment and package controls

The build uses the app's existing HA Debian base `7.1.0` and Debian Bookworm
libraries. The candidate packages are `2.4.21-1~ha1+bookworm`, built from
hash-pinned Debian source with its signed source manifest verified before
extraction. All 13 matching Debian patches apply. Library-symbol checks run
at strict level 4. Runtime packages are installed through apt; dependency
checks and `dpkg --audit` run against the resulting image. See
[packaging notes](bookworm/PACKAGING-NOTES.md) for hashes and adaptation scope.

The comparison uses Bookworm CUPS `2.4.2-3+deb12u11`. The owner's pasted
installation was `2.4.2-3+deb12u9`; CI is not a copy of that live container.
Both comparison images retain these drivers and filters:

| Component | Package version |
| --- | --- |
| cups-filters | `1.28.17-3+deb12u2` |
| printer-driver-gutenprint | `5.3.4.20220624T01008808d602-1` |
| printer-driver-brlaser | `6-3` |

## Explicit unit and migration checks

The final native run passed all 90 explicit CUPS assertions, with no printed
failures in the gated tests. All five logging-migration checks also passed.

| Test | Passing assertions |
| --- | ---: |
| PPD | 50 |
| PWG | 20 |
| IPP | 14 |
| Option parsing | 2 |
| Corrected CGI test | 4 |
| **Total** | **90** |

The CGI test repair covers valid cookie/form credentials and three rejection
cases. It changes the upstream test only, not production validation; see the
[CGI receipt](CGI-TEST-RECEIPT.md).

Five separate logging-migration checks cover duplicate/mixed-case directives,
preservation of unrelated settings and metadata, repeat-start idempotence,
missing-file initialisation, symlink preservation and failure with no seed.
The first check includes both directive and metadata assertions.

## Actual scheduler, raster and driver comparison

The final run confirmed **old CUPS 13/15; candidate 15/15**, matching the
preceding completed comparisons. The table below records the final artifact.

The harness generates PPDs from the installed Canon MX390-series Gutenprint
and Brother HL-1110 brlaser drivers. Each case submits a PDF to an isolated
scheduler, records the actual raster header and effective PPD choices,
executes the real driver and counts its output through a capture backend.
Every passing case requires completed IPP job state 9, successful driver exit,
non-empty final output and the expected page dimensions. No physical printer
or host port is attached; test containers use `--network none`.

| Case | Old CUPS | Candidate |
| --- | --- | --- |
| Canon `media=na_index-4x6_4x6in` | Pass | Pass |
| Canon `media=om_small-photo_100x150mm` | Pass | Pass |
| Canon 4×6 `media-col` dimensions | Pass | Pass |
| Canon 100×150 mm `media-col` dimensions | Pass | Pass |
| Canon native `PageSize=w288h432` | Pass | Pass |
| Canon standard `PageSize=4x6` | **Fail: A4 raster** | **Pass: 4×6 raster** |
| Canon 4×6 `media` with conflicting `PageSize=A4` | **Fail: A4 raster** | **Pass: 4×6 raster** |
| Canon 4×6 plus explicit glossy type and front source | Pass | Pass |
| Canon explicit A5 | Pass | Pass |
| Canon explicit A4 | Pass | Pass |
| Canon unspecified size with A4 default | Pass | Pass |
| Canon explicit A4 over a 4×6 default | Pass | Pass |
| Canon unspecified size with a 4×6 default | Pass | Pass |
| Brother explicit A4 | Pass | Pass |
| Brother explicit A5 | Pass | Pass |

For each of the two failures, old CUPS marks `A4` and produces a
595×842-point raster (4958×7017 pixels at 600 dpi). The candidate marks
`w288h432` and produces 288×432 points (2400×3600 pixels at 600 dpi). The
corresponding real Gutenprint output is 23,879 versus 12,426 bytes. These
numbers describe this test document and driver settings, not arbitrary photos.
Both old jobs report completion despite the wrong dimensions.

The nominal 100×150 mm case maps separately to `w283h425`, as required by the
installed PPD. It is not conflated with 4×6 inches. The Canon raster actually
uses 600 dpi despite the test queue's `Resolution=300dpi` selection; the
Brother raster uses 300 dpi. This receipt reports observed raster values.

These results demonstrate relevant size-mapping/precedence failures and their
resolution in this candidate. They do not establish that the owner's original
uncaptured request takes the same path.

## Normal startup and saved-state checks

All startup and saved-state checks passed. The gate exercised the actual s6
service tree with a local Supervisor API fixture, including:

- CUPS configuration validation, web/CGI access, correct and incorrect admin
  credentials, and ingress version JSON.
- D-Bus and Avahi socket availability, executable USB backend and resolved
  backend library dependencies.
- Foreground access/debug logging through `cups-files.conf`, with normal
  `warn` logging restored after capture.
- Byte-identical PPD and retained 4×6/glossy defaults after a full restart.
- The same saved queue across candidate → old-package → candidate images.
- Recovery from the app's rolling backup after stopped-container removal of
  only the disposable fixture's printer definitions and PPD.

The canonical-path launch resolves `/etc/cups` to `/data/cups` for CUPS's
permission checks. It avoids an upstream symlink/O_PATH failure that otherwise
logs `Bad file descriptor` while attempting ownership repair. Clients and
backup scripts retain the existing `/etc/cups` symlink. An explicitly active
custom `ServerRoot` can override the inferred path and is not silently changed.

The full restart exposed a retained `/run/dbus/pid` blocking the next D-Bus
start. The foreground service now uses `--nopidfile`, leaving process
supervision to s6. The [D-Bus manual](https://dbus.freedesktop.org/doc/dbus-daemon.1.html)
documents this option's precedence over configured PID-file creation. No
repository service uses that PID file; Avahi uses the bus socket.

## Earlier run results

Earlier red runs are retained as diagnostic evidence; their successful
substeps are not represented as successful complete runs.

| Run | Overall result and correction |
| --- | --- |
| [49280067361](https://github.com/peternicholls/ha-cups-addon/actions/runs/49280067361) | Initial source proof passed its explicit 86 checks; its wider build exposed the obsolete CGI test's false-success status, subsequently repaired. |
| [49286174716](https://github.com/peternicholls/ha-cups-addon/actions/runs/49286174716) | Failed: an ipptool delay token stopped the job-capture harness early. Corrected the token and required explicit completed job state. |
| [49287284596](https://github.com/peternicholls/ha-cups-addon/actions/runs/49287284596) | Failed startup fixture after passing native build and all candidate prints. Added missing Supervisor endpoints; corrected the production canonical-path permission issue found in the logs. |
| [49289298940](https://github.com/peternicholls/ha-cups-addon/actions/runs/49289298940) | Failed on a request during cupsctl's brief socket reload after passing startup/authentication. Added bounded readiness retries; version metadata is now parsed, not accepted solely on HTTP status. |
| [49290276635](https://github.com/peternicholls/ha-cups-addon/actions/runs/49290276635) | Passed initial s6/auth/ingress/backend checks, then failed full restart because D-Bus left its PID file behind. Corrected the foreground D-Bus service with `--nopidfile`. |

## Limits and remaining acceptance

This is an amd64 development candidate, not a release or a completed HA trial.
The other configured architectures have not been built here. The Supervisor
is a local fixture; real HA acceptance, Apple-client network discovery, USB
communication, feed length, margins, colour and photo quality remain untested.
The standalone `Validate-Job` unsupported-media probe is informational because
CUPS 2.4.x does not implement complete media validation; it is not counted as
a passing rejection check.

No live app settings or printer defaults were changed. Main is unchanged; no
merge, tag, release, registry image publication or live upgrade was performed.

For an authorised live trial, first take an HA backup including the app and
retain its previous image. The rolling `/data/cups-backup` is refreshed during
normal operation and is not an immutable pre-upgrade backup. When the owner
can observe the printer, test the original sender with A4 → explicit 4×6 → A4
without changing the queue default, separately test 100×150 mm, and check
Brother A4/A5. Capture requested attributes, effective filter options and the
physical result; restore normal logging afterwards.
