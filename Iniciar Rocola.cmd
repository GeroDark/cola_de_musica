@echo off
rem ============================================================
rem  Rocola de oficina - doble clic para arrancar
rem  - La primera vez instala lo necesario, incluso Python si falta.
rem  - Si los celulares todavia no pueden entrar, ofrece arreglarlo
rem    (firewall y red "Privada"); Windows pide permiso una sola vez.
rem  - Crea un acceso directo en el escritorio la primera vez.
rem  - Muestra el link para compartir, el link del host y el QR,
rem    y abre la pagina del host en su propia ventana.
rem  Para detenerla: cierra esta ventana o presiona Ctrl+C.
rem  No usar bloques if ( ... ) con texto: un ")" en un echo los rompe (D-031).
rem ============================================================
chcp 65001 >nul
title Rocola de oficina
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
set "AYUDANTE=powershell -NoProfile -ExecutionPolicy Bypass -File scripts\preparar_windows.ps1"

if exist "%PY%" goto :deps

echo.
echo   Preparando la rocola por primera vez. Esto tarda unos minutos...
echo.
rem Lo bajado de internet trae una marca que hace que Windows pregunte al abrir cada archivo.
powershell -NoProfile -Command "Get-ChildItem -LiteralPath . -Recurse -File | Unblock-File" >nul 2>nul

call :buscar_python
if defined BASEPY goto :crear_venv
echo   No se encontro Python 3.11 o superior: se instala solo, para este usuario...
where winget >nul 2>nul
if errorlevel 1 goto :sin_python
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
call :buscar_python
if not defined BASEPY goto :sin_python

:crear_venv
%BASEPY% -m venv .venv
if not exist "%PY%" goto :sin_python

:deps
rem Instala las dependencias solo si requirements.txt cambio desde la ultima vez.
fc /b requirements.txt .venv\requirements.instalado >nul 2>nul
if not errorlevel 1 goto :update_ytdlp
echo   Instalando dependencias...
"%PY%" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto :sin_deps
copy /y requirements.txt .venv\requirements.instalado >nul

:update_ytdlp
rem YouTube cambia seguido; mantener yt-dlp al dia evita que la busqueda deje de funcionar.
rem Si no hay internet, falla rapido y se sigue con la version instalada.
"%PY%" -m pip install --disable-pip-version-check -q -U yt-dlp --retries 0 --timeout 5 >nul 2>nul

:red
rem Puerto: el mismo que usara la rocola - variable PORT, si no PORT= en .env, si no 8000.
set "PUERTO=8000"
for /f "tokens=1,* delims==" %%a in ('findstr /b /i "PORT=" .env 2^>nul') do if not "%%b"=="" set "PUERTO=%%b"
if defined PORT set "PUERTO=%PORT%"
echo.
%AYUDANTE% -Accion revisar -Port %PUERTO%
if not errorlevel 1 goto :acceso
echo.
echo   Para que los celulares puedan entrar, Windows tiene que permitirlo. Es una sola vez.
choice /c SN /t 60 /d N /m "  Permitir ahora? Windows va a pedir permiso de administrador"
if errorlevel 2 goto :red_luego
%AYUDANTE% -Accion permitir -Port %PUERTO%
if errorlevel 3 goto :red_luego
if errorlevel 1 goto :red_error
echo   Listo: los celulares ya pueden entrar.
goto :acceso

:red_error
echo   [AVISO] No se pudo permitir la entrada. Mira "Problemas comunes" en el README.
goto :acceso

:red_luego
echo   Bien, se vuelve a preguntar la proxima vez. Mientras tanto solo funciona desde esta PC.

:acceso
if exist ".venv\acceso_directo.hecho" goto :start
%AYUDANTE% -Accion acceso >nul 2>nul
if not errorlevel 1 echo   Se creo el acceso directo "Rocola de oficina" en el escritorio.
type nul > ".venv\acceso_directo.hecho"

:start
"%PY%" run.py --abrir

echo.
echo   La rocola se detuvo.
pause
exit /b

rem ------------------------------------------------------------ subrutinas y errores

:buscar_python
rem Deja en BASEPY un Python 3.11 o superior, o la deja vacia.
set "BASEPY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 goto :bp_python
set "BASEPY=py -3"
goto :eof
:bp_python
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 goto :bp_carpeta
set "BASEPY=python"
goto :eof
:bp_carpeta
rem Recien instalado con winget: todavia no esta en el PATH de esta ventana.
for %%v in (314 313 312 311) do if not defined BASEPY if exist "%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe" set BASEPY="%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe"
goto :eof

:sin_python
echo.
echo   [ERROR] No se pudo instalar Python automaticamente.
echo   Instala Python 3.11 o superior desde https://www.python.org/downloads/
echo   marcando la casilla "Add python.exe to PATH", y vuelve a abrir este archivo.
echo.
start "" https://www.python.org/downloads/
pause
exit /b 1

:sin_deps
echo.
echo   [ERROR] No se pudieron instalar las dependencias. Revisa la conexion a internet.
echo.
pause
exit /b 1
