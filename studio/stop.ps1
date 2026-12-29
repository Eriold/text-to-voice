param(
    [string]$Distro = 'Ubuntu-22.04',
    [string]$PythonWsl = ''
)
$ErrorActionPreference = 'Stop'
$linuxHome = (& wsl -d $Distro --exec sh -lc 'printf %s "$HOME"').Trim()
if ($LASTEXITCODE -ne 0 -or -not $linuxHome) { throw 'No se pudo resolver HOME en WSL.' }
if (-not $PythonWsl) { $PythonWsl = "$linuxHome/workspace/fish-speech/.venv/bin/python" }
$repoRoot = Split-Path -Parent $PSScriptRoot
$linuxRoot = (& wsl -d $Distro --exec wslpath -a $repoRoot).Trim()
if ($LASTEXITCODE -ne 0) { throw 'No se pudo resolver la ruta WSL del repositorio.' }
& wsl -d $Distro --cd $linuxRoot --exec $PythonWsl -B -m studio.stop
exit $LASTEXITCODE
