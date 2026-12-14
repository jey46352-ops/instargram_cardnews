@echo off
chcp 65001 >nul
title 인스타그램 릴스 (점심)
cd /d "%~dp0"
git pull -q
echo 안 올린 릴스 중 가장 오래된 1개를 게시합니다.
python -m src.reels daily
echo.
echo 끝났습니다. 이 창은 1분 뒤 닫힙니다.
timeout /t 60 >nul
