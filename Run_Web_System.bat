@echo off
rem Double-click to start the PSM web system (Log Masuk, Daftar, dashboards).
rem Uses the same data\psm.db as the OCR tool. The OCR launcher is unchanged.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
streamlit run app.py --theme.base=light --theme.primaryColor=#142D4E --theme.backgroundColor=#F5F7FA --theme.secondaryBackgroundColor=#EEF4FB --theme.textColor=#1B2A3D
pause
