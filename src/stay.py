"""숙소 1곳 소개 카드뉴스 6장 (아이랑 1박 2일 템플릿) + 본문 / 자동 대댓글 / 자동 DM 문구.

    python -m src.stay new haeundae       # stays/haeundae/ 에 입력 양식(stay.json) 만들기
    python -m src.stay render haeundae    # 카드 6장 + caption.txt / replies.txt / dm.txt 만들기
    python -m src.stay post haeundae      # (확인 후) 인스타에 카드 6장 게시 + 링크 페이지에 숙소 칸 추가
    python -m src.stay link haeundae      # 링크 페이지 숙소 칸만 다시 만들기 (요금 바뀌었을 때 등)

stays/<이름>/
    stay.json        입력: 숙소 정보, 카드 문구, 사진 파일 이름
    photos/          사진 (숙소에 허락받은 공식 사진이나 직접 찍은 사진만)
    out/             결과: 01~06.jpg, caption.txt, replies.txt, dm.txt

규칙 (render 할 때 자동 검사):
- 카드와 본문에 숙소 이름이 들어가면 멈춥니다 (DM에만 공개).
- [확인 필요] 같은 빈칸이 남아 있으면 경고합니다.
- affiliate=true 면 본문과 DM 맨 앞에 대가성 문구를 넣습니다.
stays/ 폴더는 git에 올라가지 않습니다 (사진 권리 보호). 양식 예시는 stays/_example/ 만 올라갑니다.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image

from . import images
from .render import DISCLOSURE, FIT_JS, FONT_CSS, FONT_STACK, _e

ROOT = Path(__file__).resolve().parent.parent
STAYS = ROOT / "stays"
EXAMPLE = STAYS / "_example"
W, H = 1080, 1350
ORANGE = "#FF7A1A"
NAVY = "#14213D"
TOTAL = 6

DEFAULT_DESC = {
    "kids": "어떤 시설인지는 DM으로 정리해 드려요",
    "price": "객실·조식 요금은 DM으로 정리해 드려요",
    "check": "프로필 링크에서 바로 볼 수 있어요",
}

CSS = f"""
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; width: {W}px; height: {H}px; }}
body {{ font-family: {FONT_STACK}; color: #fff; background: #222; letter-spacing: -0.03em; }}
.card {{ position: relative; width: {W}px; height: {H}px; overflow: hidden; }}
.bg {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
.nophoto {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
           background: repeating-linear-gradient(45deg, #2b2b2b 0 40px, #333 40px 80px); color: #999; font-size: 40px; }}
.count {{ position: absolute; top: 56px; right: 56px; padding: 10px 24px; border-radius: 999px;
          background: rgba(0,0,0,.45); font-size: 30px; font-weight: 600; }}
.shade {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0) 40%, rgba(0,0,0,.75) 100%); }}
.coverbox {{ position: absolute; left: 72px; right: 72px; bottom: 96px; }}
.label {{ display: inline-block; padding: 12px 28px; border-radius: 12px; background: {ORANGE};
          color: #fff; font-size: 36px; font-weight: 800; }}
.title {{ margin: 28px 0 0; font-size: 118px; font-weight: 900; line-height: 1.12; letter-spacing: -0.045em;
          text-shadow: 0 4px 24px rgba(0,0,0,.35); }}
.fitline {{ display: block; white-space: nowrap; }}
.box {{ position: absolute; left: 48px; right: 48px; bottom: 48px; padding: 40px 44px; border-radius: 28px;
        background: rgba(15,15,15,.58); backdrop-filter: blur(14px); }}
.box .small {{ font-size: 28px; font-weight: 800; color: {ORANGE}; letter-spacing: .02em; }}
.box h2 {{ margin: 14px 0 0; font-size: 64px; font-weight: 900; line-height: 1.2; }}
.box p {{ margin: 14px 0 0; font-size: 36px; font-weight: 500; color: #E6E6E6; line-height: 1.4; }}
.end {{ background: {NAVY}; display: flex; flex-direction: column; align-items: center; justify-content: center;
        text-align: center; padding: 0 80px; }}
.end h1 {{ margin: 0; font-size: 104px; font-weight: 900; line-height: 1.15; }}
.end .what {{ margin: 36px 0 0; font-size: 38px; font-weight: 600; color: #C9D3E8; }}
.end .big {{ margin: 72px 0 0; width: 100%; padding: 52px 40px; border-radius: 32px; background: #fff; color: {NAVY};
             font-size: 54px; font-weight: 800; line-height: 1.4; }}
.end .big b {{ color: {ORANGE}; font-weight: 900; }}
.end .link {{ margin: 64px 0 0; font-size: 36px; font-weight: 600; color: #fff; }}
.end .handle {{ margin: 16px 0 0; font-size: 34px; color: #9FB0D0; }}
"""

TEMPLATE = {
    "handle": "@shashasha_0708",
    "keyword": "[키워드, 예: 해운대]",
    "name": "[숙소명 - DM에만 들어감]",
    "region": "[지역]",
    "affiliate": True,
    "extra_disclosure": "",
    "cover": {"photo": "1.jpg", "label": "아이랑 1박 2일", "title1": "[제목 1줄, 예: 전 객실 바다뷰]",
              "title2": "[제목 2줄, 예: 10만원대 해운대 리조트]"},
    "view": {"photo": "2.jpg", "label": "VIEW", "title": "[전망·분위기 한 줄]", "desc": "[짧은 설명 1줄]"},
    "kids": {"photo": "3.jpg", "label": "KIDS", "title": "[아이랑 놀 거리 한 줄]", "desc": DEFAULT_DESC["kids"]},
    "price": {"photo": "4.jpg", "label": "PRICE", "title": "[요금 한 줄, 예: 생각보다 착한 가격]",
              "desc": DEFAULT_DESC["price"]},
    "check": {"photo": "5.jpg", "label": "CHECK", "title": "가기 전에 꼭 알아둘 것", "desc": DEFAULT_DESC["check"]},
    "post": {
        "hook": "[지역]에 이런 데가 있었다고요? 😳🌊",
        "points": ["[장점 1]", "[장점 2]", "[장점 3]"],
        "empathy": "금요일 퇴근하고 바로 출발해도 충분한 곳 🚗",
        "hashtags": ["#[지역]숙소", "#아이랑여행", "#워킹맘여행", "#아이랑1박2일", "#국내여행", "#가족여행"],
    },
    "replies": [
        "DM 보내드렸어요! 💌 혹시 안 보이면 메시지 요청함도 확인해 주세요 🙌",
        "보내드렸어요 😊 아이랑 즐거운 1박 2일 되세요!",
        "DM 확인해 주세요 💌 다른 숙소도 프로필 링크에 모아뒀어요!",
    ],
    "dm": {
        "price": ["객실: 1박 약 [금액]원~ (날짜·객실 타입마다 달라요)", "조식: [확인 필요]"],
        "play": ["[시설 1] ([유료/무료 확인 필요], 운영 시간·운영 여부는 바뀔 수 있어요)"],
        "checklist": ["체크인/체크아웃: [확인 필요]", "[주의사항]"],
        "link": "[예약 링크]",
    },
    "photo_tips": {
        "1": "객실 창밖 전경이나 숙소를 멀리서 찍은 외관 (간판·로고가 안 보이게)",
        "2": "객실 안에서 창밖을 보는 구도, 해 질 녘이나 아침 풍경",
        "3": "놀이 시설 전경 (다른 이용객 얼굴 X, 아이는 뒷모습)",
        "4": "객실 침대 전경이나 조식 테이블",
        "5": "짐 싼 캐리어, 욕실, 어메니티 같은 디테일 컷",
    },
}


# ---------- 입력 ----------
def folder(slug: str) -> Path:
    return STAYS / slug


def load(slug: str) -> dict:
    path = folder(slug) / "stay.json"
    if not path.exists():
        sys.exit(f"{path} 가 없습니다. 먼저: python -m src.stay new {slug}")
    return json.loads(path.read_text(encoding="utf-8"))


def new(slug: str) -> None:
    d = folder(slug)
    if (d / "stay.json").exists():
        sys.exit(f"이미 있습니다: {d / 'stay.json'}")
    (d / "photos").mkdir(parents=True, exist_ok=True)
    (d / "stay.json").write_text(json.dumps(TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"만들었습니다: {d / 'stay.json'}\n사진 1~5.jpg 를 {d / 'photos'} 에 넣고 문구를 채운 뒤:"
          f"\n  python -m src.stay render {slug}")


# ---------- 카드 ----------
def photo_uri(d: Path, name: str) -> str | None:
    p = d / "photos" / name if name else None
    if not p or not p.exists():
        return None
    with Image.open(p) as img:
        return images.to_data_uri(img.convert("RGB"), max_side=1600)


def page(body: str) -> str:
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><link rel="stylesheet" href="{FONT_CSS}">'
            f'<style>{CSS}</style></head><body>{body}</body></html>')


def bg(uri: str | None, name: str) -> str:
    return f'<img class="bg" src="{uri}" alt="">' if uri else f'<div class="nophoto">사진 넣기: photos/{_e(name)}</div>'


def count(n: int) -> str:
    return f'<div class="count">{n}/{TOTAL}</div>'


def cover_card(d: Path, s: dict) -> str:
    c = s["cover"]
    return page(
        f'<div class="card">{bg(photo_uri(d, c["photo"]), c["photo"])}<div class="shade"></div>{count(1)}'
        f'<div class="coverbox"><span class="label">{_e(c.get("label") or "아이랑 1박 2일")}</span>'
        f'<h1 class="title"><span class="fitline">{_e(c["title1"])}</span>'
        f'<span class="fitline">{_e(c["title2"])}</span></h1></div></div>')


def body_card(d: Path, c: dict, n: int) -> str:
    return page(
        f'<div class="card">{bg(photo_uri(d, c["photo"]), c["photo"])}{count(n)}'
        f'<div class="box"><div class="small">{_e(c["label"])}</div>'
        f'<h2><span class="fitline">{_e(c["title"])}</span></h2><p>{_e(c["desc"])}</p></div></div>')


def end_card(s: dict) -> str:
    return page(
        f'<div class="card end">{count(6)}<h1>여기 어디냐고요?</h1>'
        f'<div class="what">숙소 이름 · 요금 · 예약 링크 · 엄마 체크리스트</div>'
        f'<div class="big">댓글에 <b>"{_e(s["keyword"])}"</b> 남기면<br>DM으로 한 번에 보내드려요</div>'
        f'<div class="link">프로필 링크에서도 볼 수 있어요</div><div class="handle">{_e(s["handle"])}</div></div>')


# ---------- 문구 ----------
def disclosure(s: dict) -> str:
    if not s.get("affiliate"):
        return ""
    lines = [DISCLOSURE] + ([s["extra_disclosure"]] if s.get("extra_disclosure") else [])
    return "\n".join(lines) + "\n\n"


def caption(s: dict) -> str:
    p = s["post"]
    kw = s["keyword"]
    return (disclosure(s) + f'{p["hook"]}\n'
            f'💌 댓글에 "{kw}" 남기면 숙소 이름이랑 요금, 예약 링크까지 DM으로 보내드려요! (프로필 링크에서도 볼 수 있어요)\n\n'
            + "\n".join(f"✔️ {x}" for x in p["points"]) + f'\n\n{p["empathy"]}\n\n'
            f'저장해 두고 주말 계획 세울 때 꺼내 보세요 📌\n\n' + " ".join(p["hashtags"]) + "\n")


def dm(s: dict) -> str:
    m = s["dm"]

    def block(title: str, rows: list[str]) -> str:
        return title + "\n" + "\n".join(f"- {r}" for r in rows)

    name = s["name"]
    last = name.strip()[-1:] or "가"
    batchim = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0
    return (disclosure(s) + f'요청하신 {s["region"]} 숙소는 {name}{"이에요" if batchim else "예요"}! 🏨\n\n'
            + block("💰 요금", m["price"]) + "\n※ 요금은 날짜마다 달라요. 예약 페이지에서 날짜를 넣어 확인해 주세요.\n\n"
            + block("🎮 놀거리", m["play"]) + "\n※ 유료 시설이거나 운영이 바뀔 수 있으니 가기 전에 숙소에 확인해 주세요.\n\n"
            + block("✅ 엄마 체크리스트", m["checklist"]) + f'\n\n예약 링크 👉 {m["link"]}\n\n'
            "다른 숙소는 프로필 링크에 모아뒀어요 💛\n")


def card_texts(s: dict) -> list[str]:
    out = [s["cover"]["title1"], s["cover"]["title2"], s["cover"].get("label", "")]
    for k in ("view", "kids", "price", "check"):
        out += [s[k]["title"], s[k]["desc"], s[k]["label"]]
    return out


def check(s: dict, cap: str) -> list[str]:
    """지켜야 할 규칙 검사. 숙소 이름 노출은 오류, 빈칸은 경고."""
    errors, warns = [], []
    name = (s.get("name") or "").strip()
    if name and not name.startswith("["):
        core = re.sub(r"\s+", "", name)
        for t in card_texts(s) + [cap]:
            if core and core in re.sub(r"\s+", "", t):
                errors.append(f"숙소 이름 '{name}'이 카드/본문에 들어 있습니다: {t[:40]}")
    blanks = re.compile(r"\[[^\[\]]*(확인 필요|예:|숙소명|지역|장점|금액|키워드|제목|한 줄|설명|링크|시설|주의사항)[^\[\]]*\]")

    def leaves(v):
        if isinstance(v, dict):
            for x in v.values():
                yield from leaves(x)
        elif isinstance(v, list):
            for x in v:
                yield from leaves(x)
        elif isinstance(v, str):
            yield v

    found = {m.group(0) for t in leaves({k: v for k, v in s.items() if k != "photo_tips"}) for m in blanks.finditer(t)}
    for m in sorted(found):
        warns.append(f"빈칸이 남아 있습니다: {m}")
    for e in errors:
        print("❌ " + e)
    for w in warns:
        print("⚠️  " + w)
    return errors


def render(slug: str) -> list[Path]:
    from playwright.sync_api import sync_playwright

    d = folder(slug)
    s = load(slug)
    cap = caption(s)
    if check(s, cap):
        sys.exit("숙소 이름은 DM에만 넣어 주세요. 고친 뒤 다시 실행하세요.")
    for k, n in (("cover", 1), ("view", 2), ("kids", 3), ("price", 4), ("check", 5)):
        if not (d / "photos" / s[k]["photo"]).exists():
            print(f"⚠️  {n}장 사진이 없습니다: photos/{s[k]['photo']}  (추천: {s.get('photo_tips', {}).get(str(n), '')})")

    pages = [cover_card(d, s)] + [body_card(d, s[k], n) for n, k in
                                  ((2, "view"), (3, "kids"), (4, "price"), (5, "check"))] + [end_card(s)]
    out = d / "out"
    out.mkdir(parents=True, exist_ok=True)
    files = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        for n, doc in enumerate(pages, 1):
            pg.set_content(doc, wait_until="networkidle", timeout=60000)
            pg.evaluate("document.fonts.ready")
            pg.evaluate(FIT_JS.replace("- 160", "- 144"))
            path = out / f"{n:02d}.jpg"
            pg.screenshot(path=str(path), type="jpeg", quality=92)
            files.append(path)
        browser.close()
    (out / "caption.txt").write_text(cap, encoding="utf-8")
    (out / "replies.txt").write_text("\n".join(s["replies"]) + "\n", encoding="utf-8")
    (out / "dm.txt").write_text(dm(s), encoding="utf-8")
    print(f"완성: {out}  (카드 {len(files)}장 + caption.txt / replies.txt / dm.txt)")
    return files


def post(slug: str) -> None:
    """확인한 카드 6장을 인스타에 올립니다 (카드뉴스 업로드와 같은 브라우저 프로필)."""
    from playwright.sync_api import sync_playwright

    from .web_upload import PROFILE, log, post as ig_post, wait_for_login

    out = folder(slug) / "out"
    files = sorted(out.glob("*.jpg"))
    if len(files) != TOTAL:
        sys.exit(f"카드가 {TOTAL}장이 아닙니다. 먼저: python -m src.stay render {slug}")
    cap = (out / "caption.txt").read_text(encoding="utf-8")
    log(f"숙소 카드 {slug} 게시 시작")
    with sync_playwright() as p:
        kw = dict(headless=False, viewport={"width": 1280, "height": 900}, locale="ko-KR",
                  args=["--disable-blink-features=AutomationControlled"])
        try:
            ctx = p.chromium.launch_persistent_context(str(PROFILE), channel="chrome", **kw)
        except Exception:
            ctx = p.chromium.launch_persistent_context(str(PROFILE), **kw)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            wait_for_login(page)
            ig_post(page, files, cap)
        finally:
            ctx.close()
    log(f"숙소 카드 {slug} 게시 완료")
    link(slug)


def link(slug: str) -> None:
    """프로필 링크 페이지(docs/index.html)에 숙소 칸을 넣고 GitHub에 올립니다 (pages.yml이 배포)."""
    import datetime as dt

    from . import linkpage
    from .web_upload import git, log

    s = load(slug)
    d = s["dm"]
    entry = {"id": slug, "date": dt.date.today().isoformat(), "region": s["region"], "name": s["name"],
             "title": f'{s["cover"]["title1"]} · {s["cover"]["title2"]}',
             "price": d["price"], "play": d["play"], "checklist": d["checklist"],
             "link": d["link"] if d["link"].startswith("http") else ""}
    stays = json.loads(linkpage.STAYS.read_text(encoding="utf-8")) if linkpage.STAYS.exists() else []
    old = next((x for x in stays if x["id"] == slug), None)
    if old:
        entry["date"] = old.get("date", entry["date"])   # 처음 올린 날짜 유지
    stays = [entry] + [x for x in stays if x["id"] != slug]
    linkpage.STAYS.write_text(json.dumps(stays, ensure_ascii=False, indent=2), encoding="utf-8")
    linkpage.build(json.loads(linkpage.POSTS.read_text(encoding="utf-8")))
    files = ["data/stays.json", "docs/index.html"]
    git("add", *files)
    r = git("commit", "-m", f"링크 페이지에 숙소 추가: {s['region']} ({slug})", "--", *files)
    if r.returncode == 0:
        git("pull", "--rebase", "--autostash", "origin", "main")
        p = git("push", "origin", "main")
        log("링크 페이지 숙소 칸 push " + ("완료" if p.returncode == 0 else f"실패: {p.stderr[-300:]}"))
    else:
        log("링크 페이지 변경 없음")


if __name__ == "__main__":
    cmds = {"new": new, "render": render, "post": post, "link": link}
    if len(sys.argv) < 3 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    cmds[sys.argv[1]](sys.argv[2])
