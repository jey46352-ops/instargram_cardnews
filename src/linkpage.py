"""프로필 링크(링크인바이오) 페이지: GitHub Pages(docs/)에 게시물별 쿠팡 링크를 모아 보여줍니다."""
import html
import json
import os
from pathlib import Path

from .render import DEFAULT_HANDLE, DISCLOSURE, accent_for

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
POSTS = DOCS / "posts.json"
PUBLISHED = ROOT / "data" / "published.json"
STAYS = ROOT / "data" / "stays.json"   # 인스타에 올린 숙소 소개 (src/stay.py가 게시할 때 추가)


def _e(s) -> str:
    return html.escape(str(s or ""))


def add_post(topic: dict, products: list[dict | None], date: str, adfree: bool = False) -> None:
    posts = json.loads(POSTS.read_text(encoding="utf-8")) if POSTS.exists() else []
    posts = [p for p in posts if p["vol"] != topic["vol"]]
    posts.insert(
        0,
        {
            "vol": topic["vol"],
            "date": date,
            "adfree": adfree,
            "category": topic["category"],
            "title": f'{topic["title1"]} {topic["title2"]}',
            "items": [
                {
                    "name": it["name"],
                    "tip": it["tip"],
                    "productName": (products[i] or {}).get("productName"),
                    "productImage": (products[i] or {}).get("productImage"),
                    "url": (products[i] or {}).get("productUrl"),
                }
                for i, it in enumerate(topic["items"])
            ],
        },
    )
    DOCS.mkdir(exist_ok=True)
    POSTS.write_text(json.dumps(posts, ensure_ascii=False, indent=2), encoding="utf-8")
    build(posts)


def build(posts: list[dict]) -> None:
    handle = os.environ.get("IG_HANDLE") or DEFAULT_HANDLE
    # 2026-11-23 사용자 결정: 인스타에 실제로 올린 Vol(data/published.json)만 싣습니다.
    # 아직 안 올린 Vol의 링크는 게시할 때 web_upload가 페이지를 다시 만들어 함께 올립니다.
    try:
        published = set(json.loads(PUBLISHED.read_text(encoding="utf-8")))
    except Exception:
        published = set()
    posts = [p for p in posts if p["vol"] in published and any(it.get("url") for it in p.get("items", []))]
    stays = json.loads(STAYS.read_text(encoding="utf-8")) if STAYS.exists() else []
    stay_html = "".join(_stay_section(s) for s in stays)
    stay_nav = "".join(f'<a class="st" href="#stay-{_e(s["id"])}">숙소 · {_e(s["region"])}</a>' for s in stays)
    sections = []
    for p in posts:
        rows = []
        for n, it in enumerate(p["items"], start=1):
            btn = (
                f'<a class="btn" href="{_e(it["url"])}" target="_blank" rel="sponsored nofollow noopener">쿠팡에서 보기</a>'
                if it.get("url")
                else '<span class="btn off">준비 중</span>'
            )
            img = f'<img src="{_e(it["productImage"])}" alt="" loading="lazy">' if it.get("productImage") else "<div></div>"
            rows.append(
                f'<li><span class="no">No.{n}</span>{img}<div class="txt"><b>{_e(it["name"])}</b>'
                f'<small>{_e(it.get("productName") or it["tip"])}</small></div>{btn}</li>'
            )
        sections.append(
            f'<section id="vol-{p["vol"]:02d}" style="--accent:{accent_for(p["category"])}"><header><span class="tag">{_e(p["category"])}</span>'
            f'<span class="meta">Vol.{p["vol"]:02d} · {_e(p["date"])}</span></header>'
            f'<h2>{_e(p["title"])}</h2><ol>{"".join(rows)}</ol></section>'
        )

    page = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(handle)} 추천 링크</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<style>
