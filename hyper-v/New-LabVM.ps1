<#
.SYNOPSIS  Create a Gen 2 Hyper-V VM for lab use.
.EXAMPLE   .\New-LabVM.ps1 -Name LAB-DC01 -IsoPath D:\iso\ws2022.iso
#>
param(
    [Parameter(Mandatory)][string]$Name,
    [Parameter(Mandatory)][string]$IsoPath,
    [int]$MemoryGB = 4,
    [int]$DiskGB = 60,
    [int]$CpuCount = 2,
    [string]$SwitchName = "LabSwitch",
    [string]$VmRoot = "C:\HyperV"
)
$ErrorActionPreference = "Stop"
$vhd = Join-Path $VmRoot "$Name\$Name.vhdx"
New-Item -ItemType Directory -Path (Split-Path $vhd) -Force | Out-Null
New-VHD -Path $vhd -SizeBytes ($DiskGB * 1GB) -Dynamic | Out-Null
New-VM -Name $Name -Generation 2 -MemoryStartupBytes ($MemoryGB * 1GB) -VHDPath $vhd -SwitchName $SwitchName -Path $VmRoot | Out-Null
Set-VMProcessor -VMName $Name -Count $CpuCount
Add-VMDvdDrive -VMName $Name -Path $IsoPath
$dvd = Get-VMDvdDrive -VMName $Name
Set-VMFirmware -VMName $Name -FirstBootDevice $dvd
Write-Host "Created $Name. Start it with: Start-VM -Name $Name"
