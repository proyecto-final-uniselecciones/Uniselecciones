[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$LocalAddress
)

$ErrorActionPreference = 'Stop'
$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Abre PowerShell como administrador para agregar la regla de Firewall.'
}

$ruleName = 'UniSeleccionesApiWiFi8000'
$pythonPath = (Resolve-Path (Join-Path $PSScriptRoot '..\apps\api\.venv\Scripts\python.exe')).Path
$existingRule = Get-NetFirewallRule -Name $ruleName -ErrorAction SilentlyContinue
if ($existingRule) {
    $existingRule | Remove-NetFirewallRule
}

New-NetFirewallRule `
    -Name $ruleName `
    -DisplayName 'UniSelecciones API por Wi-Fi (puerto 8000)' `
    -Direction Inbound `
    -Action Allow `
    -Protocol TCP `
    -LocalPort 8000 `
    -LocalAddress $LocalAddress `
    -RemoteAddress LocalSubnet `
    -Program $pythonPath `
    -Profile Public,Private `
    -EdgeTraversalPolicy Block | Out-Null

Write-Output "Regla local creada para TCP 8000 en $LocalAddress y solo desde la subred local."
