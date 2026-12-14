@echo off
rem Builds the skeleton, then opens it in Blender.
setlocal
call "%~dp0build.bat" %* || exit /b 1
if "%BLENDER%"=="" set BLENDER=blender
"%BLENDER%" "%~dp0build_win\jodo_humanoid.blend"
