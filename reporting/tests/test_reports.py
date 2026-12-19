#!/usr/bin/env python3
"""Offline test of the report scripts against saved exports.

Runs reporting/vm_inventory_report.py, reporting/ad_health_report.py and
reporting/server_health_report.py as commands, the way they are used, against
the fixtures in tests/fixtures. No
vSphere, no domain controller, no PowerShell. Run from the repo root:

    python3 reporting/tests/test_reports.py
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
VM_REPORT = os.path.join(REPO, "reporting", "vm_inventory_report.py")
AD_REPORT = os.path.join(REPO, "reporting", "ad_health_report.py")
HEALTH_REPORT = os.path.join(REPO, "reporting", "server_health_report.py")
FINDINGS = os.path.join(REPO, "reporting", "findings.py")
FIXTURES = os.path.join(HERE, "fixtures")
VM_JSON = os.path.join(FIXTURES, "vm-inventory.json")
VM_CSV = os.path.join(FIXTURES, "vm-inventory.csv")
CAPACITY = os.path.join(FIXTURES, "host-capacity.csv")
AD_JSON = os.path.join(FIXTURES, "ad-health.json")
HEALTH_JSON = os.path.join(FIXTURES, "server-health.json")
NOW = "2026-12-12T09:00:00"

failures = []


def check(description, ok):
    print("[{}] {}".format("ok  " if ok else "FAIL", description))
    if not ok:
        failures.append(description)


def run(script, *argv):
    return subprocess.run([sys.executable, script] + list(argv),
                          capture_output=True, text=True, cwd=REPO)


def main():
    # ---- VM inventory ------------------------------------------------------
    proc = run(VM_REPORT, VM_JSON, "--now", NOW, "--host-capacity", CAPACITY)
    check("the VM report exits 1 on a finding that needs action", proc.returncode == 1)
    check("an export with 7 VMs is summarised",
          "vm-inventory.json (7 VMs)" in proc.stdout)
    check("a VM with no host is an error",
          "ERROR   lab-orphan: no host in the export" in proc.stdout)
    check("snapshots are counted and named",
          "lab-db01: 3 snapshots, more than 2" in proc.stdout
          and "pre-upgrade" in proc.stdout)
    check("old snapshots are dated",
          "before-patch is 21 days old" in proc.stdout)
    check("duplicate VM names are reported",
          "lab-web01: 2 VMs share this name" in proc.stdout)
    check("powered-off VMs are listed as info",
          "INFO    lab-test01: powered off" in proc.stdout)
    check("large VMs are listed as info", "lab-big: 16 vCPUs" in proc.stdout)
    check("the totals line adds up", "1 error(s), 4 warning(s), 5 info" in proc.stdout)

    proc = run(VM_REPORT, VM_JSON, "--now", NOW, "--host-capacity", CAPACITY,
               "--max-vcpu-ratio", "1.0", "--max-memory-ratio", "0.5")
    check("overcommit is reported when capacity is given",
          "esx01.lab: 1.8 vCPUs per core" in proc.stdout
          and "esx01.lab: 69% of physical memory assigned" in proc.stdout)
    check("overcommit needs the capacity file",
          "vCPUs per core" not in run(VM_REPORT, VM_JSON, "--now", NOW).stdout)

    proc = run(VM_REPORT, VM_JSON, "--now", NOW, "--json")
    try:
        report = json.loads(proc.stdout)
    except ValueError:
        report = {}
    check("--json prints a report", report.get("vms") == 7)
    check("--json findings carry level, subject and message",
          all({"level", "subject", "message"} <= set(item) for item in report.get("findings", [])))
    check("--json counts match", report.get("counts", {}).get("error") == 1)

    proc = run(VM_REPORT, VM_CSV, "--now", NOW)
    check("a CSV export is read too", "vm-inventory.csv (3 VMs)" in proc.stdout)
    check("the CSV path finds the VM with no host", "lab-orphan: no host" in proc.stdout)

    with tempfile.TemporaryDirectory() as workdir:
        markdown = os.path.join(workdir, "vm-review.md")
        proc = run(VM_REPORT, VM_JSON, "--now", NOW, "--host-capacity", CAPACITY,
                   "--markdown", markdown)
        check("--markdown exits 1 like the text run", proc.returncode == 1)
        body = open(markdown).read() if os.path.exists(markdown) else ""
        check("the Markdown report has a table and the export name",
              "| level | subject | finding |" in body and "vm-inventory.json" in body)

        # A file with warnings only: exit 0 by default, 1 with --strict.
        warning_only = os.path.join(workdir, "warning-only.json")
        with open(warning_only, "w") as handle:
            json.dump([{"Name": "lab-old", "PowerState": "PoweredOn", "NumCpu": 2,
                        "MemoryGB": 4, "VMHost": "esx01.lab",
                        "Snapshots": [{"Name": "old", "Created": "2026-11-01T10:00:00"}]}],
                      handle)
        proc = run(VM_REPORT, warning_only, "--now", NOW)
        check("warnings alone exit 0", proc.returncode == 0)
        proc = run(VM_REPORT, warning_only, "--now", NOW, "--strict")
        check("warnings alone exit 1 with --strict", proc.returncode == 1)

        broken = os.path.join(workdir, "broken.json")
        with open(broken, "w") as handle:
            handle.write("{not json")
        proc = run(VM_REPORT, broken)
        check("a file that is not JSON exits 2", proc.returncode == 2)
        check("a file that is not JSON says so", "not valid JSON" in proc.stderr)

        empty = os.path.join(workdir, "empty.json")
        with open(empty, "w") as handle:
            handle.write("[]")
        proc = run(VM_REPORT, empty)
        check("an export with no VMs exits 2", proc.returncode == 2)

    proc = run(VM_REPORT, os.path.join(FIXTURES, "does-not-exist.json"))
    check("a missing export exits 2", proc.returncode == 2)

    # ---- AD health ---------------------------------------------------------
    proc = run(AD_REPORT, AD_JSON, "--now", NOW)
    check("the AD report exits 1 on a finding that needs action", proc.returncode == 1)
    check("the export is summarised", "ad-health.json (6 users, 3 computers)" in proc.stdout)
    check("a disabled account in a privileged group is an error",
          "ERROR   privileged groups: disabled account(s) still in a privileged group" in proc.stdout
          and "old.admin" in proc.stdout)
    check("idle enabled users are reported with their days",
          "youssef.idrissi (193 days)" in proc.stdout)
    check("old passwords are reported", "1 password(s) older than 365 days" in proc.stdout)
    check("passwords that never expire are reported", "salma.elfassi" in proc.stdout)
    check("stale computer accounts are reported", "LAB-TEST02 (404 days)" in proc.stdout)
    check("empty groups are reported as info", "INFO    groups: 1 empty group(s)" in proc.stdout)
    check("privileged group sizes are reported",
          "INFO    Domain Admins: 2 member(s)" in proc.stdout)

    proc = run(AD_REPORT, AD_JSON, "--now", NOW, "--stale-days", "0")
    check("--stale-days changes what counts as stale",
          "3 enabled user(s) idle for more than 0 days" in proc.stdout)

    proc = run(AD_REPORT, AD_JSON, "--now", NOW, "--json")
    try:
        report = json.loads(proc.stdout)
    except ValueError:
        report = {}
    check("the AD --json report has counts", report.get("counts", {}).get("error") == 1)

    with tempfile.TemporaryDirectory() as workdir:
        markdown = os.path.join(workdir, "ad-review.md")
        proc = run(AD_REPORT, AD_JSON, "--now", NOW, "--markdown", markdown)
        body = open(markdown).read() if os.path.exists(markdown) else ""
        check("the AD Markdown report names the domain and the collection time",
              "lab.local" in body and "2026-12-12T09:00:00" in body)
        check("the AD Markdown report has the findings table",
              "| level | subject | finding |" in body)

        broken = os.path.join(workdir, "broken.json")
        with open(broken, "w") as handle:
            handle.write("{not json")
        proc = run(AD_REPORT, broken)
        check("an AD file that is not JSON exits 2", proc.returncode == 2)

    # ---- server health -----------------------------------------------------
    proc = run(HEALTH_REPORT, HEALTH_JSON)
    check("the health report exits 1 on a finding that needs action", proc.returncode == 1)
    check("a snapshot with 3 volumes is summarised",
          "server-health.json (3 volume(s))" in proc.stdout)
    check("a volume under the floor is an error",
          "ERROR   C: volume almost full: 3.2 free of 80.0 GB (4.0%)" in proc.stdout)
    check("a volume between the two thresholds is a warning",
          "WARNING E: volume filling up: 24.0 free of 200.0 GB (12.0%)" in proc.stdout)
    check("a volume with room is only reported as info",
          "INFO    D: 210.5 free of 500.0 GB (42.1%)" in proc.stdout)
    check("stopped automatic services are an error, by name",
          "ERROR   services: 2 automatic service(s) not running" in proc.stdout
          and "- Spooler" in proc.stdout and "- WinRM" in proc.stdout)
    check("uptime past the limit is a warning",
          "WARNING uptime: 47.3 days without a restart (limit 30.0)" in proc.stdout)

    with tempfile.TemporaryDirectory() as workdir:
        clean_path = os.path.join(workdir, "clean.json")
        with open(clean_path, "w") as handle:
            json.dump({"Host": "LAB-FS01", "CollectedAt": "2026-12-10T08:30:00",
                       "UptimeDays": 3.5,
                       "Disks": [{"DeviceID": "C:", "SizeGB": 100.0, "FreeGB": 60.0}],
                       "StoppedServices": []}, handle)
        proc = run(HEALTH_REPORT, clean_path)
        check("a clean snapshot exits 0", proc.returncode == 0)
        check("a clean snapshot has no errors", "0 error(s)" in proc.stdout)

        proc = run(HEALTH_REPORT, clean_path, "--strict")
        check("--strict still exits 0 when nothing is wrong", proc.returncode == 0)

        markdown_path = os.path.join(workdir, "health.md")
        proc = run(HEALTH_REPORT, HEALTH_JSON, "--markdown", markdown_path)
        check("--markdown writes a report", os.path.exists(markdown_path))
        with open(markdown_path) as handle:
            report = handle.read()
        check("the Markdown report names the host", "LAB-DC01" in report)

        proc = run(HEALTH_REPORT, HEALTH_JSON, "--json")
        check("--json prints findings and counts", '"counts"' in proc.stdout)
        check("--json keeps the levels",
              json.loads(proc.stdout)["counts"]["error"] == 2)

        zero_path = os.path.join(workdir, "zero.json")
        with open(zero_path, "w") as handle:
            json.dump({"Host": "LAB-X", "UptimeDays": 1,
                       "Disks": [{"DeviceID": "C:", "SizeGB": 0, "FreeGB": 0}],
                       "StoppedServices": []}, handle)
        proc = run(HEALTH_REPORT, zero_path)
        check("a volume with no size does not crash the report", proc.returncode in (0, 1))
        check("a volume with no size is reported",
              "C: volume almost full" in proc.stdout)

        broken_path = os.path.join(workdir, "broken.json")
        with open(broken_path, "w") as handle:
            handle.write("{not json")
        proc = run(HEALTH_REPORT, broken_path)
        check("a snapshot that is not JSON exits 2", proc.returncode == 2)

    # ---- shared date parsing ----------------------------------------------
    spec = importlib.util.spec_from_file_location("findings", FINDINGS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    check("ISO timestamps parse", module.days_since("2026-12-01T00:00:00",
                                                    module.parse_datetime(NOW)) == 11)
    check(".NET /Date(...)/ timestamps parse",
          module.parse_datetime("/Date(1764547200000)/") is not None)
    check("a missing date is None", module.days_since(None) is None)
    check("a date that is not a date is None", module.days_since("yesterday") is None)

    print()
    if failures:
        print("{} check(s) failed".format(len(failures)))
        sys.exit(1)
    print("All report checks passed")


if __name__ == "__main__":
    main()
