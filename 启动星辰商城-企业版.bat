@echo off
chcp 936 >nul
setlocal
cd /d "%~dp0"

rem 解释器优先级：环境变量 PYTHON > 项目内 .venv > PATH 里的 python
set "PY=python"
if defined PYTHON set "PY=%PYTHON%"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

%PY% -c "import fastapi, sqlalchemy, pydantic_settings" 2>nul
if errorlevel 1 (
  echo [错误] 当前 Python 缺少依赖。
  echo        请先执行: pip install -r requirements.txt
  echo        或设置环境变量 PYTHON 指向你的虚拟环境解释器。
  pause
  exit /b 1
)

echo 星辰商城 . 企业版 启动中: http://127.0.0.1:8700
echo Swagger: http://127.0.0.1:8700/docs    （Ctrl+C 停止）
start "" http://127.0.0.1:8700
%PY% -m uvicorn app.main:app --host 127.0.0.1 --port 8700
pause