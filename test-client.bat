@echo off
echo Quick Client Test
echo.

REM 클라이언트만 컴파일
if not exist "bin" mkdir bin

echo Compiling required files...
javac -d bin -encoding UTF-8 src\client\GameClient.java
if errorlevel 1 (
    echo Compilation failed!
    pause
    exit /b 1
)

echo.
echo Running client...
java -cp bin client.GameClient localhost 8080

pause