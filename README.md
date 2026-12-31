# Windows Server & Virtualization Lab

> Lab / learning project built on a personal test environment. Not production work and contains no employer data.

PowerShell scripts for Hyper-V, PowerCLI, Active Directory and Windows Server in a home lab, and a Python half that reads what they export and says what needs attention. Learning exercises, not production experience: test in a lab only.

Three things it is built around:

- Two halves joined by a file. The PowerShell side runs where the systems are and writes JSON or CSV; the reviewing side runs anywhere with `python3`. Nothing in `reporting/` talks to Hyper-V, vSphere or a domain controller, and no script decides what is wrong.
- One shape out of three reviews. Every report prints findings with a level, offers text, `--json` or `--markdown`, and exits 0 when nothing needs action, 1 when something does (warnings only count with `--strict`) and 2 when the input cannot be read, so a report can gate a pipeline.
- Both halves are checked without a Windows box. The reviews run on saved exports, and 84 static checks read the `.ps1` files themselves: every script the docs mention, every documented path, balanced brackets, `ConvertTo-Json -Depth`, and the JSON keys each export writes still covering what its reader asks for.

![Two halves joined by a file, and what each one is allowed to do](docs/diagram-two-halves.svg)

## What is here
- `hyper-v/New-LabVM.ps1`: create a Gen 2 VM from an ISO
- `hyper-v/Get-VMReport.ps1`: VM inventory and resource report
- `vmware-powercli/vm-inventory.ps1`: read-only vSphere inventory export
- `windows-server/Install-ADDS-Lab.ps1`: promote a lab domain controller
- `windows-server/Get-ServerHealth.ps1`: quick health check (disk, services, uptime), `-Json` for the review tool
- `active-directory/New-LabUsers.ps1`: bulk-create lab AD users from a CSV
- `active-directory/Export-ADHealth.ps1`: read-only AD health export (users, computers, groups, privileged groups)
- `notes/`: what I learned and what I still want to learn

## Reports from saved exports

The PowerShell side can write JSON (`-Json` on the inventory and health scripts), and `reporting/` reads those files anywhere, with no Windows box and no vSphere in the loop:

```bash
# on a host with PowerCLI
./vmware-powercli/vm-inventory.ps1 -Server esx01.lab -Json -Out vm-inventory.json

# anywhere with python3
python3 reporting/vm_inventory_report.py vm-inventory.json --host-capacity hosts.csv --markdown vm-review.md
```

- `reporting/vm_inventory_report.py`: VM inventory review. Flags VMs with no host, duplicate names, snapshots older than a threshold or stacked too deep, and hosts above a vCPU-per-core or memory ratio when a `host,cores,memory_gb` file is given. Also reads the CSV the inventory script writes without `-Json`.
- `reporting/ad_health_report.py`: Active Directory review from `Export-ADHealth.ps1`. Flags idle enabled users, old passwords, passwords that never expire, stale computer accounts, empty groups, and a disabled account still sitting in a privileged group.
- `reporting/server_health_report.py`: server health review from `Get-ServerHealth.ps1 -Json`. Flags a volume under the free-space floor or filling up, automatic services that are not running, and an uptime long enough to mean patching or a pending reboot was missed.
- All three print findings with a level, write a Markdown report with `--markdown`, print JSON with `--json`, and exit non-zero when something needs action (warnings only count with `--strict`). The first two take `--now` for a reproducible review of an old export.

`python3 reporting/tests/test_reports.py` runs all three against the saved exports in `reporting/tests/fixtures` (59 checks): the findings, the CSV path, the Markdown and JSON output, the exit codes, and the date parsing. `make check` runs it.

`docs/how-it-fits.md` has the one-page map: the PowerShell half that writes the exports, the Python half that reads them, and what each review flags.

## Checks you can run here

```bash
make check
```

143 checks with no Windows box and no vSphere: 59 over the saved exports (the VM inventory, AD health and server health reviews, the CSV path, Markdown and JSON output, exit codes and date parsing) and 84 static checks on the PowerShell scripts (every script mentioned in the docs, every documented path present, balanced brackets, ConvertTo-Json with -Depth, and the JSON keys each export writes still covering what its Python reader asks for). Needs `python3`.

## Other labs in this series

- [zabbix-monitoring-lab](https://github.com/mohyou2000/zabbix-monitoring-lab) - Compose Zabbix stack, hand-written templates, a Python API toolkit, and NOC checks that run against a saved `/proc` tree.
- [grafana-prometheus-lab](https://github.com/mohyou2000/grafana-prometheus-lab) - Provisioned Grafana with Prometheus and Zabbix datasources, dashboards as JSON, and an alert rule audit that runs on the files.
- [log-pipeline-lab](https://github.com/mohyou2000/log-pipeline-lab) - Fluentd to OpenSearch log pipeline, with the index template and dashboards kept in the repo and checked without OpenSearch.
- [ansible-zabbix-agent](https://github.com/mohyou2000/ansible-zabbix-agent) - Ansible role that rolls out Zabbix Agent 2 on Debian/Ubuntu, with host registration through the JSON-RPC API.

Each one stands alone: its own compose file or playbook, its own checks, nothing shared between them.
