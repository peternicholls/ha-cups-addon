#!/usr/bin/python3
"""Consume and measure printer-language output; never open a printer device."""
import hashlib
import json
from pathlib import Path
import sys


def main():
    if len(sys.argv) == 1:
        print('direct capture:/ "Capture only" "CI output capture"')
        return 0
    job = str(int(sys.argv[1]))
    source = open(sys.argv[6], "rb") if len(sys.argv) > 6 else sys.stdin.buffer
    digest = hashlib.sha256()
    count = 0
    while data := source.read(1048576):
        count += len(data)
        digest.update(data)
    target = Path("/tmp/ha-cups-capture") / (job + ".backend.json")
    target.write_text(json.dumps({"job_id": int(job), "bytes": count,
                                  "sha256": digest.hexdigest()}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
