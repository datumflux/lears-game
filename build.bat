@echo off
setlocal enabledelayedexpansion

echo ========================================
echo   LEARS Game Server - Windows Build
echo ========================================
echo.

REM Java 버전 확인
echo Checking Java version...
java -version 2>&1 | findstr /i "version" >nul
if errorlevel 1 (
    echo ERROR: Java is not installed or not in PATH
    echo Please install Java 11 or higher
    pause
    exit /b 1
)

REM Maven 확인
echo Checking Maven...
mvn -version >nul 2>&1
if errorlevel 1 (
    echo WARNING: Maven not found. Using javac instead...
    goto :compile_javac
)

REM Maven으로 빌드
echo.
echo Building with Maven...
call mvn clean package -DskipTests
if errorlevel 1 (
    echo ERROR: Maven build failed
    pause
    exit /b 1
)

echo.
echo Build successful!
echo Output: target\lears-game.jar
echo.
goto :end

:compile_javac
REM Maven 없이 javac로 직접 컴파일
echo.
echo Compiling with javac...

REM 출력 디렉토리 생성
if not exist "bin" mkdir bin
if not exist "dist" mkdir dist

REM 소스 파일 목록 생성
dir /s /b src\*.java > sources.txt

REM 컴파일
javac -d bin -encoding UTF-8 @sources.txt
if errorlevel 1 (
    echo ERROR: Compilation failed
    del sources.txt
    pause
    exit /b 1
)

REM JAR 생성
echo Creating JAR...
cd bin
jar cvfe ..\dist\lears-game.jar server.GameServer .
cd ..

REM 정리
del sources.txt

echo.
echo Build successful!
echo Output: dist\lears-game.jar
echo.

:end
echo Press any key to exit...
pause >nul