@echo off
rem Builds the skeleton into build_win\ (see build.sh). Needs Blender (BLENDER=path, else blender on PATH) and Python 3.
setlocal
set ROOT=%~dp0
if "%BLENDER%"=="" set BLENDER=blender
set OUT=%ROOT%build_win
set SKEL=%ROOT%code\skeleton\jodo_humanoid.json
if not exist "%OUT%" mkdir "%OUT%"
"%BLENDER%" --background --factory-startup --python-exit-code 1 --python "%ROOT%code\build_skeleton.py" -- "%SKEL%" "%OUT%" || exit /b 1
"%BLENDER%" --background --factory-startup --python-exit-code 1 --python "%ROOT%code\dump_bones.py" -- "%OUT%\jodo_humanoid.glb" "%OUT%\roundtrip.json" || exit /b 1
python -I "%ROOT%code\compare_bones.py" "%SKEL%" "%OUT%\roundtrip.json" || exit /b 1
set FP=%ROOT%code\skeleton\jodo_fp_arms.json
"%BLENDER%" --background --factory-startup --python-exit-code 1 --python "%ROOT%code\build_skeleton.py" -- "%FP%" "%OUT%" || exit /b 1
python -I "%ROOT%code\compare_gltf.py" --part "%OUT%\jodo_fp_arms.glb" "%OUT%\jodo_humanoid.glb" || exit /b 1
if not "%~1"=="" (
  "%BLENDER%" --background --factory-startup --python-exit-code 1 --python "%ROOT%code\dump_bones.py" -- "%~f1" "%OUT%\reference.json" || exit /b 1
  python -I "%ROOT%code\compare_bones.py" "%SKEL%" "%OUT%\reference.json" || exit /b 1
  python -I "%ROOT%code\compare_gltf.py" "%OUT%\jodo_humanoid.glb" "%~f1" || exit /b 1
  "%BLENDER%" --background --factory-startup --python-exit-code 1 --python "%ROOT%code\check_animation.py" -- "%OUT%\jodo_humanoid.glb" "%~f1" || exit /b 1
)
