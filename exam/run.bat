@echo off
setlocal

set "PORT=8000"

echo Your PC's IPv4 addresses (use the Wi-Fi one, usually 192.168.x.x):
ipconfig | findstr /R /C:"IPv4"

echo.
echo Starting server on port %PORT% ...
echo Open on other devices on the same Wi-Fi:  http://YOUR-IP:%PORT%/
echo Press Ctrl+C here to stop the server.
echo.

py -3 -m http.server %PORT% --directory "%~dp0." --bind 0.0.0.0

pause
