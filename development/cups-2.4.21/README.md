# CUPS 2.4.21 development — checkpoint 01 (2026-12-14)

Status: experimental; source-build and unit-test gate prepared, not release-authorised. Do not install this image in Home Assistant.

## Scope and evidence
- Repository baseline: 185c4706185be6de61846eaa94ca6e6d13b27d0a; HA Debian base 7.1.0 (Bookworm).
- Live installation: HA OS 18.4 amd64; CUPS 2.4.2-3+deb12u9; cups-filters 1.28.17-3+deb12u2; Gutenprint 5.3.4; HPLIP 3.22.10.
- USB queues: Brother HL-1110 series; Canon MX390 series (Gutenprint raster driver).
- Canon PPD: w288h432 (4x6, 288 x 432 pt) and w283h425 (nominal 100x150 mm, 283 x 425 pt); IPP advertises na_index-4x6_4x6in and om_small-photo_100x150mm.
- Correct discovery is observed. Job-level loss of the requested media is suspected, not demonstrated; no physical print test is currently possible.
- Relevant upstream: https://github.com/OpenPrinting/cups/issues/1125 ; https://github.com/OpenPrinting/cups/issues/1375 ; https://github.com/OpenPrinting/cups/pull/1651 .
- Upstream release: https://github.com/OpenPrinting/cups/releases/tag/v2.4.21 . Asset SHA-256 is pinned in Dockerfile. Debian newer source uses time64 packaging, so do not install testing/unstable binary packages into Bookworm.

## Gate A — isolated upstream source build
From repository root:
```sh
docker build --progress=plain --platform linux/amd64 \
  -f development/cups-2.4.21/Dockerfile -t ha-cups-source-proof:2.4.21 .
```
The development Dockerfile verifies the release hash, builds on the existing base and invokes upstream PPD/IPP option tests. The GitHub workflow does not push an image, publish a release, or deploy. Passing Gate A demonstrates source compatibility and the specified upstream unit tests only. It does not demonstrate the live fault is fixed.

## Gate B — native Bookworm package backport
Obtain the Debian source for CUPS 2.4.21-1 from an authenticated source-only Debian repository. Compare its packaging with the current Bookworm security source (2.4.2-3+deb12u11 when checked). Audit all Debian patches, configuration defaults, maintainer scripts, split package names, dependencies, exported ABI/symbols, and the time64 transition. Preserve Bookworm-compatible libcups2 and libcupsimage2 package identities or demonstrate a compatible replacement strategy; do not force dependency resolution. Build matched packages in a clean Bookworm build stage and install via apt from local .deb files. Retain existing drivers and filters initially. Record source checksums, exact package versions and build/test receipts.

## Gate C — no-printer integration regression
Create a disposable scheduler with a synthetic or locally supplied Canon PPD and a capture-only backend/filter (no USB devices). Test the real scheduler job path, not just advertised attributes:
- Queue default A4: explicit IPP 4x6, 100x150, A5, then A4; assert effective PPD PageSize, raster dimensions, and independent per-job settings.
- Queue default 4x6: explicit A4; verify it is not replaced by the default.
- Submit media keyword, media-col dimensions, native PageSize, and supported mixed media/source/type attributes separately; record exact requests and actual filter argv/raster results.
- Unspecified size: queue default. Unsupported media with fidelity requested: reject or report substitution accurately.
- Compare old and new scheduler under the same fixture. Confirm input-slot and media-type settings are preserved where explicitly supplied.
- Verify Brother ordinary A4/A5 output, Canon Gutenprint raster pipeline, USB backend availability, mDNS/IPP advertisement, package consistency, and persistence of /data/cups and /data/cups-backup through upgrade/restart/rollback.

## Gate D — logging and release
Correct AccessLog and ErrorLog in cups-files.conf (use CUPS-supported stderr with foreground cupsd); preserve other persistent settings, validate with cupsd -t, and check Docker logs. Retain warn as normal level; use debug2 temporarily for diagnostics only. Separately align config.yaml and release tags after a candidate has passed tests. No tag, image publication, merge to main, or live upgrade until authorised. Physical before/after regression on both printers remains required for acceptance.

The live installation, printer defaults, current production Dockerfile, and release metadata are not changed by this checkpoint.
