@echo off
title AIDB-H Baslatici
echo ============================================================
echo   AIDB-H - Akilli Saglik Veritabani Yonetim Sistemi
echo ============================================================

echo [1/3] Java Orchestrator (Port 8089 + Embedded Redis + H2) baslatiliyor...
start "AIDB-H Orchestrator" powershell -NoExit -Command "$env:JAVA_HOME='C:\Program Files\Eclipse Adoptium\jdk-17.0.15.6-hotspot'; Set-Location 'C:\KADIR\AIDB-H-Project\aidb-orchestrator\aidb-orchestrator'; & 'C:\Program Files\netbeans-26-bin\netbeans\java\maven\bin\mvn.cmd' spring-boot:run"

echo [2/3] Python AIDB-H Intelligence Worker baslatiliyor (Redis hazir olunca otomatik baglanir)...
start "AIDB-H Python Worker" powershell -NoExit -Command "Set-Location 'C:\KADIR\AIDB-H-Project\aidb-intelligence\intelligence-service'; & 'C:\Users\kadir\.conda\envs\my_opus_env\python.exe' worker.py"

echo [3/3] Next.js Frontend (Port 3000) baslatiliyor...
start "AIDB-H Frontend" powershell -NoExit -Command "Set-Location 'C:\KADIR\AIDB-H-Project\aidb-frontend\frontend\frontend'; npm.cmd run dev"

timeout /t 8 /nobreak >nul
start http://localhost:3000
echo.
echo [HAZIR] Tarayici http://localhost:3000 adresinde aciliyor...
