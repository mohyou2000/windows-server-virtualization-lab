# How the pieces fit together

Two halves, joined by a file. The PowerShell side runs where the systems are and
writes what it saw; the Python side reads that file anywhere and decides what
needs attention.

```
        the collecting half runs where the systems are
                                       |
                                       v
        +--------------------------------------------------------------+
        | PowerShell, on a Windows host or a box with PowerCLI         |
        |   hyper-v/Get-VMReport.ps1        local Hyper-V inventory    |
        |   vmware-powercli/vm-inventory.ps1  -Json / CSV export       |
        |   active-directory/Export-ADHealth.ps1   read-only           |
        |   windows-server/Get-ServerHealth.ps1    -Json               |
        +--------------------------------------------------------------+
                                       |
                                       v
        +--------------------------------------------------------------+
        | saved exports   plain files in the repo's fixtures or        |
        | wherever you put them: vm-inventory.json, vm-inventory.csv,  |
        | ad-health.json, server-health.json                           |
        +--------------------------------------------------------------+
                                       |
                                       v
        +--------------------------------------------------------------+
        | the reviewing half runs anywhere with python3                |
        |   reporting/vm_inventory_report.py                           |
        |   reporting/ad_health_report.py                              |
        |   reporting/server_health_report.py                          |
        | shared: reporting/findings.py (levels, parsing, rendering)   |
        +--------------------------------------------------------------+
                                       |
                                       v
        +--------------------------------------------------------------+
        | one shape out of all three                                   |
        | text or --json or --markdown, then an exit code:             |
        | 0 nothing needs action, 1 something does                     |
        | (warnings only count with --strict), 2 unreadable input      |
        +--------------------------------------------------------------+
```

Nothing in `reporting/` talks to Hyper-V, vSphere or a domain controller, and
nothing in the PowerShell scripts decides what is wrong. That split is the point:
the collecting half needs the credentials and the operating system, the reviewing
half needs neither, so a review can be rerun on a laptop against an export
someone sent, and the thresholds can change without touching a server.

## The three reviews and what each one flags

| Review | Input | Errors | Warnings |
| --- | --- | --- | --- |
| `vm_inventory_report.py` | `vm-inventory.json` or `.csv`, optional `host,cores,memory_gb` file | VM with no host, duplicate names, snapshot stack too deep | snapshots older than the threshold, host over its vCPU or memory ratio |
| `ad_health_report.py` | `ad-health.json` | disabled account still in a privileged group | idle enabled users, old passwords, passwords that never expire, stale computers |
| `server_health_report.py` | `server-health.json` | volume under the free-space floor, automatic service not running | volume filling up, uptime past the limit |

All three print a text report by default, `--json` for a pipeline and
`--markdown` for something to read later, and all three exit 1 when something
needs action.

## Which file does what

| File | Job |
| --- | --- |
| `hyper-v/Get-VMReport.ps1` | quick table of local Hyper-V VMs |
| `hyper-v/New-LabVM.ps1` | create a Gen 2 lab VM from an ISO |
| `vmware-powercli/vm-inventory.ps1` | read-only vSphere inventory, JSON or CSV |
| `active-directory/Export-ADHealth.ps1` | read-only AD export: users, computers, groups, privileged groups |
| `active-directory/New-LabUsers.ps1` | bulk-create lab users from a CSV |
| `windows-server/Get-ServerHealth.ps1` | uptime, volumes, stopped automatic services; `-Json` for the review |
| `windows-server/Install-ADDS-Lab.ps1` | promote a lab domain controller |
| `reporting/findings.py` | the shared finding shape, date parsing, text and Markdown rendering |
| `reporting/vm_inventory_report.py` | the VM review |
| `reporting/ad_health_report.py` | the AD review |
| `reporting/server_health_report.py` | the server health review |
| `reporting/tests/test_reports.py` | runs all three against the fixtures |
| `reporting/tests/fixtures/` | one saved export per review, plus the capacity and CSV cases |

## What runs without Windows

`make check` runs the test suite, which drives all three reports against the
saved exports in `reporting/tests/fixtures`: the findings they should produce,
the CSV path, the Markdown and JSON output, the exit codes, and the date parsing
both PowerShell and Python formats use. The PowerShell half needs a Windows host
and, for the vSphere and AD exports, the matching module on it.
