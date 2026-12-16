@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul || goto nopy
py -3 app\server.py --demo %*
goto end
:nopy
python app\server.py --demo %*
:end
pause
