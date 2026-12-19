#!/usr/bin/env python3
"""Health review of a saved Windows Server health snapshot.

Reads what the PowerShell side writes:

    ./windows-server/Get-ServerHealth.ps1 -Json -Out server-health.json

Nothing here talks to a server, so it runs anywhere and against a snapshot
collected earlier. Read-only in both halves.

    server_health_report.py server-health.json
    server_health_report.py server-health.json --min-free-percent 15 --markdown health.md
    server_health_report.py server-health.json --json --strict

What it reports:
  error    a volume below --min-free-gb or --min-free-percent, an automatic
           service that is not running, a snapshot with no host name
  warning  a volume below --warn-free-percent, uptime above --max-uptime-days
           (patching and pending reboots live in that number)
  info     one line per volume, and the collection time

Exit codes: 0 nothing needs action, 1 findings that fail the run (warnings only
count with --strict), 2 the snapshot could not be read.

Stdlib only. Lab / learning project.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import findings as F  # noqa: E402


class SnapshotError(Exception):
    """The file could not be read as a server health snapshot."""


MAX_LISTED = 10


def load_snapshot(path):
    with open(path, errors="replace") as handle:
        try:
            data = json.load(handle)
        except ValueError as exc:
            raise SnapshotError("{} is not valid JSON ({})".format(path, exc))
    if not isinstance(data, dict):
        raise SnapshotError("{} holds {}, expected one object".format(
            path, type(data).__name__))
    if data.get("Disks") is None:
        data["Disks"] = []
    if data.get("StoppedServices") is None:
        data["StoppedServices"] = []
    return data


def number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def listed(names):
    names = sorted(names)
    if len(names) <= MAX_LISTED:
        return names
    return names[:MAX_LISTED] + ["... and {} more".format(len(names) - MAX_LISTED)]


def percent_free(disk):
    size = number(disk.get("SizeGB"))
    if size <= 0:
        return None
    return 100.0 * number(disk.get("FreeGB")) / size


def review(snapshot, options):
    result = []

    host = str(snapshot.get("Host") or "?")
    collected = snapshot.get("CollectedAt") or "unknown"
    result.append(F.finding("info", host, "snapshot collected {}".format(collected)))

    for disk in snapshot.get("Disks") or []:
        if not isinstance(disk, dict):
            continue
        device = str(disk.get("DeviceID") or "?").rstrip(":") or "?"
        free_gb = number(disk.get("FreeGB"))
        size_gb = number(disk.get("SizeGB"))
        share = percent_free(disk)
        described = "{} free of {} GB".format(free_gb, size_gb)
        if share is not None:
            described += " ({:.1f}%)".format(share)
        if free_gb < options.min_free_gb or (share is not None and share < options.min_free_percent):
            result.append(F.finding("error", device, "volume almost full: " + described))
        elif share is not None and share < options.warn_free_percent:
            result.append(F.finding("warning", device, "volume filling up: " + described))
        else:
            result.append(F.finding("info", device, described))

    stopped = [str(name) for name in snapshot.get("StoppedServices") or [] if str(name).strip()]
    if stopped:
        result.append(F.finding(
            "error", "services",
            "{} automatic service(s) not running".format(len(stopped)),
            listed(stopped)))

    uptime = snapshot.get("UptimeDays")
    if uptime is not None:
        days = number(uptime, -1.0)
        if days < 0:
            result.append(F.finding("warning", "uptime", "uptime is not a number: {!r}".format(uptime)))
        elif days > options.max_uptime_days:
            result.append(F.finding(
                "warning", "uptime",
                "{:.1f} days without a restart (limit {})".format(days, options.max_uptime_days)))

    return result


def build_parser():
    parser = argparse.ArgumentParser(description="Review a saved Windows Server health snapshot.")
    parser.add_argument("snapshot", help="server-health.json from Get-ServerHealth.ps1")
    parser.add_argument("--min-free-gb", type=float, default=10.0)
    parser.add_argument("--min-free-percent", type=float, default=10.0)
    parser.add_argument("--warn-free-percent", type=float, default=20.0)
    parser.add_argument("--max-uptime-days", type=float, default=30.0)
    parser.add_argument("--markdown", help="also write a Markdown report here")
    parser.add_argument("--json", action="store_true", help="print the findings as JSON")
    parser.add_argument("--strict", action="store_true", help="fail on warnings too")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        snapshot = load_snapshot(args.snapshot)
    except SnapshotError as exc:
        print("server_health_report: {}".format(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print("server_health_report: {}".format(exc), file=sys.stderr)
        return 2

    result = review(snapshot, args)
    totals = F.counts(result)

    if args.json:
        print(json.dumps({"findings": result, "counts": totals}, indent=2))
    else:
        print(F.render_text(result, "Server health review: {} ({} volume(s))".format(
            os.path.basename(args.snapshot), len(snapshot.get("Disks") or []))))

    if args.markdown:
        context = {"Snapshot": os.path.basename(args.snapshot),
                   "Host": snapshot.get("Host") or "unknown",
                   "Collected": snapshot.get("CollectedAt") or "unknown",
                   "Uptime (days)": snapshot.get("UptimeDays", "unknown"),
                   "Volumes": len(snapshot.get("Disks") or [])}
        with open(args.markdown, "w") as handle:
            handle.write(F.render_markdown(result, "Server health review", context) + "\n")
        print("\nWrote {}".format(args.markdown))

    if totals["error"] or (args.strict and totals["warning"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
