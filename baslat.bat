@echo off
REM Basvuru Masasi: cift tikla, tarayicida acilir. Kapatmak icin bu pencereyi kapat.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Kurulum bulunamadi. README.md icindeki Kurulum adimlarini uygula.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m basvuru_masasi
pause
