@echo off
setlocal

set "PROJECT_DIR=%~dp0"
set "DEPLOY_DIR=%PROJECT_DIR%deploy"
set "PORT=8000"

echo Copying latest exam_simulation.html into deploy folder...
copy /Y "%PROJECT_DIR%exam_simulation.html" "%DEPLOY_DIR%\index.html" >nul

echo.
echo Your PC's IPv4 addresses (use the Wi-Fi one, usually 192.168.x.x):
ipconfig | findstr /R /C:"IPv4"

echo.
echo Starting server on port %PORT% ...
echo Open on other devices on the same Wi-Fi:  http://YOUR-IP:%PORT%/
echo Press Ctrl+C here to stop the server.
echo.

py -3.11 -m http.server %PORT% --directory "%DEPLOY_DIR%" --bind 0.0.0.0

pause
