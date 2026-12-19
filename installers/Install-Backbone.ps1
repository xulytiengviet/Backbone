# Install a verified BBMOD2 model and native system library once per user.
# Run from the extracted, checksum-verified Windows native release archive.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$ModelPath,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ExpectedSha256,
    [string]$StoreRoot
)
$ErrorActionPreference = 'Stop'
if (!$StoreRoot) {
    if ($env:BACKBONE_HOME) { $StoreRoot = $env:BACKBONE_HOME }
    else { $StoreRoot = Join-Path $env:LOCALAPPDATA 'CVNSS4.0\Backbone' }
}
$StoreRoot = [IO.Path]::GetFullPath($StoreRoot)
$source = (Resolve-Path -LiteralPath $ModelPath).Path
$expected = $ExpectedSha256.ToLowerInvariant()
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $source).Hash.ToLowerInvariant() -ne $expected) {
    throw 'Model SHA-256 differs from the trusted release SHA256SUMS.txt.'
}
$bin = Join-Path $PSScriptRoot 'bin'
$dll = Join-Path $bin 'backbone.dll'
$inspect = Join-Path $bin 'bbinspect.exe'
if (!(Test-Path -LiteralPath $dll -PathType Leaf) -or !(Test-Path -LiteralPath $inspect -PathType Leaf)) {
    throw 'Extract the complete Windows native release archive first.'
}
& $inspect $source | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Native BBMOD2 verification failed.' }
$nativeHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $dll).Hash.ToLowerInvariant()
$runtimeDir = Join-Path $StoreRoot ('system\abi2\' + $nativeHash)
$modelDir = Join-Path $StoreRoot 'model-packs'
New-Item -ItemType Directory -Force -Path $runtimeDir,$modelDir | Out-Null
function Copy-Verified([string]$From,[string]$To,[string]$Hash) {
    if (Test-Path -LiteralPath $To -PathType Leaf) {
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $To).Hash.ToLowerInvariant() -eq $Hash) { return }
        throw "Existing content-addressed file is invalid: $To"
    }
    $temporary = $To + '.tmp.' + [Guid]::NewGuid().ToString('N')
    try {
        Copy-Item -LiteralPath $From -Destination $temporary
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $temporary).Hash.ToLowerInvariant() -ne $Hash) {
            throw 'Copy checksum mismatch.'
        }
        [IO.File]::Move($temporary,$To)
    } finally {
        if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -Force }
    }
}
$model = Join-Path $modelDir ($expected + '.bbm')
$library = Join-Path $runtimeDir 'backbone.dll'
$installedInspect = Join-Path $runtimeDir 'bbinspect.exe'
Copy-Verified $source $model $expected
Copy-Verified $dll $library $nativeHash
Copy-Verified $inspect $installedInspect ((Get-FileHash -Algorithm SHA256 -LiteralPath $inspect).Hash.ToLowerInvariant())
$config = [ordered]@{
    schema = 'backbone-system/2'
    abi = 131072
    library = $library
    library_sha256 = $nativeHash
    model = $model
    model_sha256 = $expected
    scope = 'native tensor runtime; not full speech inference'
}
$dest = Join-Path $StoreRoot 'runtime.json'
$tmp = $dest + '.tmp.' + [Guid]::NewGuid().ToString('N')
try {
    $config | ConvertTo-Json | Set-Content -LiteralPath $tmp -Encoding UTF8
    if (Test-Path -LiteralPath $dest) {
        $backup = $dest + '.bak.' + [Guid]::NewGuid().ToString('N')
        try { [IO.File]::Replace($tmp,$dest,$backup) }
        finally { if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Force } }
    }
    else { [IO.File]::Move($tmp,$dest) }
} finally {
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
}
Write-Output "Installed and verified: $dest"
Write-Output "No global PATH changes, no administrator rights, no network requests."
