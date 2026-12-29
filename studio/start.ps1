param(
    [string]$Distro = 'Ubuntu-22.04',
    [string]$PythonWsl = '',
    [string]$ModelDir = '',
    [int]$Port = 8090,
    [string]$ListenHost = '127.0.0.1',
    [switch]$Build,
    [switch]$NoEngine,
    [switch]$Background,
    [switch]$VerifyText,
    [switch]$SecureCookie
)
$ErrorActionPreference = 'Stop'
$linuxHome = (& wsl -d $Distro --exec sh -lc 'printf %s "$HOME"').Trim()
if ($LASTEXITCODE -ne 0 -or -not $linuxHome) { throw 'No se pudo resolver HOME en WSL.' }
if (-not $PythonWsl) { $PythonWsl = "$linuxHome/workspace/fish-speech/.venv/bin/python" }
if (-not $ModelDir) { $ModelDir = "$linuxHome/workspace/fish-speech/checkpoints/openaudio-s1-mini" }
$repoRoot = Split-Path -Parent $PSScriptRoot
if ($Build -or -not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'web/dist/index.html'))) {
    Push-Location (Join-Path $PSScriptRoot 'web')
    try {
        & pnpm install --frozen-lockfile
        if ($LASTEXITCODE -ne 0) { throw 'PNPM no pudo instalar las dependencias.' }
        & pnpm build
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo construir React.' }
    } finally { Pop-Location }
}
$linuxRoot = (& wsl -d $Distro --exec wslpath -a $repoRoot).Trim()
if ($LASTEXITCODE -ne 0) { throw 'No se pudo resolver la ruta WSL del repositorio.' }
$studioArgs = @('-B', '-m', 'studio.run', '--port', "$Port", '--host', $ListenHost)
if (-not $NoEngine) { $studioArgs += @('--start-engine', '--model-dir', $ModelDir) }
if ($SecureCookie) { $studioArgs += '--secure-cookie' }
if ($Background) { $studioArgs += '--background' }
if ($VerifyText) { $studioArgs += '--verify-text' }
& wsl -d $Distro --cd $linuxRoot --exec $PythonWsl @studioArgs
exit $LASTEXITCODE
