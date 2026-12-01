@echo off
rem Compila a ciclo_aro.dll (o ARO do MC no Windows) em %LOCALAPPDATA%\CicloAssist-build\aro.
rem Exige as Build Tools do Visual Studio 2022 (vcvars64).
setlocal
set AQUI=%~dp0
set SAIDA=%LOCALAPPDATA%\CicloAssist-build\aro
if not exist "%SAIDA%" mkdir "%SAIDA%"
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
py -3 "%AQUI%gerar_stubs.py" "%SAIDA%\aro_stubs_win.h" || exit /b 1
cl /nologo /LD /O2 /W3 /MT /I "%SAIDA%" "%AQUI%ciclo_aro.c" /Fo"%SAIDA%\\" /Fe"%SAIDA%\ciclo_aro.dll" /link /NOLOGO || exit /b 1
echo OK %SAIDA%\ciclo_aro.dll
