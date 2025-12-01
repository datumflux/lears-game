@echo off
setlocal

echo ========================================
echo   LEARS Game Client - Starting
echo ========================================
echo.

REM 설정
set HOST=localhost
set PORT=8080

REM 명령줄 인수 처리
if not "%1"=="" set HOST=%1
if not "%2"=="" set PORT=%2

echo Configuration:
echo   Server: %HOST%:%PORT%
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

echo Starting client...
echo.

REM 클라이언트 실행
java -Xmx512M ^
     -Dfile.encoding=UTF-8 ^
     -cp %JAR_FILE% client.GameClient %HOST% %PORT%

if errorlevel 1 (
    echo.
    echo ERROR: Client terminated with error
    pause
    exit /b 1
)