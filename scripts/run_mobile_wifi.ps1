[CmdletBinding()]
param(
    [string]$DeviceId
)

$ErrorActionPreference = 'Stop'
$wifi = Get-NetIPConfiguration |
    Where-Object { $_.IPv4Address -and $_.IPv4DefaultGateway } |
    Sort-Object { if ($_.InterfaceAlias -match 'Wi-Fi|Wireless') { 0 } else { 1 } } |
    Select-Object -First 1

if (-not $wifi) {
    throw 'No encontré una conexión de red con IPv4 y puerta de enlace.'
}

$localAddress = $wifi.IPv4Address |
    Where-Object { $_.IPAddress -notlike '169.254.*' } |
    Select-Object -First 1 -ExpandProperty IPAddress
if (-not $localAddress) {
    throw 'No encontré una dirección IPv4 utilizable en la conexión Wi-Fi.'
}

$repoRoot = Split-Path -Parent $PSScriptRoot
$mobileDirectory = Join-Path $repoRoot 'apps\mobile'
$apiBase = "http://${localAddress}:8000"
Write-Host "Flutter usará la API en $apiBase"
Write-Host 'El teléfono y esta computadora deben estar en la misma red Wi-Fi.'

Set-Location $mobileDirectory
$flutterArguments = @('run', "--dart-define=API_BASE_URL=$apiBase")
if ($DeviceId) {
    $flutterArguments += @('-d', $DeviceId)
}
& flutter @flutterArguments
