"""카드뉴스 Vol을 9:16 릴스 영상(나레이션 포함)으로 만들고, 확인 후 인스타에 올립니다.

    python -m src.reels make           # 이미 피드에 올린 Vol 중 아직 릴스가 없는 가장 오래된 Vol로 영상 생성
    python -m src.reels make 14        # Vol.14 영상 생성 (다시 만들기)
    python -m src.reels post           # 만들어 두고 아직 안 올린 가장 오래된 릴스를 게시
    python -m src.reels post 14        # Vol.14 릴스 게시
    python -m src.reels status         # 만든 것 / 올린 것 목록

영상: reels/vol-NN/reel.mp4 (+ caption.txt, cover.jpg). git에는 안 올라갑니다.
배경음악: reels/bgm/ 에 mp3를 넣어 두면 작게 깔립니다 (없으면 나레이션만).
기록: %LOCALAPPDATA%\\cardnews_ig\\reels.json {"made": [...], "posted": [...]}
"""
from __future__ import annotations

import asyncio
import json
import random
import subprocess
import sys
import tempfile
import wave
from datetime import datetime
from pathlib import Path

import edge_tts
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from . import main as cn
from .web_upload import HOME, PROFILE, click_if_visible, log, open_post_dialog, paste_caption, rx, \
    wait_for_login

ROOT = cn.ROOT
OUT = ROOT / "reels"
BGM_DIR = OUT / "bgm"
RECORD = HOME / "reels.json"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

W, H, FPS = 1080, 1920, 30
SR = 44100
VOICE, RATE = "ko-KR-SunHiNeural", "+25%"
CARD_Y = 230            # 카드(1080x1350) 위쪽 위치. 아래쪽은 인스타 UI(캡션·버튼)가 덮으므로 위로 올림
FADE = 0.22             # 장면 전환 시간(초)
PAD = 0.3               # 나레이션 끝난 뒤 여유(초)
# 2026-12-14 사용자 결정: 나레이션 없이 올림. 소리는 reels/bgm/ 의 배경음악만(없으면 무음).
NARRATION = False
# 2026-12-14 사용자 결정: 피드를 빨리 따라잡도록 하루 2개. 다 따라잡으면 새 Vol이 하루 1개라 저절로 1개씩이 됨.
DAILY_REELS = 2
MIN_GAP_H = 3   # 같은 날 두 릴스 사이 최소 간격(시간). 12:30 작업과 20:00 작업이 하나씩 올림
COVER_SEC, CARD_SEC, END_SEC = 2.5, 3.2, 2.5   # 나레이션 없을 때 장면 길이(초)
ACCENT = {"여행": (255, 205, 40), "숙소": (247, 135, 178), "캠핑": (90, 200, 120)}


# ---------- 기록 ----------
def load_record() -> dict:
    try:
        r = json.loads(RECORD.read_text(encoding="utf-8"))
    except Exception:
        r = {}
    return {"made": r.get("made", []), "posted": r.get("posted", [])}


def save_record(r: dict) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    r = {k: sorted(set(v)) for k, v in r.items()}
    RECORD.write_text(json.dumps(r), encoding="utf-8")


def posts() -> dict[int, dict]:
    return {p["vol"]: p for p in json.loads(cn.linkpage.POSTS.read_text(encoding="utf-8"))}


# ---------- 나레이션 ----------
def script(p: dict, n_cards: int) -> list[str]:
    """카드 한 장당 나레이션 한 줄."""
    items = p.get("items", [])
    has_link = any(i.get("url") for i in items) and not p.get("adfree")
    lines = [f"{p['title']}. 끝까지 보고 저장해 두세요."]
    for k, it in enumerate(items, 1):
        lines.append(f"{k}번, {it['name']}. {it['tip']}.")
    outro = "제품 링크는 프로필 링크에 번호 순서대로 있어요. " if has_link else ""
    outro += f"매일 {p.get('category', '여행')} 꿀팁, 팔로우하고 받아 가세요."
    while len(lines) < n_cards:
        lines.append(outro)
    return lines[:n_cards]


