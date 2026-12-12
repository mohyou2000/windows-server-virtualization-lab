#!/usr/bin/env python3
"""Inventory and capacity review of a saved VM export.

Reads what the PowerShell side writes:

    ./vmware-powercli/vm-inventory.ps1 -Server esx01.lab -Json -Out vm-inventory.json

or the CSV the same script writes without -Json. Nothing here talks to vSphere,
so it runs anywhere and against an export collected earlier.

    vm_inventory_report.py vm-inventory.json
    vm_inventory_report.py vm-inventory.json --host-capacity hosts.csv --markdown report.md
    vm_inventory_report.py vm-inventory.csv --strict

What it reports:
  error    a VM with no host in the export
  warning  duplicate VM names, snapshots older than --max-snapshot-days,
           more than --max-snapshots on one VM, a host above --max-vcpu-ratio
           vCPUs per core or --max-memory-ratio times its physical memory
           (both need --host-capacity)
  info     powered-off VMs, very large VMs

Exit codes: 0 nothing needs action, 1 findings that fail the run (warnings only
count with --strict), 2 the export could not be read.

Stdlib only. Lab / learning project.
"""

import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import findings as F  # noqa: E402


class ExportError(Exception):
    """The export could not be read as a VM inventory."""


def load_export(path):
    """A list of VM dicts from JSON or CSV, normalised to lowercase keys."""
    with open(path, errors="replace") as handle:
        text = handle.read()
    if path.lower().endswith(".csv"):
        rows = list(csv.DictReader(text.splitlines()))
    else:
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise ExportError("{} is not valid JSON ({})".format(path, exc))
        if isinstance(data, dict) and "value" in data:
            data = data["value"]  # the shape an API wrapper returns
        if isinstance(data, dict):
            data = [data]  # a single VM exported with ConvertTo-Json
        if not isinstance(data, list):
            raise ExportError("{} holds {}, expected a list of VMs".format(
            path, type(data).__name__))
        rows = data
    return [{(key or "").strip().lower(): value for key, value in row.items()} for row in rows]


def load_host_capacity(path):
    """host -> (cores, memory_gb) from a CSV with host,cores,memory_gb."""
    capacity = {}
    with open(path, errors="replace") as handle:
        for row in csv.DictReader(handle):
            clean = {(key or "").strip().lower(): (value or "").strip()
                     for key, value in row.items()}
            host = clean.get("host")
            if not host:
                continue
            try:
                capacity[host.lower()] = (float(clean.get("cores") or 0),
                                          float(clean.get("memory_gb") or 0))
            except ValueError:
                raise ExportError("bad capacity row for {}".format(host))
    return capacity


def number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def snapshots_of(vm):
    raw = vm.get("snapshots") or []
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        raw = []
    # PowerShell writes Name and Created; the rest of the script works in lowercase.
    return [{(key or "").strip().lower(): value for key, value in item.items()}
            for item in raw if isinstance(item, dict)]


