<#
.SYNOPSIS
    Bulk-create lab users in Active Directory from a CSV file.

.DESCRIPTION
    Lab / learning script. Reads a CSV with Name, SamAccountName, Group and
    creates the users in the lab OU, sets an initial password, and adds them
    to the requested group. Run on a lab domain controller only.

    CSV columns: Name, SamAccountName, Group
    See lab-users.example.csv for the shape.

.PARAMETER CsvPath
    Path to the CSV file.

.PARAMETER OU
    Distinguished name of the OU to create users in.

.PARAMETER InitialPassword
    Initial password for all new users; they must change it at first logon.

.EXAMPLE
    ./New-LabUsers.ps1 -CsvPath ./lab-users.csv -OU "OU=LabUsers,DC=lab,DC=local"

.NOTES
    Written and reviewed by hand. Not executed in CI here (no Windows box in
    this environment), so test it in your own lab before relying on it.
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory = $true)]
    [string]$CsvPath,

    [Parameter(Mandatory = $true)]
    [string]$OU,

    [Parameter(Mandatory = $true)]
    [SecureString]$InitialPassword
)

Import-Module ActiveDirectory

$users = Import-Csv -Path $CsvPath
$created = 0
$skipped = 0

foreach ($user in $users) {
    $sam = $user.SamAccountName.Trim()
    if (Get-ADUser -Filter "SamAccountName -eq '$sam'" -ErrorAction SilentlyContinue) {
        Write-Warning "$sam already exists, skipping"
        $skipped++
        continue
    }

    if ($PSCmdlet.ShouldProcess($sam, "Create AD user")) {
        New-ADUser `
            -Name $user.Name `
            -SamAccountName $sam `
            -Path $OU `
            -AccountPassword $InitialPassword `
            -ChangePasswordAtLogon $true `
            -Enabled $true
        $created++

        if ($user.Group) {
            try {
                Add-ADGroupMember -Identity $user.Group -Members $sam -ErrorAction Stop
                Write-Verbose "$sam added to $($user.Group)"
            }
            catch {
                Write-Warning "$sam created but could not join $($user.Group): $_"
            }
        }
    }
}

Write-Host "Done. Created: $created, skipped (already existed): $skipped"
