# Inventory of local Hyper-V VMs with state, CPU and memory.
Get-VM | Select-Object Name, State, CPUUsage,
    @{n="AssignedMemoryGB"; e={[math]::Round($_.MemoryAssigned / 1GB, 2)}},
    @{n="Uptime"; e={$_.Uptime}} |
    Sort-Object Name | Format-Table -AutoSize
