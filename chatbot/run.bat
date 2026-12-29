@echo off
REM Launcher for the study notes chat app.
REM Checks the things that actually go wrong before handing off to Python.
setlocal
cd /d "%~dp0"

set "PY=venv\Scripts\python.exe"

if not exist "%PY%" goto no_venv
if not exist ".env" goto no_env

findstr /r /c:"^DEEPSEEK_API_KEY=..*" ".env" >nul
if errorlevel 1 goto no_key

if not exist "data\chroma_db\chroma.sqlite3" goto need_index

:launch
echo Starting the chat app...
"%PY%" chat_app.py
if errorlevel 1 goto crashed
exit /b 0


:need_index
echo.
echo The vector index has not been built yet.
echo Building it reads your notes and can take a minute or two.
echo This is a one-time step - afterwards the app starts immediately.
echo.
set /p BUILD="Build it now? (y/n): "
if /i not "%BUILD%"=="y" goto skipped_index
echo.
"%PY%" ingest.py
if errorlevel 2 goto no_notes
if errorlevel 1 goto ingest_failed
echo.
goto launch

:no_notes
echo.
echo The app will still open. It cannot answer from notes until you add some
echo and build the index with:
echo     venv\Scripts\python.exe ingest.py
echo.
pause
goto launch

:skipped_index
echo.
echo Cancelled. The app needs the index to answer questions.
echo Run this file again, or build it yourself with:
echo     venv\Scripts\python.exe ingest.py
echo.
pause
exit /b 1

:ingest_failed
echo.
echo Index build failed - see the error above. Not launching.
echo.
pause
exit /b 1

:no_venv
echo.
echo [error] Virtual environment not found at %PY%
echo.
echo Create it, then install the dependencies:
echo     py -3.11 -m venv venv
echo     venv\Scripts\python.exe -m pip install -r requirements.txt
echo.
pause
exit /b 1

:no_env
echo.
echo [error] .env not found.
echo.
echo Copy .env.example to .env and put your DeepSeek key in it:
echo     copy .env.example .env
echo.
pause
exit /b 1

:no_key
echo.
echo [error] DEEPSEEK_API_KEY is empty in .env
echo.
echo Get a key at platform.deepseek.com, then set this line in .env:
echo     DEEPSEEK_API_KEY=sk-...
echo.
pause
exit /b 1

:crashed
echo.
echo ============================================================
echo The app exited with an error. The traceback is above.
echo ============================================================
pause
exit /b 1
