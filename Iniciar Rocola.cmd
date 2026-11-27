@echo off
rem ============================================================
rem  Rocola de oficina - doble clic para arrancar
rem  - La primera vez crea el entorno e instala lo necesario.
rem  - Muestra el link para compartir, el link del host y el QR.
rem  - Abre la pagina del host en el navegador.
rem  Para detenerla: cierra esta ventana o presiona Ctrl+C.
rem ============================================================
chcp 65001 >nul
title Rocola de oficina
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"

if exist "%PY%" goto :deps

echo.
echo   Preparando la rocola por primera vez. Esto tarda un minuto...
echo.
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m venv .venv
) else (
    python -m venv .venv
)
if not exist "%PY%" (
    echo.
    echo   [ERROR] No se encontro Python.
    echo   Instala Python 3.11 o superior desde https://www.python.org/downloads/
    echo   y marca la casilla "Add python.exe to PATH" durante la instalacion.
    echo.
    pause
    exit /b 1
)

:deps
rem Instala las dependencias solo si requirements.txt cambio desde la ultima vez.
fc /b requirements.txt .venv\requirements.instalado >nul 2>nul
if %errorlevel%==0 goto :update_ytdlp
echo   Instalando dependencias...
"%PY%" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
    echo.
    echo   [ERROR] No se pudieron instalar las dependencias. Revisa la conexion a internet.
    echo.
    pause
    exit /b 1
)
copy /y requirements.txt .venv\requirements.instalado >nul

:update_ytdlp
rem YouTube cambia seguido; mantener yt-dlp al dia evita que la busqueda deje de funcionar.
rem Si no hay internet, falla rapido y se sigue con la version instalada.
"%PY%" -m pip install --disable-pip-version-check -q -U yt-dlp --retries 0 --timeout 5 >nul 2>nul

:run
rem Si falta la regla del firewall, los celulares no pueden entrar: se avisa (no se cambia nada).
set "PORT=8000"
for /f "tokens=1,* delims==" %%a in ('findstr /b /i "PORT=" .env 2^>nul') do if not "%%b"=="" set "PORT=%%b"
netsh advfirewall firewall show rule name="Rocola %PORT%" >nul 2>nul
if not errorlevel 1 goto :start
echo.
echo   [AVISO] El firewall de Windows todavia no deja entrar a los celulares.
echo   Haz doble clic una vez en "Permitir en el firewall.cmd" - pide permiso de administrador.

:start
"%PY%" run.py --abrir

echo.
echo   La rocola se detuvo.
pause
