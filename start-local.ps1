param(
    [ValidateRange(1, 65535)][int]$Port = 8000,
    [string]$PhoneHost,
    [string]$PublicBaseUrl,
    [switch]$Demo
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    $pythonPath = Join-Path $PSScriptRoot '.review\venv\Scripts\python.exe'
}
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Create .venv and install requirements.txt first. See README.md.'
}
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.env'))) {
    & $pythonPath scripts/init_env.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if ($PhoneHost -and $PublicBaseUrl) {
    throw 'Use either -PhoneHost for LAN or -PublicBaseUrl for a deployed site.'
}
if ($Demo -and $PublicBaseUrl) {
    throw 'A deployed phone address requires the shared Supabase backend. Omit -Demo.'
}
if (-not $Demo -and -not $PhoneHost -and -not $PublicBaseUrl) {
    # 배포 후 .env에 저장한 공개 주소를 사용한다. 키 등 다른 설정은 출력하지 않는다.
    $qrSavedBaseUrl = & $pythonPath -c 'from dotenv import dotenv_values; print(dotenv_values(".env").get("PUBLIC_BASE_URL") or "")'
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    if ($env:PUBLIC_BASE_URL -like 'https://*') { $PublicBaseUrl = $env:PUBLIC_BASE_URL }
    elseif ($qrSavedBaseUrl -like 'https://*') { $PublicBaseUrl = $qrSavedBaseUrl }
}
$autoAddress = -not $PhoneHost -and -not $PublicBaseUrl
if ($PublicBaseUrl) {
    $qrPublicUri = $null
    if (-not [System.Uri]::TryCreate($PublicBaseUrl, [System.UriKind]::Absolute, [ref]$qrPublicUri) -or
        $qrPublicUri.Scheme -ne 'https' -or $qrPublicUri.UserInfo -or $qrPublicUri.Query -or $qrPublicUri.Fragment) {
        throw '-PublicBaseUrl must be the deployed HTTPS address, without credentials, query or fragment.'
    }
    $env:PUBLIC_BASE_URL = $PublicBaseUrl.TrimEnd('/')
} else {
if ($autoAddress) {
    $addresses = @(
        foreach ($adapter in [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()) {
            if ($adapter.OperationalStatus -ne 'Up') { continue }
            $properties = $adapter.GetIPProperties()
            $gateways = @($properties.GatewayAddresses | Where-Object {
                $_.Address.AddressFamily -eq 'InterNetwork' -and $_.Address.ToString() -ne '0.0.0.0'
            })
            if ($gateways.Count -eq 0) { continue }
            foreach ($unicast in $properties.UnicastAddresses) {
                if ($unicast.Address.AddressFamily -eq 'InterNetwork' -and
                    -not [System.Net.IPAddress]::IsLoopback($unicast.Address)) {
                    $unicast.Address.ToString()
                }
            }
        }
    ) | Select-Object -Unique
    if (@($addresses).Count -ne 1) {
        throw 'Select the computer Wi-Fi IPv4 address with -PhoneHost, for example -PhoneHost 192.168.0.10.'
    }
    $PhoneHost = @($addresses)[0]
}
$parsedAddress = $null
if (-not [System.Net.IPAddress]::TryParse($PhoneHost, [ref]$parsedAddress) -or
    $parsedAddress.AddressFamily -ne 'InterNetwork' -or
    [System.Net.IPAddress]::IsLoopback($parsedAddress) -or $PhoneHost -eq '0.0.0.0') {
    throw '-PhoneHost must be the computer LAN IPv4 address, not localhost or 0.0.0.0.'
}
$env:PUBLIC_BASE_URL = "http://${PhoneHost}:$Port"
}
$env:AUTO_LOCAL_ADDRESS = if ($autoAddress) { 'true' } else { 'false' }
$env:DEV_MODE = 'true'
$env:PYTHONDONTWRITEBYTECODE = '1'
if ($Demo) { $env:DATA_BACKEND = 'memory' }
else {
    $env:DATA_BACKEND = 'supabase'
    & $pythonPath scripts/check_supabase.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
Write-Host "PC admin: http://127.0.0.1:$Port/admin/"
Write-Host "PC QR:    http://127.0.0.1:$Port/admin/qr.html"
if ($PublicBaseUrl) { Write-Host "Phone:    $env:PUBLIC_BASE_URL (any internet connection)" }
else { Write-Host "Phone:    $env:PUBLIC_BASE_URL (same Wi-Fi/hotspot)" }
Write-Host 'Keep this terminal running. Stop with Ctrl+C.'
& $pythonPath -m uvicorn app.main:app --host 0.0.0.0 --port $Port --no-proxy-headers
exit $LASTEXITCODE
