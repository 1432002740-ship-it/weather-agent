@echo off
title Set API Key
cd /d "%~dp0"

if not exist ".env" copy ".env.example" ".env" >nul

echo.
echo   Paste your API Key (starts with sk-), then press Enter.
echo   Right-click in this window to paste on Windows 10/11.
echo.
set /p KEY=Key: 

if "%KEY%"=="" (
    echo.
    echo   Nothing entered, nothing changed.
    pause
    exit /b
)

.venv\Scripts\python.exe -c "import pathlib,re,sys;p=pathlib.Path('.env');t=p.read_text(encoding='utf-8');k=sys.argv[1].strip();t=re.sub(r'(?m)^LLM_API_KEY=.*$','LLM_API_KEY='+k,t);p.write_text(t,encoding='utf-8');print('   Saved. Now double-click start.bat')" "%KEY%"

echo.
pause
