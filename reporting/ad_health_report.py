#!/usr/bin/env python3
"""Health review of a saved Active Directory export.

Reads what the PowerShell side writes:

    ./active-directory/Export-ADHealth.ps1 -Out ad-health.json

Nothing here talks to a domain controller, so it runs anywhere and against an
export collected earlier. Read-only in both halves.

    ad_health_report.py ad-health.json
    ad_health_report.py ad-health.json --stale-days 60 --markdown ad-health.md
    ad_health_report.py ad-health.json --json --strict

What it reports:
  error    a disabled account that is still in a privileged group
  warning  enabled users who have not logged on for --stale-days, enabled users
           with a password older than --password-max-days, enabled users whose
           password never expires, computer accounts stale for --stale-days
  info     empty groups, the size of each privileged group

Exit codes: 0 nothing needs action, 1 findings that fail the run (warnings only
count with --strict), 2 the export could not be read.

Stdlib only. Lab / learning project.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import findings as F  # noqa: E402


class ExportError(Exception):
    """The export could not be read as an AD health document."""

MAX_LISTED = 10


def load_export(path):
    with open(path, errors="replace") as handle:
        try:
            data = json.load(handle)
        except ValueError as exc:
            raise ExportError("{} is not valid JSON ({})".format(path, exc))
    if not isinstance(data, dict):
        raise ExportError("{} holds {}, expected one object".format(
            path, type(data).__name__))
    for key in ("Users", "Computers", "Groups", "PrivilegedGroups"):
        if data.get(key) is None:
            data[key] = []
    return data


def listed(names):
    names = sorted(names)
    if len(names) <= MAX_LISTED:
        return names
    return names[:MAX_LISTED] + ["... and {} more".format(len(names) - MAX_LISTED)]


def truthy(value):
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return bool(value)


def review(export, options, now=None):
    result = []
    users = [user for user in export.get("Users") or [] if isinstance(user, dict)]
    computers = [computer for computer in export.get("Computers") or [] if isinstance(computer, dict)]
    groups = [group for group in export.get("Groups") or [] if isinstance(group, dict)]
    privileged = [group for group in export.get("PrivilegedGroups") or [] if isinstance(group, dict)]

    privileged_members = set()
    for group in privileged:
        members = [str(name) for name in group.get("Members") or []]
        privileged_members.update(name.lower() for name in members)
        result.append(F.finding("info", str(group.get("Group") or "?"),
                                "{} member(s)".format(len(members)), sorted(members)))

    enabled = [user for user in users if truthy(user.get("Enabled"))]
    disabled = [user for user in users if not truthy(user.get("Enabled"))]

    stale = []
    for user in enabled:
        age = F.days_since(user.get("LastLogonDate"), now)
        if age is not None and age > options.stale_days:
            stale.append("{} ({} days)".format(user.get("SamAccountName"), age))
    if stale:
        result.append(F.finding("warning", "users", "{} enabled user(s) idle for more than {} days".format(
            len(stale), options.stale_days), listed(stale)))

    old_passwords = []
    for user in enabled:
        if truthy(user.get("PasswordNeverExpires")):
            continue
        age = F.days_since(user.get("PasswordLastSet"), now)
        if age is not None and age > options.password_max_days:
            old_passwords.append("{} ({} days)".format(user.get("SamAccountName"), age))
    if old_passwords:
        result.append(F.finding(
            "warning", "users", "{} password(s) older than {} days".format(
                len(old_passwords), options.password_max_days), listed(old_passwords)))

    never_expires = [str(user.get("SamAccountName")) for user in enabled
                     if truthy(user.get("PasswordNeverExpires"))]
    if never_expires:
        result.append(F.finding("warning", "users",
                                "{} enabled account(s) whose password never expires".format(
                                    len(never_expires)), listed(never_expires)))

    disabled_privileged = [str(user.get("SamAccountName")) for user in disabled
                           if str(user.get("SamAccountName", "")).lower() in privileged_members]
    if disabled_privileged:
        result.append(F.finding("error", "privileged groups",
                                "disabled account(s) still in a privileged group",
                                listed(disabled_privileged)))

    stale_computers = []
    for computer in computers:
        age = F.days_since(computer.get("LastLogonDate"), now)
        if age is not None and age > options.stale_days:
            stale_computers.append("{} ({} days)".format(computer.get("Name"), age))
    if stale_computers:
        result.append(F.finding(
            "warning", "computers", "{} computer account(s) idle for more than {} days".format(
                len(stale_computers), options.stale_days), listed(stale_computers)))

    empty = [str(group.get("Name")) for group in groups if int(group.get("MemberCount") or 0) == 0]
    if empty:
        result.append(F.finding("info", "groups", "{} empty group(s)".format(len(empty)), listed(empty)))

    return result


def build_parser():
    parser = argparse.ArgumentParser(description="Review a saved Active Directory health export.")
    parser.add_argument("export", help="ad-health.json from Export-ADHealth.ps1")
    parser.add_argument("--stale-days", type=int, default=90)
    parser.add_argument("--password-max-days", type=int, default=365)
    parser.add_argument("--markdown", help="also write a Markdown report here")
    parser.add_argument("--json", action="store_true", help="print the findings as JSON")
    parser.add_argument("--strict", action="store_true", help="fail on warnings too")
    parser.add_argument("--now", help="treat this ISO timestamp as now, for a reproducible report")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        export = load_export(args.export)
    except ExportError as exc:
        print("ad_health_report: {}".format(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print("ad_health_report: {}".format(exc), file=sys.stderr)
        return 2

    now = F.parse_datetime(args.now) if args.now else None
    result = review(export, args, now)
    totals = F.counts(result)

    if args.json:
        print(json.dumps({"findings": result, "counts": totals}, indent=2))
    else:
        print(F.render_text(result, "AD health review: {} ({} users, {} computers)".format(
            os.path.basename(args.export), len(export.get("Users") or []),
            len(export.get("Computers") or []))))

    if args.markdown:
        context = {"Export": os.path.basename(args.export),
                   "Domain": export.get("Domain") or "unknown",
                   "Collected": export.get("CollectedAt") or "unknown",
                   "Users": len(export.get("Users") or []),
                   "Computers": len(export.get("Computers") or [])}
        with open(args.markdown, "w") as handle:
            handle.write(F.render_markdown(result, "AD health review", context) + "\n")
        print("\nWrote {}".format(args.markdown))

    if totals["error"] or (args.strict and totals["warning"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
