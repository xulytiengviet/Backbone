# Single entry point for the shared compatibility runtime. Python 3.12 x64 required.
param([switch]$Offline, [string]$Wheelhouse="", [switch]$AllowWebsite)
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$HomePath = if ($env:BACKBONE_HOME) { $env:BACKBONE_HOME } else { Join-Path $env:LOCALAPPDATA "CVNSS4.0/Backbone" }
$HomePath = [IO.Path]::GetFullPath($HomePath)
$Hash = "0f71eae8995a940f2ec7173d1ca94767d4a41c3dfda94b1e4a4b7fa3bef543fb"
$ModelDir = Join-Path $HomePath "model-packs"
$Model = Join-Path $ModelDir "$Hash.bbm"
$Venv = Join-Path $HomePath "voice-runtime/venv-py312"
$Python = Join-Path $Venv "Scripts/python.exe"
$Requirements = Join-Path $Root "sdk/web/requirements.txt"
$ReqHash = (Get-FileHash $Requirements -Algorithm SHA256).Hash.ToLowerInvariant()
$Marker = Join-Path $Venv "requirements.sha256"
function Check-Exit { if ($LASTEXITCODE -ne 0) { throw "Backbone command failed (exit $LASTEXITCODE)" } }
New-Item -ItemType Directory -Force -Path $ModelDir | Out-Null
# Reuse an installed verified Hybrid pack (the native installer may use a different filename).
if (-not (Test-Path $Model)) {
    $Existing = Get-ChildItem -LiteralPath $ModelDir -Filter "*.bbm" -File | Where-Object {
        $_.Length -eq 130600042 -and (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant() -eq $Hash
    } | Select-Object -First 1
    if ($Existing) { $Model = $Existing.FullName }
}
if (-not (Test-Path $Model)) {
    if ($Offline) { throw "Offline mode: verified Hybrid pack missing." }
    $Tmp = "$Model.$PID.partial"
    try {
        Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/xulytiengviet/Backbone/releases/download/standalone-v0.2.0-2/Backbone-Hybrid.bbm" -OutFile $Tmp
        if ((Get-FileHash $Tmp -Algorithm SHA256).Hash.ToLowerInvariant() -ne $Hash) { throw "Model checksum mismatch." }
        Move-Item -LiteralPath $Tmp -Destination $Model
    } finally { Remove-Item -LiteralPath $Tmp -ErrorAction SilentlyContinue }
}
if ((Get-FileHash $Model -Algorithm SHA256).Hash.ToLowerInvariant() -ne $Hash) { throw "Model checksum mismatch; do not overwrite the cached file." }
if (-not (Test-Path $Python)) {
    if (-not (Get-Command py.exe -ErrorAction SilentlyContinue)) { throw "Install Python 3.12 x64 with the Windows py launcher first." }
    & py.exe -3.12-64 -m venv $Venv
    Check-Exit
}
if (-not (Test-Path $Marker) -or (Get-Content $Marker -Raw).Trim() -ne $ReqHash) {
    $PipArgs = @("-m","pip","install","-r",$Requirements)
    if ($Offline) {
        if (-not $Wheelhouse) { throw "Offline first setup requires a prepared wheelhouse." }
        $PipArgs += @("--no-index","--find-links",$Wheelhouse)
    }
    & $Python @PipArgs
    Check-Exit
    Set-Content -LiteralPath $Marker -Value $ReqHash -Encoding ASCII
}
$ServeArgs = @((Join-Path $Root "sdk/web/serve.py"),"--home",$HomePath,"--model",$Model,"--sha256",$Hash)
if ($AllowWebsite) { $ServeArgs += @("--allow-origin","https://xulytiengviet.github.io") }
Write-Host "Backbone Runtime 1.0 RC. Open http://127.0.0.1:8765 once ready. Keep the private token secret."
& $Python @ServeArgs
Check-Exit
