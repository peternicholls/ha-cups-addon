#!/usr/bin/python3
"""Actual scheduler/raster/driver tests. ONLY run in a disposable CI container.

No printer devices or network peers are used. This replaces two filter programs
inside the test container and runs a private loopback-only scheduler.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
BASE = Path("/tmp/ha-cups-regression")
CAPTURE = Path("/tmp/ha-cups-capture")
SERVER = "localhost:8631"
OPERATION = """GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR name requesting-user-name root
"""


def run(args, check=True, timeout=120):
    result = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError(" ".join(map(str, args)) + "\n" + result.stdout[-12000:])
    return result


def pdf(path):
    content = b"0 0 0 rg\n36 36 12 12 re f\n"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << >> /Contents 4 0 R >>",
               b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"endstream"]
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, item in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode() + item + b"\nendobj\n")
    position = len(data)
    data.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{position}\n%%EOF\n".encode())
    path.write_bytes(data)


def start_scheduler(log):
    BASE.mkdir(mode=0o755)
    for directory in ("etc", "run", "spool", "cache", "spool/tmp"):
        (BASE / directory).mkdir(mode=0o755, exist_ok=True)
    (BASE / "cups-files.conf").write_text(f"""User lp
Group lp
SystemGroup lpadmin
AccessLog stderr
ErrorLog stderr
PageLog {BASE}/page_log
ServerRoot {BASE}/etc
StateDir {BASE}/run
RequestRoot {BASE}/spool
CacheDir {BASE}/cache
TempDir {BASE}/spool/tmp
""")
    (BASE / "cupsd.conf").write_text("""LogLevel debug
AccessLogLevel all
Listen localhost:8631
Browsing No
WebInterface Yes
DefaultEncryption Never
DefaultPolicy capture
PreserveJobHistory Yes
PreserveJobFiles No
<Location />
  Order allow,deny
  Allow localhost
</Location>
<Policy capture>
  <Limit All>
    Order allow,deny
    Allow localhost
  </Limit>
</Policy>
""")
    arguments = ["cupsd", "-c", str(BASE / "cupsd.conf"), "-s", str(BASE / "cups-files.conf")]
    run(arguments + ["-t"])
    process = subprocess.Popen(arguments + ["-f"], stdout=log, stderr=log)
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("Private scheduler exited; inspect the saved cups.log")
        try:
            with socket.create_connection(("localhost", 8631), timeout=0.2):
                return process
        except OSError:
            time.sleep(0.1)
    process.terminate()
    raise RuntimeError("Private scheduler did not become ready")


def make_queues(results, mode):
    models = run(["lpinfo", "-h", SERVER, "-m"]).stdout.splitlines()
    info = {}
    for queue, pattern, driver in (("Canon", r"(?i)canon.*mx390", "gutenprint"),
                                   ("Brother", r"(?i)brother.*hl-?1110", "brlaser")):
        matches = [line for line in models if re.search(pattern, line) and driver in line.lower()]
        if not matches:
            raise RuntimeError(f"Packaged {queue} model is unavailable")
        model = matches[0].split()[0]
        run(["lpadmin", "-h", SERVER, "-p", queue, "-v", "capture:/" + queue,
             "-m", model, "-E", "-o", "printer-is-shared=false",
             "-o", "printer-error-policy=abort-job", "-o", "PageSize=A4"])
        ppd = BASE / "etc/ppd" / (queue + ".ppd")
        text = ppd.read_text(errors="replace")
        choices = {key: re.findall(r"^\*" + key + r" ([^/:\s]+)[/:]", text, re.M)
                   for key in ("PageSize", "InputSlot", "MediaType", "Resolution")}
        resolutions = [(int(m[1]) * int(m[2] or m[1]), choice) for choice in choices["Resolution"]
                       if (m := re.search(r"(\d+)(?:x(\d+))?dpi", choice))]
        if not resolutions:
            raise RuntimeError(f"No numerical low-resolution choice for {queue}")
        resolution = min(resolutions)[1]
        run(["lpadmin", "-h", SERVER, "-p", queue, "-o", "Resolution=" + resolution])
        filters = re.findall(r'^\*cupsFilter2?:\s*"[^"\n]*\s(\S+)"', text, re.M)
        expected = "rastertogutenprint" if queue == "Canon" else "rastertobrlaser"
        actual = next((name for name in filters if expected in name), None)
        if not actual:
            raise RuntimeError(f"Expected {expected} filter absent from packaged {queue} PPD")
        path = Path("/usr/lib/cups/filter") / actual
        path.rename(path.with_name(path.name + ".real"))
        shutil.copyfile(HERE / "capture-filter.py", path)
        path.chmod(0o755)
        shutil.copyfile(ppd, results / f"{mode}-{queue}.ppd")
        info[queue] = {"model": model, "driver": actual, "resolution": resolution,
                       "choices": choices, "ppd_sha256": hashlib.sha256(ppd.read_bytes()).hexdigest()}
    return info


def media_col(x, y):
    return ("ATTR collection media-col { MEMBER collection media-size { "
            f"MEMBER integer x-dimension {x} MEMBER integer y-dimension {y} " + "} }")


def print_case(case, results, mode):
    name, queue, attrs, expected, points, extras = case
    request = "{\nNAME \"" + name + "\"\nOPERATION Print-Job\n" + OPERATION + """ATTR mimeMediaType document-format application/pdf
