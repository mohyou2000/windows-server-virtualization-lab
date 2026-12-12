<#
Read-only VM inventory from vCenter or a standalone ESXi host (lab).
Requires: Install-Module VMware.PowerCLI -Scope CurrentUser

Two output shapes, both read by reporting/vm_inventory_report.py:
  default   CSV, one row per VM
  -Json     JSON, one object per VM, with snapshot names and creation dates

.EXAMPLE
    ./vm-inventory.ps1 -Server esx01.lab -Out .\vm-inventory.csv
    ./vm-inventory.ps1 -Server esx01.lab -Json -Out .\vm-inventory.json
#>
param(
    [Parameter(Mandatory)][string]$Server,
    [string]$Out = ".\vm-inventory.csv",
    [switch]$Json
)

Connect-VIServer -Server $Server -Credential (Get-Credential) | Out-Null

$vms = Get-VM | ForEach-Object {
    $snapshots = Get-Snapshot -VM $_ -ErrorAction SilentlyContinue
    [pscustomobject]@{
        Name        = $_.Name
        PowerState  = $_.PowerState
        NumCpu      = $_.NumCpu
        MemoryGB    = [math]::Round($_.MemoryGB, 2)
        UsedSpaceGB = [math]::Round($_.UsedSpaceGB, 1)
        VMHost      = $_.VMHost.Name
        Folder      = $_.Folder.Name
        Snapshots   = @($snapshots | ForEach-Object {
            [pscustomobject]@{ Name = $_.Name; Created = $_.Created }
        })
    }
}

if ($Json) {
    # -Depth 5 keeps the nested snapshot objects; DateTime values serialise as
    # ISO 8601 strings, which is what the report expects.
    $vms | ConvertTo-Json -Depth 5 | Set-Content -Path $Out -Encoding UTF8
}
else {
    $vms | Select-Object Name, PowerState, NumCpu, MemoryGB, UsedSpaceGB, VMHost,
        @{n = "SnapshotCount"; e = { @($_.Snapshots).Count } } |
        Export-Csv -NoTypeInformation -Path $Out
}

Disconnect-VIServer -Confirm:$false
Write-Host "Wrote $Out"
