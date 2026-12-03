$ErrorActionPreference = "SilentlyContinue"
$Base = Join-Path $env:LOCALAPPDATA "Susurro"
Write-Host "Desinstalando Susurro..." -ForegroundColor Cyan
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like "*susurro.pyw*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 1
Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "Susurro"
Remove-Item (Join-Path ([Environment]::GetFolderPath("Desktop")) "Susurro.lnk") -Force
Remove-Item (Join-Path ([Environment]::GetFolderPath("Programs")) "Susurro.lnk") -Force
Remove-Item $Base -Recurse -Force
Write-Host "Listo, Susurro se eliminó de tu computadora." -ForegroundColor Green
Write-Host "(Python 3.12 se queda instalado; puedes quitarlo desde Configuración > Aplicaciones si quieres.)"
Read-Host "Presiona Enter para cerrar"
