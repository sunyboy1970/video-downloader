@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

REM 优先用系统 Python 3.10（yt_dlp 已内置在 vendor 目录，无外部依赖）
set "PYW="
for %%P in (
  "%LOCALAPPDATA%\Programs\Python\Python310\pythonw.exe"
  "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"
  "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
  "%ProgramFiles%\Python310\pythonw.exe"
) do (
  if exist %%P if not defined PYW set "PYW=%%~P"
)

if not defined PYW (
  for %%C in (pythonw.exe) do if not defined PYW set "PYW=%%~$PATH:C"
)

if not defined PYW (
  echo 找不到 pythonw.exe，请确认已安装 Python 3.10 或更高版本。
  pause
  exit /b 1
)

start "" "%PYW%" "downloader_gui.py"
