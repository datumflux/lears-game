@echo off
setlocal

echo ========================================
echo   LEARS Load Test Client
echo ========================================
echo.

REM 설정
set CLIENTS=100
set HOST=localhost
set PORT=8080
set LOG_FILE=./logs/client_test.log
set DURATION_SECONDS=120

REM 명령줄 인수 처리
if not "%1"=="" set CLIENTS=%1
if not "%2"=="" set HOST=%2
if not "%3"=="" set PORT=%3
if not "%4"=="" set LOG_FILE=%4
if not "%5"=="" set DURATION_SECONDS=%5

echo Configuration:
echo   Number of Clients: %CLIENTS%
echo   Server: %HOST%:%PORT%
echo   Duration: %DURATION_SECONDS% seconds
echo.

REM JAR 파일 확인
if exist "target\lears-game.jar" (
    set JAR_FILE=target\lears-game.jar
) else if exist "dist\lears-game.jar" (
    set JAR_FILE=dist\lears-game.jar
) else (
    echo ERROR: JAR file not found!
    echo Please run build.bat first.
    pause
    exit /b 1
)

echo Starting load test...
echo WARNING: This will create %CLIENTS% simulated clients
echo Press Ctrl+C to stop
echo.
pause

REM 부하 테스트 실행
java -Xmx1G ^
     -Dfile.encoding=UTF-8 ^
     -cp %JAR_FILE% test.EnhancedLoadTestClient %CLIENTS% %HOST% %PORT% BURST %LOG_FILE% %DURATION_SECONDS%

echo.
echo Load test completed
pause