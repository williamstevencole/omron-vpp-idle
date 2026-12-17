# Arma el instalador de V+ IDLE: dist\VPlusIDLE-Setup-<versión>.exe
#
#   .\empaquetado\construir.ps1             # pruebas, ejecutable e instalador
#   .\empaquetado\construir.ps1 -SinPruebas
#
# Necesita el .venv con el proyecto instalado (pip install -e ".[ace,dev,empaquetado]")
# e Inno Setup 6 (ISCC.exe). Lo mismo corre en GitHub Actions al publicar un tag v*.
param([switch]$SinPruebas)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

$python = Join-Path $raiz ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }   # en CI no hay .venv

$version = & $python -c "import tomllib; print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"
Write-Host "V+ IDLE $version" -ForegroundColor Cyan

if (-not $SinPruebas) {
    Write-Host "`n1/3 Pruebas" -ForegroundColor Cyan
    & $python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Las pruebas fallaron: no se arma el instalador." }
}

Write-Host "`n2/3 Ejecutable (PyInstaller)" -ForegroundColor Cyan
& $python -m PyInstaller empaquetado\vplus-idle.spec --noconfirm --distpath dist --workpath build\pyinstaller
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falló." }

Write-Host "`n3/3 Instalador (Inno Setup)" -ForegroundColor Cyan
$iscc = @(
    $env:ISCC,
    (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source,
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) {
    throw "No encontré Inno Setup 6 (ISCC.exe). Instálalo con: winget install JRSoftware.InnoSetup"
}
& $iscc "/DAppVersion=$version" empaquetado\instalador.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falló." }

$salida = Join-Path $raiz "dist\VPlusIDLE-Setup-$version.exe"
# La huella que /actualizar comprueba antes de instalar (formato de sha256sum)
$huella = (Get-FileHash -Algorithm SHA256 $salida).Hash.ToLower()
"$huella  VPlusIDLE-Setup-$version.exe" | Set-Content -Encoding ascii -NoNewline "$salida.sha256"
Write-Host "`nListo: $salida" -ForegroundColor Green
Write-Host "SHA-256: $huella" -ForegroundColor DarkGray
