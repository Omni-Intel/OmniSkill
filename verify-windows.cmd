@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "BOOT=skills\quanyu-eeg\scripts\python-windows.cmd"
set "RESULT=%TEMP%\omni-check-%RANDOM%-%RANDOM%.txt"
call "%BOOT%" check > "%RESULT%"
if "%errorlevel%"=="3" goto offer
if errorlevel 1 goto fail
goto ready
:offer
echo Simulation requires Python 3.9 or newer. Install Python 3.13.17 from python.org
echo in "%LOCALAPPDATA%\OmniSkill" for this user only? System PATH stays unchanged.
choice /C YN /N /M "Y = install and continue, N = cancel: "
if not "%errorlevel%"=="1" goto cancel
call "%BOOT%" install-confirmed || goto fail
call "%BOOT%" check > "%RESULT%" || goto fail
:ready
set /p "PY="<"%RESULT%"
del "%RESULT%"
"%PY%" -IB -X utf8 -c "import sys; assert sys.version_info >= (3,9)" || goto fail
"%PY%" -IB -X utf8 test_runtime.py || goto fail
"%PY%" -IB -X utf8 verify_skill.py || goto fail
set "OUTPUT=Omni-P0-%RANDOM%-%RANDOM%"
"%PY%" -IB -X utf8 skills\quanyu-eeg\scripts\brain runtime test %1 --out "%OUTPUT%" || goto fail
echo PASS - virtual session only. Open %OUTPUT%\index.html and %OUTPUT%\report.json
popd
pause
exit /b 0
:cancel
del "%RESULT%"
popd
exit /b 3
:fail
echo FAILED - check the error above. Requires Python 3.9+.
popd
pause
exit /b 1
