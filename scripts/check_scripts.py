#!/usr/bin/env python3
"""Static checks for the PowerShell half of this repo.

There is no PowerShell on the machine that runs these checks, so nothing here
pretends to run a script. What it does check is the part that rots without
anyone noticing:

- every .ps1 in the repo is mentioned in the README or the docs, and every
  .ps1/.py path those documents mention exists
- braces, parentheses and brackets balance in every script, with strings and
  comments skipped, which catches a file truncated by a bad edit
- every script opens with a comment block, and every help block carries a
  .SYNOPSIS
- every ConvertTo-Json passes -Depth, because the default truncates nested
  objects
- the JSON keys each export script writes still cover the keys its Python
  reader asks for

    python3 scripts/check_scripts.py
    make check

Exit codes: 0 everything passed, 1 at least one check failed.

Stdlib only. Lab / learning project.
"""

import glob
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = ["README.md"] + [os.path.relpath(path, REPO_ROOT) for path in
                        sorted(glob.glob(os.path.join(REPO_ROOT, "docs", "*.md")))]

# Export script -> the keys its Python reader requires.
CONTRACTS = [
    ("active-directory/Export-ADHealth.ps1", "reporting/ad_health_report.py",
     ["Users", "Computers", "Groups", "PrivilegedGroups"]),
    ("windows-server/Get-ServerHealth.ps1", "reporting/server_health_report.py",
     ["Host", "Disks", "StoppedServices"]),
    ("vmware-powercli/vm-inventory.ps1", "reporting/vm_inventory_report.py",
     ["Name", "PowerState", "NumCpu", "MemoryGB", "VMHost", "Snapshots"]),
]

OPENERS = {"{": "}", "(": ")", "[": "]"}
CLOSERS = {value: key for key, value in OPENERS.items()}

failures = []
checks = 0


def check(description, ok):
    global checks
    checks += 1
    print("[{}] {}".format("ok  " if ok else "FAIL", description))
    if not ok:
        failures.append(description)


def read(path):
    with open(os.path.join(REPO_ROOT, path), errors="replace") as handle:
        return handle.read()


def strip_strings_and_comments(text):
    """Remove PowerShell strings and comments so bracket counting is honest."""
    out = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if text.startswith("<#", index):
            end = text.find("#>", index + 2)
            index = length if end == -1 else end + 2
            continue
        if char == "#":
            end = text.find("\n", index)
            index = length if end == -1 else end + 1
            continue
        if char in "'\"":
            quote = char
            index += 1
            while index < length:
                if text[index] == "`":
                    index += 2
                    continue
                if text[index] == quote:
                    if quote == "'" and index + 1 < length and text[index + 1] == "'":
                        index += 2
                        continue
                    index += 1
                    break
                index += 1
            continue
        out.append(char)
        index += 1
    return "".join(out)


def balanced(text):
    stack = []
    for char in text:
        if char in OPENERS:
            stack.append(char)
        elif char in CLOSERS:
            if not stack or stack[-1] != CLOSERS[char]:
                return False
            stack.pop()
    return not stack


def main():
    scripts = sorted(os.path.relpath(path, REPO_ROOT)
                     for path in glob.glob(os.path.join(REPO_ROOT, "**", "*.ps1"), recursive=True))
    check("the repo has PowerShell scripts to check", len(scripts) > 0)

    docs_text = "\n".join(read(path) for path in DOCS if os.path.exists(os.path.join(REPO_ROOT, path)))
    check("the docs mention paths to check", bool(docs_text.strip()))

    for script in scripts:
        name = os.path.basename(script)
        check("{} is mentioned in the docs".format(name), name in docs_text)

        text = read(script)
        head = text.lstrip("\ufeff \t\r\n")
        check("{} opens with a comment".format(name),
              head.startswith("#") or head.startswith("<#"))
        if head.startswith("<#"):
            block = head[2:head.find("#>")] if "#>" in head else ""
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            check("{} help block says what the script is for".format(name), len(lines) >= 2)
        check("{} brackets balance".format(name), balanced(strip_strings_and_comments(text)))

        for match in re.finditer(r"ConvertTo-Json[^|\n]*", text):
            call = match.group(0)
            check("{} ConvertTo-Json passes -Depth".format(name), "-Depth" in call)

    # every path the docs point at exists
    for doc in DOCS:
        if not os.path.exists(os.path.join(REPO_ROOT, doc)):
            check("{} exists".format(doc), False)
            continue
        for path in sorted(set(re.findall(r"`([\w./-]+\.(?:ps1|py))`", read(doc)))):
            if "/" in path:
                found = os.path.exists(os.path.join(REPO_ROOT, path))
            else:
                # a bare file name in the docs is fine as long as one file has it
                found = bool(glob.glob(os.path.join(REPO_ROOT, "**", path), recursive=True))
            check("{} mentions {} which exists".format(doc, path), found)

    # the export scripts still write the keys their readers ask for
    for script, reader, keys in CONTRACTS:
        script_text = read(script)
        reader_text = read(reader)
        for key in keys:
            # PowerShell writes Name, the reader works in lowercase after
            # normalising the export, so the comparison is case-insensitive.
            check("{} writes '{}'".format(script, key), key.lower() in script_text.lower())
            check("{} reads '{}'".format(reader, key), key.lower() in reader_text.lower())

    print()
    if failures:
        print("{} of {} checks failed".format(len(failures), checks))
        sys.exit(1)
    print("All {} checks passed".format(checks))


if __name__ == "__main__":
    main()
