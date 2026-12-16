@echo off
rem Abre a interface direto do código-fonte (para quem tem Python + requirements).
rem Para distribuir sem instalar nada, use o build.bat e copie a pasta dist\ConfereSPED.
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw -3 gui.py) || (start "" pythonw gui.py)
