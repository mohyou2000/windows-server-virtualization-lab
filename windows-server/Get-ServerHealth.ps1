# Quick health snapshot of a Windows Server: uptime, disks, stopped automatic services.
$os = Get-CimInstance Win32_OperatingSystem
"Host:   $env:COMPUTERNAME"
"Uptime: {0:N1} days" -f ((Get-Date) - $os.LastBootUpTime).TotalDays
Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" |
    Select-Object DeviceID, @{n="FreeGB"; e={[math]::Round($_.FreeSpace/1GB,1)}}, @{n="SizeGB"; e={[math]::Round($_.Size/1GB,1)}}
Get-Service | Where-Object { $_.StartType -eq "Automatic" -and $_.Status -ne "Running" } |
    Select-Object Name, Status
