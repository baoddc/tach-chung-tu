@echo off
rem Cong cu tach chung tu - Copyright (c) 2026 Mr.Storm and contributors - MIT License (xem LICENSE)
setlocal
rem khong dung "chcp 65001": lam hong nhap lieu. Duong dan co dau van chay vi cmd xu ly Unicode khi go/keo-tha.
set "PYTHONUTF8=1"
cd /d "%~dp0"
where python >nul 2>nul && (set "PY=python") || (set "PY=py")
%PY% -W ignore tach_pdf.py --hoi
pause
