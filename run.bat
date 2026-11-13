@echo off
rem Double-click to start OptionsLab in your browser.
cd /d "%~dp0"
python -m streamlit run app.py
pause