def tts_wav(text: str, path: Path) -> np.ndarray:
    mp3 = path.with_suffix(".mp3")
    asyncio.run(edge_tts.Communicate(text, VOICE, rate=RATE).save(str(mp3)))
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(mp3), "-ac", "1", "-ar", str(SR), str(path)],
                   check=True)
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def load_bgm(seconds: float, tmp: Path) -> np.ndarray | None:
    files = sorted(BGM_DIR.glob("*.mp3")) + sorted(BGM_DIR.glob("*.m4a")) + sorted(BGM_DIR.glob("*.wav"))
    if not files:
        return None
    src = random.choice(files)
    out = tmp / "bgm.wav"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(src), "-t", f"{seconds:.2f}",
                    "-ac", "1", "-ar", str(SR), str(out)], check=True)
    with wave.open(str(out)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    log(f"배경음악: {src.name}")
    return a


# ---------- 화면 ----------
def background(card: Image.Image) -> Image.Image:
    bg = card.resize((int(card.width * H / card.height), H), Image.LANCZOS)
    left = (bg.width - W) // 2
    bg = bg.crop((left, 0, left + W, H)).filter(ImageFilter.GaussianBlur(40))
    return ImageEnhance.Brightness(bg).enhance(0.45)


def scene_frame(card: Image.Image, bg: Image.Image, t: float, dur: float) -> Image.Image:
    """천천히 확대되는 카드 + 흐린 배경. 시작할 때 살짝 위로 떠오름."""
    zoom = 1.0 + 0.045 * (t / dur)
    cw, ch = int(card.width * zoom), int(card.height * zoom)
    c = card.resize((cw, ch), Image.BILINEAR).crop(((cw - W) // 2, (ch - 1350) // 2, (cw - W) // 2 + W,
                                                    (ch - 1350) // 2 + 1350))
    rise = max(0.0, 1 - t / 0.35)
    y = CARD_Y + int(40 * rise * rise)
    f = bg.copy()
    f.paste(c, (0, y))
    return f


def progress(f: Image.Image, frac: float, color: tuple) -> None:
    d = ImageDraw.Draw(f)
    x0, x1, y = 60, W - 60, 150
    d.rounded_rectangle((x0, y, x1, y + 10), 5, fill=(95, 95, 95))
    d.rounded_rectangle((x0, y, x0 + max(10, int((x1 - x0) * frac)), y + 10), 5, fill=color)


def make(vol: int) -> Path:
    p = posts().get(vol)
    if not p:
        raise RuntimeError(f"posts.json에 Vol.{vol:02d}이 없습니다.")
    card_dir = ROOT / "docs" / "cards" / f"vol-{vol:02d}"
    files = sorted(card_dir.glob("*.jpg"))
    if not files:
        raise RuntimeError(f"Vol.{vol:02d} 카드 이미지가 없습니다.")
    cards = [Image.open(f).convert("RGB").resize((W, 1350), Image.LANCZOS) for f in files]
    lines = script(p, len(cards))
    out_dir = OUT / f"vol-{vol:02d}"
    out_dir.mkdir(parents=True, exist_ok=True)
    log(f"Vol.{vol:02d} 릴스 만들기 시작 (카드 {len(cards)}장)")

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        if NARRATION:
            voices = [tts_wav(t, tmp / f"v{i}.wav") for i, t in enumerate(lines)]
            durs = [max(len(v) / SR + PAD, 2.2) for v in voices]
            durs[0] += 0.3
        else:   # 나레이션 없음: 장마다 읽을 시간만큼 고정 길이
            voices = [np.zeros(0, dtype=np.float32) for _ in lines]
            durs = [CARD_SEC] * len(lines)
            durs[0], durs[-1] = COVER_SEC, END_SEC
        total = sum(durs)

        # 오디오: 장면 시작 0.15초 뒤부터 나레이션
        audio = np.zeros(int(total * SR) + SR, dtype=np.float32)
        start = 0.0
        for v, d in zip(voices, durs):
            s = int((start + 0.15) * SR)
            audio[s:s + len(v)] += v
            start += d
        bgm = load_bgm(total + 1, tmp)
        if bgm is not None:
            n = min(len(bgm), len(audio))
            env = np.ones(n, dtype=np.float32)
            fade = int(1.5 * SR)
            env[-fade:] = np.linspace(1, 0, fade)
            audio[:n] += bgm[:n] * (0.12 if NARRATION else 0.6) * env
        audio = audio[: int(total * SR)]
        peak = np.abs(audio).max() or 1
        audio = audio / max(peak, 1.0) * 0.95
        wav = tmp / "audio.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((audio * 32767).astype(np.int16).tobytes())

        # 영상 프레임을 ffmpeg로 바로 넘김
        mp4 = out_dir / "reel.mp4"
        proc = subprocess.Popen(
            [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "medium", "-crf", "20",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
             str(mp4)], stdin=subprocess.PIPE)
        color = ACCENT.get(p.get("category"), (247, 135, 178))
        bgs = [background(c) for c in cards]
        t0, n_frames = 0.0, int(total * FPS)
        bounds = np.cumsum([0] + durs)
        for fi in range(n_frames):
            t = fi / FPS
            k = min(int(np.searchsorted(bounds, t, side="right")) - 1, len(cards) - 1)
            lt = t - bounds[k]
            f = scene_frame(cards[k], bgs[k], lt, durs[k])
            if k > 0 and lt < FADE:      # 이전 장면에서 부드럽게 넘어옴
                prev = scene_frame(cards[k - 1], bgs[k - 1], durs[k - 1], durs[k - 1])
                f = Image.blend(prev, f, lt / FADE)
            progress(f, t / total, color)
            proc.stdin.write(f.tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg 인코딩 실패")

    (out_dir / "caption.txt").write_text(reel_caption(vol), encoding="utf-8")
    (out_dir / "script.txt").write_text("\n".join(lines), encoding="utf-8")
    cards[0].save(out_dir / "cover.jpg", quality=92)
    r = load_record()
    r["made"].append(vol)
    save_record(r)
    log(f"Vol.{vol:02d} 릴스 완성: {mp4} ({total:.1f}초)")
    return mp4


def next_to_make() -> int | None:
    r = load_record()
    done = set(r["made"]) | set(r["posted"])
    queue = [v for v in sorted(cn._published()) if v not in done]
    return queue[0] if queue else None


def next_to_post() -> int | None:
    r = load_record()
    queue = [v for v in sorted(r["made"]) if v not in r["posted"] and (OUT / f"vol-{v:02d}" / "reel.mp4").exists()]
    return queue[0] if queue else None


def reel_caption(vol: int) -> str:
    """카드 캡션을 바탕으로, 해시태그만 지금 규칙(5개)으로 맞춘 릴스 캡션."""
    cap = (ROOT / "docs" / "cards" / f"vol-{vol:02d}" / "caption.txt").read_text(encoding="utf-8")
    return cn.with_hashtags(cap, posts().get(vol, {}).get("category", ""))


# ---------- 게시 ----------
def post_reel(vol: int) -> None:
    from playwright.sync_api import sync_playwright

    d = OUT / f"vol-{vol:02d}"
    mp4 = d / "reel.mp4"
    cap = reel_caption(vol)          # 예전에 만든 릴스도 게시할 때 최신 해시태그로
    (d / "caption.txt").write_text(cap, encoding="utf-8")   # 릴스_게시.bat 미리보기와 맞춤
    if not mp4.exists():
        raise RuntimeError(f"영상이 없습니다: {mp4}")
    log(f"Vol.{vol:02d} 릴스 게시 시작")
    PROFILE.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        kw = dict(headless=False, viewport={"width": 1280, "height": 900}, locale="ko-KR",
                  args=["--disable-blink-features=AutomationControlled"])
        try:
            ctx = pw.chromium.launch_persistent_context(str(PROFILE), channel="chrome", **kw)
        except Exception:
            ctx = pw.chromium.launch_persistent_context(str(PROFILE), **kw)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            wait_for_login(page)
            open_post_dialog(page)
            page.locator('input[type="file"][multiple]').first.set_input_files([str(mp4)])
            log("영상 선택")
            # "동영상 게시물은 이제 릴스로 공유됩니다" 안내
            click_if_visible(page, rx("확인", "OK"), 8000)
            crop = page.locator('svg[aria-label="자르기 선택"], svg[aria-label="Select crop"]').first
            crop.wait_for(state="visible", timeout=120000)
            crop.click()
            page.wait_for_timeout(800)
            page.get_by_text(rx("원본", "Original", "9:16"), exact=True).first.click()
            page.wait_for_timeout(800)
            for step in ("자르기", "편집"):
                page.get_by_role("button", name=rx("다음", "Next")).first.click()
                log(f"{step} 단계 다음")
                page.wait_for_timeout(3000)
            paste_caption(page, cap)
            log("캡션 입력 완료, 공유합니다.")
            page.get_by_role("button", name=rx("공유하기", "Share")).first.click()
            page.get_by_text(
                __import__("re").compile("릴스가 공유되었습니다|게시물이 공유되었습니다|Your reel has been shared|"
                                         "Your post has been shared|공유되었습니다")).first.wait_for(timeout=600000)
            page.wait_for_timeout(2000)
        except Exception:
            shot = HOME / f"reel_error_{datetime.now():%Y%m%d_%H%M%S}.png"
            try:
                page.screenshot(path=str(shot))
                log(f"오류 화면 저장: {shot}")
            except Exception:
                pass
            raise
        finally:
            ctx.close()
    r = load_record()
    r["posted"].append(vol)
    save_record(r)
    log(f"Vol.{vol:02d} 릴스 게시 완료")


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else "status"
    vol = int(argv[1]) if len(argv) > 1 else None
    if cmd == "make":
        vol = vol or next_to_make()
        if vol is None:
            log("릴스로 만들 Vol이 없습니다 (피드에 올린 Vol은 모두 만들었음).")
            return
        make(vol)
    elif cmd == "post":
        vol = vol or next_to_post()
        if vol is None:
            log("게시할 릴스가 없습니다. 먼저 make 하세요.")
            return
        post_reel(vol)
    elif cmd == "daily":         # 12:30·20:00 작업용: 한 번에 1개, 하루 DAILY_REELS개까지, 앞 게시와 MIN_GAP_H시간 간격
        now = datetime.now()
        today = now.strftime("%Y-%m-%d")
        day_file = HOME / "reels_daily.txt"
        parts = day_file.read_text(encoding="utf-8").split() if day_file.exists() else []
        done = int(parts[1]) if len(parts) > 1 and parts[0] == today else (1 if parts[:1] == [today] else 0)
        last = datetime.fromisoformat(parts[2]) if len(parts) > 2 else None
        if done >= DAILY_REELS:
            log(f"오늘 릴스는 이미 {done}개 올렸습니다.")
            return
        if last and (now - last).total_seconds() < MIN_GAP_H * 3600:
            log(f"직전 릴스({last:%H:%M})와 {MIN_GAP_H}시간이 안 지나서 이번엔 건너뜁니다.")
            return
        vol = next_to_post()
        if vol is None:                              # 만들어 둔 릴스가 없으면 피드에 올린 Vol로 하나 만듦
            v = next_to_make()
            if v is None:
                log("게시할 릴스가 없습니다 (피드를 다 따라잡음).")
                return
            make(v)
            vol = next_to_post()
        post_reel(vol)
        day_file.write_text(f"{today} {done + 1} {datetime.now():%Y-%m-%dT%H:%M}", encoding="utf-8")
    elif cmd == "next":          # 배치 파일용: 다음에 올릴 Vol 번호만 출력
        v = next_to_post()
        print(v or "")
    else:
        r = load_record()
        print(f"만든 릴스: {r['made']}\n올린 릴스: {r['posted']}\n다음 게시 대상: {next_to_post()}")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as e:
        log(f"릴스 실패: {e!r}")
        sys.exit(1)