def review(vms, capacity, options, now=None):
    result = []
    by_name = {}
    host_vcpu, host_memory = {}, {}

    for vm in vms:
        name = str(vm.get("name") or "?").strip()
        host = str(vm.get("vmhost") or vm.get("host") or "").strip()
        power = str(vm.get("powerstate") or vm.get("state") or "").strip()
        vcpu = number(vm.get("numcpu"))
        memory = number(vm.get("memorygb"))
        by_name.setdefault(name.lower(), []).append(host)

        if not host:
            result.append(F.finding("error", name, "no host in the export, so nothing can place it"))
        else:
            host_vcpu[host] = host_vcpu.get(host, 0) + vcpu
            host_memory[host] = host_memory.get(host, 0) + memory

        if power.lower() in ("poweredoff", "off"):
            result.append(F.finding("info", name, "powered off"))

        snaps = snapshots_of(vm)
        if len(snaps) > options.max_snapshots:
            result.append(F.finding(
                "warning", name, "{} snapshots, more than {}".format(len(snaps), options.max_snapshots),
                [str(snap.get("name") or "unnamed") for snap in snaps]))
        old = []
        for snap in snaps:
            age = F.days_since(snap.get("created"), now)
            if age is not None and age > options.max_snapshot_days:
                old.append("{} is {} days old".format(snap.get("name") or "unnamed", age))
        if old:
            result.append(F.finding(
                "warning", name, "snapshot older than {} days".format(options.max_snapshot_days), old))

        if vcpu >= options.large_vcpu:
            result.append(F.finding("info", name, "{} vCPUs".format(int(vcpu))))
        if memory >= options.large_memory_gb:
            result.append(F.finding("info", name, "{} GB of memory".format(int(memory))))

    for name, hosts in sorted(by_name.items()):
        if len(hosts) > 1:
            result.append(F.finding("warning", name, "{} VMs share this name".format(len(hosts)),
                                    hosts))

    for host, vcpu in sorted(host_vcpu.items()):
        cores, memory = capacity.get(host.lower(), (0.0, 0.0))
        if not cores:
            continue
        ratio = vcpu / cores
        if ratio > options.max_vcpu_ratio:
            result.append(F.finding(
                "warning", host, "{:.1f} vCPUs per core, above {}".format(ratio, options.max_vcpu_ratio),
                ["{} vCPUs on {} cores".format(int(vcpu), int(cores))]))
        if memory:
            memory_ratio = host_memory.get(host, 0.0) / memory
            if memory_ratio > options.max_memory_ratio:
                result.append(F.finding(
                    "warning", host,
                    "{:.0f}% of physical memory assigned, above {}".format(
                        memory_ratio * 100, int(options.max_memory_ratio * 100)),
                    ["{} GB on {} GB".format(int(host_memory.get(host, 0)), int(memory))]))
    return result


def build_parser():
    parser = argparse.ArgumentParser(description="Review a saved VM inventory export.")
    parser.add_argument("export", help="vm-inventory.json or .csv from vm-inventory.ps1")
    parser.add_argument("--host-capacity", help="CSV with host,cores,memory_gb for overcommit checks")
    parser.add_argument("--max-snapshot-days", type=int, default=7)
    parser.add_argument("--max-snapshots", type=int, default=2)
    parser.add_argument("--max-vcpu-ratio", type=float, default=4.0)
    parser.add_argument("--max-memory-ratio", type=float, default=1.0)
    parser.add_argument("--large-vcpu", type=int, default=16)
    parser.add_argument("--large-memory-gb", type=int, default=64)
    parser.add_argument("--markdown", help="also write a Markdown report here")
    parser.add_argument("--json", action="store_true", help="print the findings as JSON")
    parser.add_argument("--strict", action="store_true", help="fail on warnings too")
    parser.add_argument("--now", help="treat this ISO timestamp as now, for a reproducible report")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        vms = load_export(args.export)
        capacity = load_host_capacity(args.host_capacity) if args.host_capacity else {}
    except ExportError as exc:
        print("vm_inventory_report: {}".format(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print("vm_inventory_report: {}".format(exc), file=sys.stderr)
        return 2
    if not vms:
        print("vm_inventory_report: {} holds no VMs".format(args.export), file=sys.stderr)
        return 2

    now = F.parse_datetime(args.now) if args.now else None
    result = review(vms, capacity, args, now)
    totals = F.counts(result)

    if args.json:
        print(json.dumps({"vms": len(vms), "findings": result, "counts": totals}, indent=2))
    else:
        print(F.render_text(result, "VM inventory review: {} ({} VMs)".format(
            os.path.basename(args.export), len(vms))))

    if args.markdown:
        context = {"Export": os.path.basename(args.export), "VMs": len(vms)}
        if args.host_capacity:
            context["Host capacity"] = os.path.basename(args.host_capacity)
        with open(args.markdown, "w") as handle:
            handle.write(F.render_markdown(result, "VM inventory review", context) + "\n")
        print("\nWrote {}".format(args.markdown))

    if totals["error"] or (args.strict and totals["warning"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
