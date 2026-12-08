param(
    [ValidateSet("r59434", "m2m01")]
    [string]$Strategy = "r59434"
)

$ErrorActionPreference = "Stop"

function Convert-SecureStringToTemporaryText([Security.SecureString]$Value) {
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Value)
    try {
        [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
}

$apiKey = Read-Host "Alpaca API key ID (market data only)" -AsSecureString
$apiSecret = Read-Host "Alpaca API secret (market data only)" -AsSecureString
$env:APCA_API_KEY_ID = Convert-SecureStringToTemporaryText $apiKey
$env:APCA_API_SECRET_KEY = Convert-SecureStringToTemporaryText $apiSecret

try {
    python (Join-Path $PSScriptRoot "alpaca_iex_signal_bot.py") --strategy $Strategy
    $exitCode = $LASTEXITCODE
} finally {
    Remove-Item Env:APCA_API_KEY_ID -ErrorAction SilentlyContinue
    Remove-Item Env:APCA_API_SECRET_KEY -ErrorAction SilentlyContinue
    $apiKey.Dispose()
    $apiSecret.Dispose()
}

exit $exitCode
