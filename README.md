# Windows Server & Virtualization Lab

> Lab / learning project built on a personal test environment. Not production work and contains no employer data.

PowerShell scripts and notes I use to practice Hyper-V, VMware (PowerCLI) and Windows Server administration in a home lab. These are learning exercises, not production experience. Test in a lab only.

- `hyper-v/New-LabVM.ps1`: create a Gen 2 VM from an ISO
- `hyper-v/Get-VMReport.ps1`: VM inventory and resource report
- `vmware-powercli/vm-inventory.ps1`: read-only vSphere inventory export
- `windows-server/Install-ADDS-Lab.ps1`: promote a lab domain controller
- `windows-server/Get-ServerHealth.ps1`: quick health check (disk, services, uptime)
- `active-directory/New-LabUsers.ps1`: bulk-create lab AD users from a CSV (reviewed by hand, not executed here, no Windows box)
- `notes/`: what I learned and what I still want to learn