:root{{--bg:#121212;--card:#1E1E1E;--fg:#FFF;--muted:#BDBDBD;--line:#333;--accent:#FFD43B}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font-family:Pretendard,'Noto Sans KR',sans-serif}}
main{{max-width:560px;margin:0 auto;padding:24px 16px 64px}}
h1{{font-size:24px;margin:8px 0 4px}}.note{{color:var(--muted);font-size:13px;line-height:1.5;margin:0 0 24px}}
section{{background:var(--card);border-radius:16px;padding:20px 16px;margin-bottom:16px}}
header{{display:flex;justify-content:space-between;align-items:center}}
.tag{{background:var(--accent);color:#121212;font-weight:700;font-size:13px;padding:4px 12px;border-radius:999px}}
.meta{{color:var(--muted);font-size:13px}}h2{{font-size:20px;margin:12px 0}}
ol{{list-style:none;margin:0;padding:0}}li{{display:grid;grid-template-columns:44px 56px 1fr auto;gap:10px;align-items:center;padding:10px 0;border-top:1px solid var(--line)}}
.no{{color:var(--accent);font-weight:800;font-size:14px}}li img{{width:56px;height:56px;object-fit:contain;background:#fff;border-radius:8px}}
.txt{{min-width:0}}.txt b{{display:block;font-size:15px}}.txt small{{display:block;color:var(--muted);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.btn{{background:var(--accent);color:#121212;font-weight:700;font-size:13px;padding:10px 12px;border-radius:10px;text-decoration:none;white-space:nowrap;min-height:44px;display:flex;align-items:center}}
.vols{{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 16px}}.vols a{{min-height:44px;display:flex;align-items:center;padding:0 16px;border-radius:999px;background:var(--card);border:1px solid var(--line);color:var(--fg);text-decoration:none;font-weight:700;font-size:14px}}
section{{scroll-margin-top:12px}}
.btn.off{{background:var(--line);color:var(--muted)}}
.vols a.st{{border-color:#FF7A1A;color:#FF9A4D}}
section.stay{{--accent:#FF7A1A}}.stay .name{{font-size:22px;margin:12px 0 4px}}.stay .sub{{color:var(--muted);font-size:14px;margin:0 0 4px}}
.stay h3{{font-size:15px;margin:18px 0 6px}}.stay ul{{margin:0;padding-left:18px;color:#E0E0E0;font-size:14px;line-height:1.6}}
.stay ul li{{display:list-item;border:0;padding:2px 0}}
.stay .btn{{justify-content:center;margin-top:20px;font-size:16px}}
</style></head><body><main>
<h1>{_e(handle)} 추천 링크</h1>
<p class="note">게시물에 적힌 <b>Vol 번호</b>를 누르면 그 게시물의 상품으로 바로 이동해요. 상품 순서는 카드의 No. 번호와 같습니다.</p>
<nav class="vols" aria-label="바로가기">{stay_nav}{"".join(f'<a href="#vol-{p["vol"]:02d}">Vol.{p["vol"]:02d}</a>' for p in posts)}</nav>
<p class="note">{DISCLOSURE}</p>
{stay_html}
{"".join(sections)}
</main></body></html>"""
    (DOCS / "index.html").write_text(page, encoding="utf-8")


def _stay_section(s: dict) -> str:
    """숙소 소개 게시물 1곳: 이름 · 요금 · 놀거리 · 엄마 체크리스트 · 예약 링크."""
    def ul(rows):
        return "<ul>" + "".join(f"<li>{_e(r)}</li>" for r in rows) + "</ul>"

    link = (f'<a class="btn" href="{_e(s["link"])}" target="_blank" rel="sponsored nofollow noopener">예약 링크 보기</a>'
            if s.get("link") else "")
    return (
        f'<section class="stay" id="stay-{_e(s["id"])}"><header><span class="tag">아이랑 1박 2일 · {_e(s["region"])}</span>'
        f'<span class="meta">{_e(s.get("date", ""))}</span></header>'
        f'<h2 class="name">{_e(s["name"])}</h2><p class="sub">{_e(s.get("title", ""))}</p>'
        f'<h3>💰 요금</h3>{ul(s.get("price", []))}<h3>🎮 놀거리</h3>{ul(s.get("play", []))}'
        f'<h3>✅ 엄마 체크리스트</h3>{ul(s.get("checklist", []))}{link}</section>'
    )
