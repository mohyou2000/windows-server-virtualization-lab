<#
Health snapshot of a Windows Server: uptime, disks, stopped automatic services.

Text output is the quick look. -Json emits one object that
reporting/server_health_report.py reads.

.EXAMPLE
    ./Get-ServerHealth.ps1
    ./Get-ServerHealth.ps1 -Json -Out .\server-health.json
#>
param(
    [switch]$Json,
    [string]$Out
)

$os = Get-CimInstance Win32_OperatingSystem
$disks = Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object {
    [pscustomobject]@{
        DeviceID = $_.DeviceID
        SizeGB   = [math]::Round($_.Size / 1GB, 1)
        FreeGB   = [math]::Round($_.FreeSpace / 1GB, 1)
    }
}
$stopped = Get-Service | Where-Object {
    $_.StartType -eq "Automatic" -and $_.Status -ne "Running"
} | ForEach-Object { $_.Name }

if ($Json) {
    $report = [pscustomobject]@{
        Host           = $env:COMPUTERNAME
        CollectedAt    = (Get-Date).ToString("o")
        UptimeDays     = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalDays, 2)
        Disks          = @($disks)
        StoppedServices = @($stopped)
    }
    $json = $report | ConvertTo-Json -Depth 5
    if ($Out) { $json | Set-Content -Path $Out -Encoding UTF8; Write-Host "Wrote $Out" }
    else { $json }
    return
}

"Host:   $env:COMPUTERNAME"
"Uptime: {0:N1} days" -f ((Get-Date) - $os.LastBootUpTime).TotalDays
$disks | Format-Table -AutoSize
$stopped | Format-Table -AutoSize
