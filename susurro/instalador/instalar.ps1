$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$AppName   = "Susurro"
$Base      = Join-Path $env:LOCALAPPDATA $AppName
$AppDir    = Join-Path $Base "app"
$VenvDir   = Join-Path $Base "venv"
$Source    = Join-Path (Split-Path -Parent $PSScriptRoot) "app"
$PyVersion = "3.12.10"
$PyUrl     = "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-amd64.exe"

function Paso($n, $texto) { Write-Host ""; Write-Host "[$n/7] $texto" -ForegroundColor Cyan }
function Falla($texto) {
    Write-Host ""
    Write-Host "ALGO SALIO MAL: $texto" -ForegroundColor Red
    Write-Host "Toma una captura de esta ventana y compártela con Claude."
    try { Stop-Transcript | Out-Null } catch {}
    Read-Host "Presiona Enter para cerrar"
    exit 1
}

New-Item -ItemType Directory -Force -Path $Base | Out-Null
try { Start-Transcript -Path (Join-Path $Base "instalacion.log") -Force | Out-Null } catch {}
Write-Host "=============================================" -ForegroundColor Green
Write-Host "   Instalando Susurro (dictado por voz)      " -ForegroundColor Green
Write-Host "=============================================" -ForegroundColor Green
Write-Host "Esto tarda entre 10 y 30 minutos la primera vez. No cierres esta ventana."

if (-not (Test-Path (Join-Path $Source "susurro.pyw"))) { Falla "No encuentro la carpeta 'app'. Descomprime todo el ZIP antes de instalar." }

# Cierra Susurro si ya estaba abierto (para poder actualizarlo).
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*susurro.pyw*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

# ---------------------------------------------------------------- Python
Paso 1 "Buscando Python 3.12..."
$Python = $null
$candidatos = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"),
    "C:\Program Files\Python312\python.exe"
)
foreach ($c in $candidatos) { if (Test-Path $c) { $Python = $c; break } }
if (-not $Python) {
    try { $p = & py -3.12 -c "import sys; print(sys.executable)" 2>$null; if ($LASTEXITCODE -eq 0 -and $p) { $Python = $p.Trim() } } catch {}
}
if (-not $Python) {
    Write-Host "No está instalado. Descargando Python $PyVersion (unos 25 MB)..."
    $tmp = Join-Path $env:TEMP "python-$PyVersion-amd64.exe"
    try { Invoke-WebRequest -Uri $PyUrl -OutFile $tmp -UseBasicParsing } catch { Falla "No pude descargar Python. ¿Tienes internet?" }
    Write-Host "Instalando Python (solo para tu usuario, sin pedir permisos)..."
    $proc = Start-Process -FilePath $tmp -ArgumentList "/quiet InstallAllUsers=0 PrependPath=0 Include_test=0 Include_doc=0 Include_launcher=0 Shortcuts=0" -Wait -PassThru
    if ($proc.ExitCode -ne 0) { Falla "El instalador de Python terminó con código $($proc.ExitCode)." }
    $Python = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
    if (-not (Test-Path $Python)) { Falla "Python se instaló pero no lo encuentro en $Python" }
}
Write-Host "Usando $Python"

# ---------------------------------------------------------------- Archivos
Paso 2 "Copiando Susurro a $Base ..."
New-Item -ItemType Directory -Force -Path $AppDir | Out-Null
Copy-Item -Path (Join-Path $Source "*") -Destination $AppDir -Recurse -Force

# ---------------------------------------------------------------- Dependencias
Paso 3 "Instalando las piezas que necesita (unos 200 MB)..."
if (-not (Test-Path (Join-Path $VenvDir "Scripts\python.exe"))) {
    & $Python -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { Falla "No pude crear el entorno de Python." }
}
$VPy  = Join-Path $VenvDir "Scripts\python.exe"
$VPyw = Join-Path $VenvDir "Scripts\pythonw.exe"
& $VPy -m pip install --upgrade pip --quiet --disable-pip-version-check
& $VPy -m pip install -r (Join-Path $AppDir "requirements.txt") --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { Falla "No pude instalar las dependencias." }

# ---------------------------------------------------------------- Modelo
Paso 4 "Descargando el modelo de voz Whisper (unos 500 MB, solo esta vez)..."
$Script = Join-Path $AppDir "susurro.pyw"
& $VPy $Script --descargar-modelo
if ($LASTEXITCODE -ne 0) { Falla "No pude descargar el modelo de voz." }
& $VPy $Script --crear-icono

