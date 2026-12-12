<#
.SYNOPSIS
    Read-only Active Directory health export for the lab.

.DESCRIPTION
    Collects what reporting/ad_health_report.py checks: enabled users and their
    last logon and password dates, stale computer accounts, empty groups and the
    members of the privileged groups. Writes one JSON document.

    Read-only: it calls Get-ADUser, Get-ADComputer, Get-ADGroup and
    Get-ADGroupMember, nothing that changes the directory.

.PARAMETER Out
    Where to write the JSON. Defaults to .\ad-health.json

.PARAMETER PrivilegedGroups
    Groups whose membership is exported for review. Defaults to the built-in
    admin groups.

.PARAMETER MaxUsers
    Safety cap on how many users are exported.

.EXAMPLE
    ./Export-ADHealth.ps1 -Out .\ad-health.json

.NOTES
    Run it on a domain controller or a host with the ActiveDirectory module.
    Values come from the directory as it reports them; LastLogonDate is the
    replicated attribute, so it can lag a busy domain by up to the replication
    interval.
#>
param(
    [string]$Out = ".\ad-health.json",
    [string[]]$PrivilegedGroups = @("Domain Admins", "Enterprise Admins", "Schema Admins", "Administrators"),
    [int]$MaxUsers = 5000
)

Import-Module ActiveDirectory

$users = Get-ADUser -Filter * -Properties LastLogonDate, PasswordLastSet,
    PasswordNeverExpires, MemberOf, Enabled |
    Select-Object -First $MaxUsers |
    ForEach-Object {
        [pscustomobject]@{
            SamAccountName      = $_.SamAccountName
            Name                = $_.Name
            Enabled             = [bool]$_.Enabled
            LastLogonDate       = $_.LastLogonDate
            PasswordLastSet     = $_.PasswordLastSet
            PasswordNeverExpires = [bool]$_.PasswordNeverExpires
            MemberOf            = @($_.MemberOf | ForEach-Object {
                ($_ -split ",")[0] -replace "^CN=", ""
            })
        }
    }

$computers = Get-ADComputer -Filter * -Properties LastLogonDate |
    ForEach-Object {
        [pscustomobject]@{
            Name          = $_.Name
            SamAccountName = $_.SamAccountName
            Enabled       = [bool]$_.Enabled
            LastLogonDate = $_.LastLogonDate
        }
    }

$groups = Get-ADGroup -Filter * | ForEach-Object {
    $members = @(Get-ADGroupMember -Identity $_ -ErrorAction SilentlyContinue)
    [pscustomobject]@{
        Name        = $_.Name
        MemberCount = $members.Count
        Members     = @($members | ForEach-Object { $_.SamAccountName })
    }
}

$privileged = @($PrivilegedGroups | ForEach-Object {
    $group = Get-ADGroup -Identity $_ -ErrorAction SilentlyContinue
    if ($group) {
        [pscustomobject]@{
            Group   = $group.Name
            Members = @(Get-ADGroupMember -Identity $group -ErrorAction SilentlyContinue |
                ForEach-Object { $_.SamAccountName })
        }
    }
})

$report = [pscustomobject]@{
    CollectedAt     = (Get-Date).ToString("o")
    Domain          = (Get-ADDomain).DNSRoot
    Users           = @($users)
    Computers       = @($computers)
    Groups          = @($groups)
    PrivilegedGroups = $privileged
}

$report | ConvertTo-Json -Depth 6 | Set-Content -Path $Out -Encoding UTF8
Write-Host "Wrote $Out"
