@echo off
title ScholarFlow DBMS Server (Group 8)
echo Starting ScholarFlow DBMS locally...
python run_local.py
if errorlevel 1 (
    py run_local.py
)
pause
