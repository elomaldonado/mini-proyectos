@echo off
rem Abre Toma como una app (ventana propia, sin barras del navegador)
powershell -NoProfile -WindowStyle Hidden -Command "$u=([uri]'%~dp0Toma.html').AbsoluteUri; try { Start-Process msedge -ArgumentList ('--app='+$u) -ErrorAction Stop } catch { Start-Process chrome -ArgumentList ('--app='+$u) }"
