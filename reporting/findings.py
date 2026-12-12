#!/usr/bin/env python3
"""Findings shared by the report scripts.

A finding is a dict: level (error, warning or info), subject (the host, VM or
account it is about), message, and an optional detail list. Every report script
collects findings, prints them, and exits non-zero when something needs action.

Stdlib only. Lab / learning project.
"""

import datetime
import re

LEVELS = ("error", "warning", "info")
RANK = {"error": 0, "warning": 1, "info": 2}

ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?")
DOTNET_DATE = re.compile(r"/Date\((-?\d+)([+-]\d{4})?\)/")


def finding(level, subject, message, detail=None):
    if level not in LEVELS:
        raise ValueError("unknown level: {}".format(level))
    return {"level": level, "subject": subject, "message": message,
            "detail": list(detail or [])}


def parse_datetime(value):
    """An ISO 8601 string, a .NET /Date(...)/ string, or a datetime, as datetime."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime.datetime):
        return value.replace(tzinfo=None)
    text = str(value).strip()
    match = DOTNET_DATE.search(text)
    if match:
        millis = int(match.group(1))
        return datetime.datetime.utcfromtimestamp(millis / 1000.0)
    match = ISO.match(text)
    if not match:
        return None
    year, month, day, hour, minute = (int(part) for part in match.groups()[:5])
    second = int(match.group(6) or 0)
    return datetime.datetime(year, month, day, hour, minute, second)


def days_since(value, now=None):
    """Whole days between value and now, or None when the value is missing."""
    moment = parse_datetime(value)
    if moment is None:
        return None
    now = now or datetime.datetime.utcnow()
    return (now - moment).days


def counts(findings):
    result = {level: 0 for level in LEVELS}
    for item in findings:
        result[item["level"]] += 1
    return result


def sort_findings(findings):
    return sorted(findings, key=lambda item: (RANK[item["level"]], item["subject"] or "",
                                              item["message"]))


def render_text(findings, title):
    lines = [title, "=" * len(title), ""]
    if not findings:
        lines.append("No findings.")
        return "\n".join(lines)
    for item in sort_findings(findings):
        lines.append("{} {}: {}".format(item["level"].upper().ljust(7),
                                        item["subject"] or "-", item["message"]))
        for entry in item["detail"]:
            lines.append("          - {}".format(entry))
    totals = counts(findings)
    lines.append("")
    lines.append("{} error(s), {} warning(s), {} info".format(
        totals["error"], totals["warning"], totals["info"]))
    return "\n".join(lines)


def render_markdown(findings, title, context=None):
    lines = ["# {}".format(title), ""]
    for key, value in (context or {}).items():
        lines.append("- **{}**: {}".format(key, value))
    if context:
        lines.append("")
    totals = counts(findings)
    lines.append("**{} error(s), {} warning(s), {} info**".format(
        totals["error"], totals["warning"], totals["info"]))
    lines.append("")
    if not findings:
        lines.append("No findings.")
        return "\n".join(lines)
    lines.append("| level | subject | finding |")
    lines.append("| --- | --- | --- |")
    for item in sort_findings(findings):
        lines.append("| {} | {} | {} |".format(item["level"], item["subject"] or "-",
                                               item["message"]))
    for item in sort_findings(findings):
        if item["detail"]:
            lines.append("")
            lines.append("**{}** ({})".format(item["subject"], item["level"]))
            for entry in item["detail"]:
                lines.append("- {}".format(entry))
    return "\n".join(lines)
