@echo off
rem Roda a simulacao de casos pelo codigo-fonte (sem ReceitanetBX).
cd /d "%~dp0"
where py >nul 2>nul && (py -3 -m simulacao.casos) || (python -m simulacao.casos)
pause
