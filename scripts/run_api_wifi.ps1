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
$apiDirectory = Join-Path $repoRoot 'apps\api'
$python = Join-Path $apiDirectory '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'No encontré el entorno Python de apps/api. Sigue apps/api/README.md para prepararlo.'
}

Write-Host "API para teléfono: http://$($localAddress):8000"
Write-Host 'Mantén esta ventana abierta mientras uses la app.'
Set-Location $apiDirectory
& $python -m uvicorn uniselecciones_api.main:app --app-dir src --host 0.0.0.0 --port 8000 --reload