GROUP job-attributes-tag
ATTR integer copies 1
ATTR boolean fit-to-page true
""" + attrs + "\nFILE $filename\nSTATUS successful-ok\nSTATUS successful-ok-ignored-or-substituted-attributes\nEXPECT job-id\n}\n"
    request += "{\nNAME \"Wait for terminal state\"\nOPERATION Get-Job-Attributes\n" + OPERATION + """ATTR integer job-id $job-id
DELAY 0.5
STATUS successful-ok
EXPECT job-state WITH-VALUE >5 REPEAT-NO-MATCH REPEAT-LIMIT 180
DISPLAY job-state
DISPLAY job-state-reasons
}
"""
    request += "{\nNAME \"Require completed state\"\nOPERATION Get-Job-Attributes\n" + OPERATION + """ATTR integer job-id $job-id
STATUS successful-ok
EXPECT job-state WITH-VALUE 9
}
"""
    request_file = BASE / (name + ".test")
    request_file.write_text(request)
    result = run(["ipptool", "-tv", "-f", str(BASE / "page.pdf"),
                  "ipp://" + SERVER + "/printers/" + queue, str(request_file)], check=False)
    (results / f"{mode}-{name}.ipp.txt").write_text(result.stdout)
    # ipptool can exit zero after an earlier successful test even when parsing
    # a later test fails. Never treat its exit status alone as completion proof.
    if "ipptool: Unexpected token" in result.stdout:
        raise RuntimeError("ipptool could not parse the complete test: " + result.stdout.splitlines()[-1])
    ids = re.findall(r"job-id \(integer\) = (\d+)", result.stdout)
    states = re.findall(r"job-state \(enum\) = (\S+)", result.stdout)
    record = {"name": name, "queue": queue, "request_attributes": attrs,
              "expected_page_size": expected, "expected_points": points, "errors": []}
    if result.returncode:
        record["errors"].append("IPP submission/completion expectation failed")
    if not re.search(r"Require completed state\s+\[PASS\]", result.stdout):
        record["errors"].append("Final completion test did not pass")
    if not states or states[-1] not in ("completed", "9"):
        record["errors"].append("Completed job state was not observed")
    record["job_state"] = 9 if states and states[-1] in ("completed", "9") else (states[-1] if states else None)
    if not ids:
        record["errors"].append("No returned job id")
    else:
        job = ids[-1]
        record["job_id"] = int(job)
        for kind in ("filter", "backend"):
            path = CAPTURE / f"{job}.{kind}.json"
            if path.exists():
                record[kind] = json.loads(path.read_text())
            else:
                record["errors"].append("Missing " + kind + " capture")
        if capture := record.get("filter"):
            for key, value in {"PageSize": expected, **extras}.items():
                if capture["marked"][key] != value:
                    record["errors"].append(f"{key}: {capture['marked'][key]!r}, expected {value!r}")
            size = capture["raster"]["cupsPageSize"]
            if not all(size):
                size = capture["raster"]["PageSize"]
            if any(abs(actual - wanted) > 1.2 for actual, wanted in zip(size, points)):
                record["errors"].append(f"Raster paper size {size}, expected {points} points")
            if not all(capture["raster"]["pixels"]) or not all(capture["raster"]["resolution"]):
                record["errors"].append("Invalid raster dimensions/resolution")
            if capture["driver_exit"]:
                record["errors"].append("Real packaged printer driver failed")
        if record.get("backend", {}).get("bytes", 0) <= 0:
            record["errors"].append("Real driver produced no captured printer-language bytes")
    record["passed"] = not record["errors"]
    print(("PASS " if record["passed"] else "FAIL ") + name + (": " + "; ".join(record["errors"]) if record["errors"] else ""), flush=True)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--results", default="/results")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise RuntimeError("Run only as root inside the disposable CI test container")
    mode = "baseline" if args.baseline else "candidate"
    results = Path(args.results)
    results.mkdir(parents=True, exist_ok=True)
    report = {"mode": mode, "scope": "loopback scheduler, packaged PPDs, actual raster and driver output; no physical printer", "cases": []}
    report["cups_version"] = run(["dpkg-query", "-W", "-f=${Version}", "cups-daemon"]).stdout.strip()
    report["packages"] = run(["dpkg-query", "-W", "cups-daemon", "libcups2", "cups-filters", "printer-driver-gutenprint", "printer-driver-brlaser"]).stdout
    CAPTURE.mkdir(mode=0o755)
    account = pwd.getpwnam("lp")
    os.chown(CAPTURE, account.pw_uid, account.pw_gid)
    backend = Path("/usr/lib/cups/backend/capture")
    shutil.copyfile(HERE / "capture-backend.py", backend)
    backend.chmod(0o755)
    process = None
    try:
        with (results / (mode + "-cups.log")).open("w") as log:
            process = start_scheduler(log)
            pdf(BASE / "page.pdf")
            report["printers"] = info = make_queues(results, mode)
            canon = info["Canon"]["choices"]
            for key in ("A4", "A5", "w288h432", "w283h425"):
                if key not in canon["PageSize"]:
                    raise RuntimeError("Canonical media absent from generated Canon PPD: " + key)
            if "GlossyPaper" not in canon["MediaType"] or not canon["InputSlot"]:
                raise RuntimeError("Canon fixture lacks expected GlossyPaper/InputSlot options")
            slot = canon["InputSlot"][-1]
            four = "ATTR keyword media na_index-4x6_4x6in"
            cases = [
                ("canon-media-4x6", four, "w288h432", [288, 432], {}),
                ("canon-media-100x150", "ATTR keyword media om_small-photo_100x150mm", "w283h425", [283, 425], {}),
                ("canon-collection-4x6", media_col(10160, 15240), "w288h432", [288, 432], {}),
                ("canon-collection-100x150", media_col(10000, 15000), "w283h425", [283, 425], {}),
                ("canon-native-pagesize", "ATTR name PageSize w288h432", "w288h432", [288, 432], {}),
                ("canon-standard-pagesize", "ATTR name PageSize 4x6", "w288h432", [288, 432], {}),
                ("canon-conflicting-pagesize", four + "\nATTR name PageSize A4", "w288h432", [288, 432], {}),
                ("canon-photo-type-and-source", four + f"\nATTR name MediaType GlossyPaper\nATTR name InputSlot {slot}", "w288h432", [288, 432], {"MediaType": "GlossyPaper", "InputSlot": slot}),
                ("canon-a5", "ATTR keyword media iso_a5_148x210mm", "A5", [420, 595], {}),
                ("canon-a4", "ATTR keyword media iso_a4_210x297mm", "A4", [595, 842], {}),
                ("canon-default-a4", "", "A4", [595, 842], {}),
            ]
            for name, attributes, expected, points, extra in cases:
                report["cases"].append(print_case((name, "Canon", attributes, expected, points, extra), results, mode))
            run(["lpadmin", "-h", SERVER, "-p", "Canon", "-o", "PageSize=w288h432"])
            for case in (("canon-a4-over-photo-default", "Canon", "ATTR keyword media iso_a4_210x297mm", "A4", [595, 842], {}),
                         ("canon-default-photo", "Canon", "", "w288h432", [288, 432], {}),
                         ("brother-a4", "Brother", "ATTR keyword media iso_a4_210x297mm", "A4", [595, 842], {}),
                         ("brother-a5", "Brother", "ATTR keyword media iso_a5_148x210mm", "A5", [420, 595], {})):
                report["cases"].append(print_case(case, results, mode))
            # CUPS 2.4.x Validate-Job does not fully validate media. Record the
            # actual response separately; do not misreport it as a rejection gate.
            validation = BASE / "unsupported.test"
            validation.write_text("{\nOPERATION Validate-Job\n" + OPERATION + "ATTR boolean ipp-attribute-fidelity true\nGROUP job-attributes-tag\nATTR keyword media deliberately-unsupported-paper\nSTATUS client-error-attributes-or-values-not-supported\n}\n")
            observed = run(["ipptool", "-tv", "ipp://" + SERVER + "/printers/Canon", str(validation)], check=False)
            (results / (mode + "-unsupported.ipp.txt")).write_text(observed.stdout)
            report["unsupported_media_validation"] = {"rejected_as_unsupported": observed.returncode == 0, "informational": True, "reason": "CUPS 2.4.x Validate-Job does not implement complete media validation"}
    except Exception as error:
        report["setup_or_execution_error"] = str(error)
        print("FATAL: " + str(error), flush=True)
    finally:
        if process:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        report["passed"] = sum(case["passed"] for case in report["cases"])
        report["failed"] = len(report["cases"]) - report["passed"]
        (results / (mode + "-printing.json")).write_text(json.dumps(report, indent=2) + "\n")
    print(f"{mode}: {report['passed']} passed, {report['failed']} failed", flush=True)
    return int("setup_or_execution_error" in report or (report["failed"] > 0 and not args.baseline))


if __name__ == "__main__":
    sys.exit(main())
