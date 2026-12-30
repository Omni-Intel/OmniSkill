@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "PATH=%SystemRoot%\System32;%SystemRoot%\System32\WindowsPowerShell\v1.0"
set "OMNI_PYTHON="
set "CASE=%TEMP%\Omni QA %RANDOM%-%RANDOM%"
mkdir "%CASE%" || exit /b 1
set "LOCALAPPDATA=%CASE%"
set "USERPROFILE=%CASE%"
set "HOME=%CASE%"
set "BOOT=skills\omni-eeg\scripts\python-windows.cmd"
call "%BOOT%" check
if "%errorlevel%"=="0" goto reuse
if not "%errorlevel%"=="3" exit /b 1
if exist "%CASE%\OmniSkill" exit /b 1
echo PASS incompatible environment stopped without installation
exit /b 0
:reuse
call "%BOOT%" check > "%CASE%\path.txt" || goto fail
set /p "PY="<"%CASE%\path.txt"
"%PY%" -V || goto fail
"%PY%" -IB -X utf8 skills\omni-eeg\scripts\brain env plan --need demo || goto fail
"%PY%" -IB -X utf8 skills\omni-eeg\scripts\brain runtime test --out "%CASE%\demo" || goto fail
"%PY%" -IB -X utf8 test_cold.py --out "%CASE%\cold" || goto fail
echo PASS Python bootstrap, reuse, virtual data and cold start in "%CASE%"
popd
exit /b 0
:fail
echo FAIL in "%CASE%"
popd
exit /b 1
