<#
Read-only VM inventory from vCenter or a standalone ESXi host (lab).
Requires: Install-Module VMware.PowerCLI -Scope CurrentUser
#>
param([Parameter(Mandatory)][string]$Server, [string]$Out = ".\vm-inventory.csv")
Connect-VIServer -Server $Server -Credential (Get-Credential) | Out-Null
Get-VM | Select-Object Name, PowerState, NumCpu, MemoryGB,
    @{n="UsedGB"; e={[math]::Round($_.UsedSpaceGB, 1)}}, VMHost |
    Export-Csv -NoTypeInformation -Path $Out
Disconnect-VIServer -Confirm:$false
Write-Host "Wrote $Out"
