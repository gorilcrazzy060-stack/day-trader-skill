@echo off
chcp 65001 >nul
echo Uygulama (BASLAT-WINDOWS.bat) acik olmali. Ilk kurulum icin: pip install playwright edge-tts ^&^& playwright install chromium ve ffmpeg gerekir.
set /p U=Kullanici adi: 
set /p P=Parola: 
python "%~dp0video_cek.py" --user %U% --password %P% --kind day --out gunun-ozeti.mp4
pause
