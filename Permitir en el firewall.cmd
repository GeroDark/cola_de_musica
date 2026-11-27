@echo off
rem ============================================================
rem  Rocola de oficina - permitir la entrada en el firewall (una sola vez)
rem  Crea la regla "Rocola <puerto>" para que los celulares de la red
rem  puedan entrar. Solo para redes con perfil "Privada".
rem  Pide permiso de administrador.
rem ============================================================
chcp 65001 >nul
title Rocola - firewall
cd /d "%~dp0"

rem Puerto: 8000, o el que diga PORT= en .env
set "PORT=8000"
for /f "tokens=1,* delims==" %%a in ('findstr /b /i "PORT=" .env 2^>nul') do if not "%%b"=="" set "PORT=%%b"

rem Si no somos administrador, se vuelve a abrir este archivo pidiendo permiso.
net session >nul 2>&1
if %errorlevel%==0 goto :admin
echo   Windows va a pedir permiso de administrador...
set "SELF=%~f0"
powershell -NoProfile -Command "Start-Process -FilePath $env:SELF -Verb RunAs"
exit /b

:admin
echo.
echo   Creando la regla "Rocola %PORT%" - entrada TCP %PORT%, solo redes privadas...
powershell -NoProfile -Command "Get-NetFirewallRule -DisplayName 'Rocola %PORT%' -ErrorAction SilentlyContinue | Remove-NetFirewallRule; New-NetFirewallRule -DisplayName 'Rocola %PORT%' -Direction Inbound -Protocol TCP -LocalPort %PORT% -Action Allow -Profile Private | Out-Null"
if errorlevel 1 goto :error
echo.
echo   Listo. Los celulares de la red ya pueden entrar a la rocola.
echo   Recuerda: la red WiFi o Ethernet de esta PC tiene que estar como "Privada".
echo.
pause
exit /b 0

:error
echo.
echo   [ERROR] No se pudo crear la regla. Prueba con el comando del README.
echo.
pause
exit /b 1
