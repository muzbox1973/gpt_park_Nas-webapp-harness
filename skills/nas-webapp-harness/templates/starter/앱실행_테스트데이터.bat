@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Demo Server

set PORT=8780
set EXTRA=--data demo_data
echo ===============================================
echo   테스트용 - 가상 데이터 (demo_data 폴더, 운영 data 와 분리)
echo ===============================================
echo  (NAS 운영 시에는 이 파일이 필요 없습니다)
echo.
where python >nul 2>nul
if not %errorlevel%==0 (
  echo [에러] Python 3.8 이상이 필요합니다. https://www.python.org/downloads/
  echo        설치 시 "Add Python to PATH" 반드시 체크
  pause
  goto :end
)
if not exist "api\_admin.php" (
  echo [준비] 관리자 비밀번호가 없습니다. 지금 설정합니다.
  python set_admin_password.py
  echo.
)
if not exist "demo_data\config.json" (
  echo [준비] 가상 데이터 생성 중...
  python make_demo_data.py
  echo.
)
netstat -ano | findstr ":%PORT% " | findstr "LISTENING" >nul
if %errorlevel%==0 (
  echo [알림] 포트 %PORT% 이미 사용 중 - 기존 서버에 연결합니다.
  goto :openbrowser
)
echo [OK] 서버 시작 - http://localhost:%PORT%/
echo      다른 PC 에서도 접속하려면: python dev_server.py %PORT% --lan %EXTRA%
start "Dev Server %PORT%" /MIN cmd /c "python dev_server.py %PORT% %EXTRA%"
set /a tries=0
:waitloop
timeout /t 1 /nobreak >nul
netstat -ano | findstr ":%PORT% " | findstr "LISTENING" >nul
if %errorlevel%==0 goto :openbrowser
set /a tries+=1
if %tries% geq 10 goto :openbrowser
goto :waitloop
:openbrowser
start "" "http://localhost:%PORT%/"
timeout /t 3 /nobreak >nul
:end
