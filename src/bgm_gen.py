"""저작권 걱정 없는 배경음악을 직접 합성해 reels/bgm/ 에 저장합니다.

    python -m src.bgm_gen        # reels/bgm/bright_loop.wav, calm_loop.wav 생성

릴스를 만들 때 reels/bgm/ 의 파일 중 하나를 무작위로 골라 깝니다.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parent.parent / "reels" / "bgm"

NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def hz(name: str, octave: int) -> float:
    return 440.0 * 2 ** ((NOTE[name] + 12 * (octave + 1) - 69) / 12)


def env(n: int, a: float, r: float) -> np.ndarray:
    e = np.ones(n, dtype=np.float32)
    na, nr = int(a * SR), int(r * SR)
    e[:na] = np.linspace(0, 1, na)
    e[-nr:] *= np.linspace(1, 0, nr)
    return e


def pad(freqs: list[float], sec: float) -> np.ndarray:
    t = np.arange(int(sec * SR)) / SR
    s = sum(np.sin(2 * np.pi * f * d * t) for f in freqs for d in (0.997, 1.0, 1.003))
    return (s / (3 * len(freqs))).astype(np.float32) * env(len(t), 0.4, 0.6)


def pluck(f: float, sec: float) -> np.ndarray:
    t = np.arange(int(sec * SR)) / SR
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * np.sin(6 * np.pi * f * t)
    return (s * np.exp(-t * 5.5)).astype(np.float32) * env(len(t), 0.004, 0.05)


def kick(sec: float = 0.35) -> np.ndarray:
    t = np.arange(int(sec * SR)) / SR
    f = 110 * np.exp(-t * 18) + 45
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)).astype(np.float32)


def hat(sec: float = 0.06, seed: int = 0) -> np.ndarray:
    n = np.random.default_rng(seed).standard_normal(int(sec * SR)).astype(np.float32)
    n = np.diff(n, prepend=0)          # 고음만 남김
    return n * np.exp(-np.arange(len(n)) / SR * 60) * 0.5


def song(bpm: int, prog: list[tuple[str, str]], arp: list[int], bars: int, drums: bool) -> np.ndarray:
    beat = 60 / bpm
    bar = beat * 4
    out = np.zeros(int(bar * bars * SR) + SR, dtype=np.float32)

    def add(x: np.ndarray, at: float, g: float) -> None:
        s = int(at * SR)
        out[s:s + len(x)] += x[: len(out) - s] * g

    for b in range(bars):
        root, kind = prog[b % len(prog)]
        third = 3 if kind == "m" else 4
        base = hz(root, 3)
        chord = [base, base * 2 ** (third / 12), base * 2 ** (7 / 12)]
        t0 = b * bar
        add(pad(chord, bar + 0.5), t0, 0.22)
        add(pad([base / 2], bar), t0, 0.25)                         # 베이스
        tones = [base * 2, base * 2 * 2 ** (third / 12), base * 2 * 2 ** (7 / 12), base * 4]
        for i, k in enumerate(arp):                                  # 8분음표 아르페지오
            if k >= 0:
                add(pluck(tones[k], beat * 1.5), t0 + i * beat / 2, 0.16)
        if drums:
            for i in range(4):
                if i in (0, 2):
                    add(kick(), t0 + i * beat, 0.45)
                add(hat(seed=b * 8 + i), t0 + i * beat + beat / 2, 0.10)
    out = out[: int(bar * bars * SR)]
    out *= env(len(out), 0.8, 2.0)
    return out / (np.abs(out).max() or 1) * 0.85


def save(a: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((a * 32767).astype(np.int16).tobytes())
    print(f"{path} ({len(a) / SR:.1f}초)")


def main() -> None:
    # 밝은 곡: I-V-vi-IV (C G Am F), 100bpm, 가벼운 드럼
    save(song(100, [("C", ""), ("G", ""), ("A", "m"), ("F", "")], [0, 1, 2, 3, 2, 1, 0, 2], 16, True),
         OUT / "bright_loop.wav")
    # 잔잔한 곡: vi-IV-I-V (Am F C G), 84bpm, 드럼 없음
    save(song(84, [("A", "m"), ("F", ""), ("C", ""), ("G", "")], [0, -1, 2, 1, 3, -1, 2, 1], 12, False),
         OUT / "calm_loop.wav")


if __name__ == "__main__":
    main()
