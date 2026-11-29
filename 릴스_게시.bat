@echo off
chcp 65001 >nul
title 인스타 릴스 확인 후 게시
cd /d "%~dp0"
set VOL=%1
if "%VOL%"=="" for /f %%v in ('python -m src.reels next') do set VOL=%%v
if "%VOL%"=="" (
  echo 게시할 릴스가 없습니다. 영상은 매일 20:00 카드 업로드 뒤에 자동으로 만들어집니다.
  pause
  exit /b
)
set D=reels\vol-0%VOL%
if %VOL% GEQ 10 set D=reels\vol-%VOL%
echo.
echo Vol.%VOL% 릴스 미리보기를 엽니다: %D%\reel.mp4
start "" "%D%\reel.mp4"
echo.
echo ---- 캡션 ----
type "%D%\caption.txt"
echo -------------
echo.
choice /c YN /m "이 릴스를 인스타그램에 올릴까요"
if errorlevel 2 (
  echo 올리지 않았습니다. 다시 만들려면: python -m src.reels make %VOL%
  pause
  exit /b
)
python -m src.reels post %VOL%
echo.
pause
