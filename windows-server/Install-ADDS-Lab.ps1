<#
Promote a LAB Windows Server to a domain controller for a new forest.
Run only on a disposable lab VM. Prompts for the DSRM password.
#>
param([string]$DomainName = "lab.local", [string]$NetBios = "LAB")
Install-WindowsFeature AD-Domain-Services -IncludeManagementTools
Install-ADDSForest -DomainName $DomainName -DomainNetbiosName $NetBios `
    -SafeModeAdministratorPassword (Read-Host -AsSecureString "DSRM password") `
    -InstallDns -Force
