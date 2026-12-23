@echo off
rem Double-click to start the standalone OCR tool (after the one-time setup in README.md).
cd /d "%~dp0"
call .venv\Scripts\activate.bat
streamlit run ocr_tool\app.py
pause