# ---------------------------------------------------------------- Limpieza con IA
Paso 5 "Instalando la limpieza con IA (Ollama + modelo de 1 GB)..."
$OllamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
$LimpiezaOk = $true
try {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ((-not (Test-Path $OllamaExe)) -and $cmd) { $OllamaExe = $cmd.Source }
    if (-not (Test-Path $OllamaExe)) {
        # Intento 1: winget (viene con Windows 11).
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            Write-Host "Instalando Ollama con winget (puede tardar varios minutos)..."
            & winget install -e --id Ollama.Ollama --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
        }
    }
    if (-not (Test-Path $OllamaExe)) {
        # Intento 2: descarga directa.
        Write-Host "Descargando Ollama desde ollama.com (puede tardar varios minutos)..."
        $oTmp = Join-Path $env:TEMP "OllamaSetup.exe"
        & curl.exe -L --fail --retry 3 -o $oTmp "https://ollama.com/download/OllamaSetup.exe"
        if ($LASTEXITCODE -ne 0) { throw "no se pudo descargar Ollama" }
        Write-Host "Instalando Ollama..."
        Start-Process -FilePath $oTmp -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-" -Wait
    }
    if (-not (Test-Path $OllamaExe)) {
        $cmd = Get-Command ollama -ErrorAction SilentlyContinue
        if ($cmd) { $OllamaExe = $cmd.Source } else { throw "Ollama no quedó instalado" }
    }
    Write-Host "Ollama: $OllamaExe"
    # Espera a que Ollama esté encendido.
    $listo = $false
    for ($i = 0; $i -lt 30; $i++) {
        try { Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 2 | Out-Null; $listo = $true; break } catch {}
        if ($i -eq 2) { Start-Process -FilePath $OllamaExe -ArgumentList "serve" -WindowStyle Hidden }
        Start-Sleep -Seconds 2
    }
    if (-not $listo) { throw "Ollama no respondió" }
    Write-Host "Descargando el modelo de limpieza qwen2.5:1.5b..."
    & $OllamaExe pull qwen2.5:1.5b
    if ($LASTEXITCODE -ne 0) { throw "No se pudo descargar el modelo de limpieza" }
} catch {
    $LimpiezaOk = $false
    Write-Host "No pude instalar la limpieza con IA ($($_.Exception.Message))." -ForegroundColor Yellow
    Write-Host "Susurro funciona igual, solo pega el texto sin limpiar. Puedes volver a abrir INSTALAR.bat más tarde." -ForegroundColor Yellow
}

# ---------------------------------------------------------------- Accesos directos
Paso 6 "Creando accesos directos..."
$Ico = Join-Path $Base "susurro.ico"
$Shell = New-Object -ComObject WScript.Shell
$destinos = @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "Susurro.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "Susurro.lnk")
)
foreach ($lnkPath in $destinos) {
    $lnk = $Shell.CreateShortcut($lnkPath)
    $lnk.TargetPath = $VPyw
    $lnk.Arguments = "`"$Script`""
    $lnk.WorkingDirectory = $AppDir
    $lnk.Description = "Dictado por voz"
    if (Test-Path $Ico) { $lnk.IconLocation = $Ico }
    $lnk.Save()
}
# Abrir al encender Windows (se puede quitar desde el menú del ícono).
$run = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
Set-ItemProperty -Path $run -Name $AppName -Value "`"$VPyw`" `"$Script`""

# ---------------------------------------------------------------- Listo
Paso 7 "Abriendo Susurro..."
Start-Process -FilePath $VPyw -ArgumentList "`"$Script`"" -WorkingDirectory $AppDir

Write-Host ""
Write-Host "=============================================" -ForegroundColor Green
Write-Host " ¡Listo! Susurro está funcionando.           " -ForegroundColor Green
Write-Host "=============================================" -ForegroundColor Green
Write-Host "Busca el ícono del micrófono junto al reloj (puede estar dentro de la flechita ^)."
Write-Host "Para dictar: pon el cursor donde quieras escribir, MANTÉN presionada la tecla"
Write-Host "Ctrl DERECHA, habla, y suelta. El texto aparece solo."
if ($LimpiezaOk) { Write-Host "La limpieza con IA está activada (la puedes apagar con clic derecho en el ícono)." }
Write-Host ""
try { Stop-Transcript | Out-Null } catch {}
Read-Host "Presiona Enter para cerrar esta ventana"
