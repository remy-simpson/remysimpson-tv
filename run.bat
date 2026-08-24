@echo off
setlocal
cd /d "%~dp0"

echo [remysimpson TV] Verification de Python...

set "PYTHON_CMD="
where py >nul 2>nul
if not errorlevel 1 set "PYTHON_CMD=py -3"

if not defined PYTHON_CMD (
  where python >nul 2>nul
  if not errorlevel 1 set "PYTHON_CMD=python"
)

if not defined PYTHON_CMD goto :python_missing

%PYTHON_CMD% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
if errorlevel 1 goto :python_too_old

%PYTHON_CMD% -c "import sys; print('[OK] Python ' + sys.version.split()[0])"

if not exist ".venv\Scripts\python.exe" (
  echo [remysimpson TV] Creation de l'environnement virtuel...
  %PYTHON_CMD% -m venv .venv
  if errorlevel 1 goto :venv_error

  echo [remysimpson TV] Installation des dependances...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  if errorlevel 1 goto :install_error
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto :install_error
)

echo [remysimpson TV] Demarrage de la fenetre unique Chrome...
start "" /b ".venv\Scripts\pythonw.exe" -m app.browser_main
if errorlevel 1 goto :app_error
goto :end

:python_missing
echo [ERREUR] Python est introuvable.
echo Installe Python 3.12 ou plus recent depuis https://www.python.org/downloads/windows/
echo Pendant l'installation, coche "Add python.exe to PATH".
goto :failure

:python_too_old
echo [ERREUR] Python 3.12 minimum est requis.
%PYTHON_CMD% --version
echo Installe une version recente depuis https://www.python.org/downloads/windows/
goto :failure

:venv_error
echo [ERREUR] Impossible de creer l'environnement virtuel .venv.
goto :failure

:install_error
echo [ERREUR] Impossible d'installer les dependances.
goto :failure

:app_error
echo [ERREUR] L'application s'est arretee avec une erreur.
goto :failure

:failure
echo.
pause
exit /b 1

:end
endlocal
