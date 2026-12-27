@echo off
chcp 65001 >nul
setlocal
set PYTHONUTF8=1
cd /d "%~dp0"

echo ========================================
echo   哲學概念庫同步、健檢、網頁與共用卡目編譯
echo ========================================
python scripts\sync_and_build.py %*
set EXIT_CODE=%ERRORLEVEL%

echo.
if %EXIT_CODE% NEQ 0 (
  echo [結束狀態] 代碼 %EXIT_CODE%（請檢視上方摘要或 lint_report.md）
) else (
  echo [完成] 管線執行結束。
)

echo %* | findstr /i /c:"--no-prompt" >nul
if errorlevel 1 pause
exit /b %EXIT_CODE%
