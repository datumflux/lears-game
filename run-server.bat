@echo off
setlocal

echo ========================================
echo   LEARS Game Server - Starting
echo ========================================
echo.

REM 설정
set THREADS=48
set PORT=8080
set LEARNING_MODE=false
set MEMORY=2G

REM 명령줄 인수 처리
if not "%1"=="" set THREADS=%1
if not "%2"=="" set PORT=%2
if not "%3"=="" set LEARNING_MODE=%3

echo Configuration:
echo   Thread Pool Size: %THREADS%
echo   Port: %PORT%
echo   Max Memory: %MEMORY%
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

echo Starting server...
echo.

REM 서버 실행
java -Xmx%MEMORY% -Xms512M ^
     -XX:+UseG1GC ^
     -XX:MaxGCPauseMillis=200 ^
     -Dfile.encoding=UTF-8 ^
     -jar %JAR_FILE% %THREADS% %PORT% %LEARNING_MODE%

if errorlevel 1 (
    echo.
    echo ERROR: Server terminated with error
    pause
    exit /b 1
)