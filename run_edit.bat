@echo off
rem The character editor in JodoGameEngine (see run_edit.sh). Extra arguments go to the engine.
rem The models come from build_linux\models (./build.sh --models, on Linux or WSL): build.bat does not build them.
rem   JODO_ENGINE=DIR  the engine's repo (default ..\JodoGameEngine)
rem   JODO_MODS=DIR    where the engine finds this repo's folder (default: the folder both repos are in)
setlocal
set ROOT=%~dp0
if "%JODO_ENGINE%"=="" set JODO_ENGINE=%ROOT%..\JodoGameEngine
if not exist "%JODO_ENGINE%\run.bat" (
  echo no JodoGameEngine at %JODO_ENGINE% ^(set JODO_ENGINE^) 1>&2
  exit /b 1
)
if "%JODO_MODS%"=="" for %%I in ("%ROOT%..") do set JODO_MODS=%%~fI
if not exist "%ROOT%build_linux\models\index.json" (
  echo no models yet: run ./build.sh --models on Linux or WSL first 1>&2
  exit /b 1
)
call "%JODO_ENGINE%\run.bat" fitting --edit %*
