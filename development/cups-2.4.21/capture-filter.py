#!/usr/bin/python3
"""Test-container wrapper: inspect raster, then run the real packaged driver."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

CAPTURE = Path("/tmp/ha-cups-capture")
INSPECTOR = "/opt/ha-cups-tests/raster-inspect"


def main():
    job = str(int(sys.argv[1]))
    raster = CAPTURE / (job + ".ras")
    source = open(sys.argv[6], "rb") if len(sys.argv) > 6 else sys.stdin.buffer
    digest = hashlib.sha256()
    size = 0
    with raster.open("wb") as target:
        while data := source.read(1048576):
            target.write(data)
            digest.update(data)
            size += len(data)
    record = json.loads(subprocess.check_output(
        [INSPECTOR, str(raster), os.environ["PPD"], sys.argv[5]], text=True))
    driver = Path(__file__).with_name(Path(__file__).name + ".real")
    record.update(job_id=int(job), driver=driver.name, options=sys.argv[5],
                  raster_bytes=size, raster_sha256=digest.hexdigest())
    # Driver stdout remains connected to CUPS and our capture-only backend.
    result = subprocess.run([str(driver), *sys.argv[1:6], str(raster)],
                            stdin=subprocess.DEVNULL)
    record["driver_exit"] = result.returncode
    temporary = CAPTURE / (job + ".filter.tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n")
    temporary.replace(CAPTURE / (job + ".filter.json"))
    raster.unlink()
    return result.returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print("ERROR: Capture filter: " + str(error), file=sys.stderr)
        sys.exit(1)
