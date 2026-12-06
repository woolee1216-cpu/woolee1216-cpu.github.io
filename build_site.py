"""타이어게러지모터스 홈페이지 생성기.

1) 인스타그램 게시물을 가져와 data/posts.json 에 쌓고 사진을 images/ 에 저장
2) index.html, posts/*.html, sitemap.xml, robots.txt 생성

인스타 연결 정보는 환경변수로 받는다 (GitHub 저장소 Secrets 에 등록):
  IG_TOKEN    : 페이스북 페이지 액세스 토큰 (만료 없는 토큰 권장)
  IG_USER_ID  : 인스타 비즈니스 계정 ID
토큰이 없거나 실패해도 이전에 저장된 게시물로 홈페이지는 계속 만들어진다.
"""
from __future__ import annotations

import html
import io
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "posts.json"
IMG_DIR = ROOT / "images"
POST_DIR = ROOT / "posts"
REEL_DIR = ROOT / "reels"
REELS_TXT = ROOT / "data" / "reels.txt"
REELS_META = ROOT / "data" / "reels_meta.json"  # 릴스 제목·설명 (tools/make_reels_meta.py 가 만듦)
GUIDES = ROOT / "data" / "guides.json"  # 자주 묻는 질문 페이지 내용
GUIDE_DIR = ROOT / "guide"
BLOG_DATA = ROOT / "data" / "blog.json"
BLOG_IMG_MAX = 30  # 블로그마다 최신 글 몇 개까지 사진을 받아둘지
GRAPH = "https://graph.facebook.com/v21.0"
MAX_FETCH = 200


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def filled(v) -> bool:
    """'[ ]' 같은 빈칸 표시나 빈 값이면 False."""
    if isinstance(v, list):
        return any(filled(x) for x in v)
    return bool(v) and "[ ]" not in str(v)


# ---------------------------------------------------------------- 인스타 수집
def fetch_instagram(posts: dict) -> int:
    token, user_id = os.environ.get("IG_TOKEN"), os.environ.get("IG_USER_ID")
    if not token or not user_id:
        print("IG_TOKEN/IG_USER_ID 없음 → 저장된 게시물만 사용")
        return 0
    import requests

    fields = "id,caption,media_type,media_url,thumbnail_url,permalink,timestamp"
    url = f"{GRAPH}/{user_id}/media"
    params = {"fields": fields, "limit": 50, "access_token": token}
    got, new = [], 0
    while url and len(got) < MAX_FETCH:
        r = requests.get(url, params=params, timeout=30)
        if r.status_code != 200:
            print("인스타 조회 실패:", r.status_code, r.text[:300])
            break
        j = r.json()
        got += j.get("data", [])
        url, params = j.get("paging", {}).get("next"), None

    live_ids = set()
    for m in got:
        pid = m["id"]
        live_ids.add(pid)
        img_url = m.get("thumbnail_url") if m.get("media_type") == "VIDEO" else m.get("media_url")
        img_file = IMG_DIR / f"{pid}.jpg"
        if img_url and not img_file.exists():
            try:
                save_image(requests.get(img_url, timeout=60).content, img_file)
            except Exception as e:  # 사진 하나 실패해도 계속
                print("사진 저장 실패", pid, e)
        if pid not in posts:
            new += 1
        posts[pid] = {
            "id": pid,
            "caption": m.get("caption", ""),
            "type": m.get("media_type", ""),
            "permalink": m.get("permalink", ""),
            "timestamp": m.get("timestamp", ""),
            "image": f"images/{pid}.jpg" if img_file.exists() else "",
        }

    # 인스타에서 보관/삭제한 게시물은 홈페이지에서도 내림 (전체 목록을 다 받았을 때만)
    if got and not url:
        for pid in list(posts):
            if pid not in live_ids:
                posts.pop(pid)
                (IMG_DIR / f"{pid}.jpg").unlink(missing_ok=True)
                (POST_DIR / f"{pid}.html").unlink(missing_ok=True)
    print(f"인스타 게시물 {len(got)}개 확인, 새 게시물 {new}개")
    return new


def save_image(raw: bytes, path: Path, size=(1080, 1350)) -> None:
    from PIL import Image

    im = Image.open(io.BytesIO(raw)).convert("RGB")
    im.thumbnail(size)
    IMG_DIR.mkdir(exist_ok=True)
    im.save(path, "JPEG", quality=82, optimize=True, progressive=True)


# ---------------------------------------------------------------- 인스타 릴스
def load_reels(posts: dict) -> list[dict]:
    """data/reels.txt(코드 조회수, 위가 최신) + 인스타 연동으로 받은 릴스. 개인 게시물(exclude.txt)은 뺌."""
    rows = []
    if REELS_TXT.exists():
        for ln in REELS_TXT.read_text(encoding="utf-8").splitlines():
            if ln.strip() and not ln.startswith("#"):
                parts = ln.split()
                rows.append({"code": parts[0], "views": parts[1] if len(parts) > 1 else ""})
    known = {r["code"] for r in rows}
    linked = [p for p in sorted(posts.values(), key=post_date, reverse=True) if "/reel/" in (p.get("permalink") or "")]
    new = [{"code": p["permalink"].rstrip("/").rsplit("/", 1)[-1], "views": ""} for p in linked]
    rows = [r for r in new if r["code"] not in known] + rows
    excludes = load_excludes()
    meta = json.loads(REELS_META.read_text(encoding="utf-8")) if REELS_META.exists() else {}
    out = []
    for r in rows:
        r.update(meta.get(r["code"], {}))
        if r["code"] in excludes:
            continue
        img = IMG_DIR / f"reel_{r['code']}.jpg"
        if not img.exists():
            try:  # 공개 커버 사진 주소
                import urllib.request
                req = urllib.request.Request(f"https://www.instagram.com/p/{r['code']}/media/?size=l",
                                             headers={"User-Agent": "Mozilla/5.0"})
                save_image(urllib.request.urlopen(req, timeout=30).read(), img, (540, 960))
            except Exception as e:
                print("릴스 커버 저장 실패", r["code"], e)
        r["image"] = f"images/{img.name}" if img.exists() else ""
        out.append(r)
    return out


# ---------------------------------------------------------------- 네이버 블로그 수집
def fetch_blogs(cfg: dict) -> list[dict]:
    """네이버 블로그 RSS에서 최신 글을 모은다. 실패하면 지난번 저장분을 쓴다."""
    import urllib.request
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime

    old = json.loads(BLOG_DATA.read_text(encoding="utf-8")) if BLOG_DATA.exists() else []
    got, ok = [], False
    for b in cfg.get("naver_blogs", []):
        try:
            req = urllib.request.Request(f"https://rss.blog.naver.com/{b['id']}.xml", headers={"User-Agent": "Mozilla/5.0"})
            root = ET.fromstring(urllib.request.urlopen(req, timeout=30).read())
        except Exception as e:
            print("블로그 조회 실패", b["id"], e)
            got += [x for x in old if x.get("blog_id") == b["id"]]
            continue
        ok = True
        for it in root.iter("item"):
            desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")
            got.append({
                "blog_id": b["id"],
                "blog": b.get("name", b["id"]),
                "title": (it.findtext("title") or "").strip(),
                "link": (it.findtext("guid") or it.findtext("link") or "").strip(),
                "date": parsedate_to_datetime(it.findtext("pubDate")).strftime("%Y-%m-%d"),
                "summary": re.sub(r"\s+", " ", html.unescape(desc)).strip()[:120],
            })
    if not ok:
        return old
    got.sort(key=lambda x: x["date"], reverse=True)
    old_img = {x["link"]: x.get("image", "") for x in old}
    seen: dict[str, int] = {}
    for b in got:
        n = seen[b["blog_id"]] = seen.get(b["blog_id"], 0) + 1
        b["image"] = old_img.get(b["link"], "")
        if not b["image"] and n <= BLOG_IMG_MAX:
            b["image"] = fetch_blog_image(b)
    BLOG_DATA.parent.mkdir(exist_ok=True)
    BLOG_DATA.write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"네이버 블로그 글 {len(got)}개")
    return got


def fetch_blog_image(b: dict) -> str:
    """블로그 글의 대표사진(og:image)을 images/blog_글번호.jpg 로 저장."""
    import urllib.request
    log_no = b["link"].rstrip("/").rsplit("/", 1)[-1]
    path = IMG_DIR / f"blog_{log_no}.jpg"
    if path.exists():
        return f"images/{path.name}"
    try:
        req = urllib.request.Request(f"https://m.blog.naver.com/{b['blog_id']}/{log_no}", headers={"User-Agent": "Mozilla/5.0 (iPhone)"})
        m = re.search(r'property="og:image" content="([^"]+)"', urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore"))
        if not m:
            return ""
        url = html.unescape(m.group(1))
        raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://m.blog.naver.com/"}), timeout=30).read()
        save_image(raw, path, (800, 1000))
        return f"images/{path.name}"
    except Exception as e:
        print("블로그 사진 실패", log_no, e)
        return ""


# ---------------------------------------------------------------- 글 다듬기
TAG_RE = re.compile(r"#[^\s#]+")


def post_title(p: dict, cfg: dict) -> str:
    for line in (p.get("caption") or "").splitlines():
        t = TAG_RE.sub("", line).strip(" .·-|")
        if len(t) >= 4:
            return t[:60]
    return f"{cfg['name']} 작업 사진"


def post_body(p: dict) -> tuple[str, list[str]]:
    cap = p.get("caption") or ""
    tags = [t.lstrip("#") for t in TAG_RE.findall(cap)]
    body = TAG_RE.sub("", cap).strip()
    return body, tags


def post_date(p: dict) -> datetime:
    try:
        return datetime.strptime(p["timestamp"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except Exception:
        return datetime(2000, 1, 1, tzinfo=timezone.utc)


def load_excludes() -> set[str]:
    f = ROOT / "data" / "exclude.txt"
    if not f.exists():
        return set()
    return {ln.strip() for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")}


EXCLUDES: set[str] | None = None


def show_post(cfg: dict, p: dict) -> bool:
    """개인 게시물·글 없는 사진·오래된 게시물은 홈페이지에 안 올림."""
    global EXCLUDES
    if EXCLUDES is None:
        EXCLUDES = load_excludes()
    code = (p.get("permalink") or "").rstrip("/").rsplit("/", 1)[-1]
    if code in EXCLUDES or not (p.get("caption") or "").strip():
        return False
    since = cfg.get("show_posts_since")
    return not since or post_date(p).strftime("%Y-%m-%d") >= since


def abs_url(cfg: dict, path: str) -> str:
    base = cfg["site_url"].rstrip("/") if filled(cfg.get("site_url")) else ""
    return f"{base}/{path}" if base else path


# ---------------------------------------------------------------- 구글용 구조화 데이터
def business_schema(cfg: dict) -> dict:
    links = [v for k, v in cfg.get("links", {}).items() if filled(v) and k not in ("naver_review", "google_review")]
    links += [f"https://blog.naver.com/{b['id']}" for b in cfg.get("naver_blogs", [])
              if f"https://blog.naver.com/{b['id']}" not in links]
    d = {
        "@context": "https://schema.org",
        "@type": ["TireShop", "AutoRepair"],
        "name": cfg["name"],
        "alternateName": cfg.get("name_en", ""),
        "description": cfg["description"],
        "sameAs": links,
        "areaServed": ["남양주", "구리", "의정부", "다산", "별내", "진접", "서울 동북부"],
    }
    if filled(cfg.get("site_url")):
        d["url"] = cfg["site_url"]
        d["image"] = abs_url(cfg, "og.jpg")
    phones = [p for p in cfg.get("phones", []) if filled(p)]
    if phones:
        d["telephone"] = phones[0]
    if filled(cfg.get("address")):
        d["address"] = {
            "@type": "PostalAddress",
            "streetAddress": cfg["address"],
            "addressLocality": cfg.get("address_locality", ""),
            "addressRegion": cfg.get("address_region", ""),
            "postalCode": cfg.get("postal_code", ""),
            "addressCountry": "KR",
        }
    if filled(cfg.get("latitude")) and filled(cfg.get("longitude")):
        d["geo"] = {"@type": "GeoCoordinates", "latitude": cfg["latitude"], "longitude": cfg["longitude"]}
    if filled(cfg.get("founding_year")):
        d["foundingDate"] = cfg["founding_year"]
    if cfg.get("hours_schema"):
        d["openingHours"] = cfg["hours_schema"]
    return d


# ---------------------------------------------------------------- HTML 조각
CSS = """
:root{--bg:#0c0e0f;--s1:#15181a;--s2:#1d2124;--line:#2c3236;--ink:#f4f2ee;--ink2:#bdb7ad;--acc:#ff6a2a;--acc-d:#ff8752;--on-acc:#111111;--ease:cubic-bezier(.16,1,.3,1)}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scrollbar-color:#3a4146 var(--bg);background:var(--bg)}
body{margin:0;background:var(--bg);color:var(--ink);font:400 18px/1.7 "Pretendard Variable",Pretendard,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all;overflow-wrap:break-word;caret-color:var(--acc);-webkit-font-smoothing:antialiased}
::selection{background:var(--acc);color:var(--on-acc)}
a{color:inherit;text-underline-offset:.22em;text-decoration-thickness:1.5px}
img{max-width:100%;display:block}
:focus-visible{outline:3px solid var(--acc);outline-offset:3px}
h1,h2,h3{text-wrap:balance;letter-spacing:-.025em}
h1,h2{font-weight:800;line-height:1.12}
.wrap{max-width:1240px;margin:0 auto;padding:0 24px}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.ic{width:1.15em;height:1.15em;flex:none}
header.top{position:sticky;top:46px;z-index:40;background:rgba(12,14,15,.92);backdrop-filter:saturate(1.4) blur(14px);-webkit-backdrop-filter:saturate(1.4) blur(14px);border-bottom:1px solid var(--line)}
.calls-row{background:var(--acc);color:var(--on-acc);position:sticky;top:0;z-index:41}
.calls-row .wrap{display:flex;align-items:center;justify-content:flex-end;gap:4px 26px;min-height:46px}
.cb-label{display:inline-flex;align-items:center;gap:8px;font-weight:800;font-size:16px;margin-right:auto}
.cb{display:inline-flex;align-items:baseline;gap:8px;text-decoration:none;padding:9px 2px;font-variant-numeric:tabular-nums}
.cb small{font-size:14px;font-weight:700;color:#3a2010}
.cb b{font-size:18px;font-weight:800;letter-spacing:-.01em}
.cb:hover b{text-decoration:underline}
@media(max-width:700px){
 .calls-row .wrap{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0;padding:0;min-height:0}
 .cb-label{display:none}
 .cb{flex-direction:column;align-items:center;gap:0;padding:7px 2px 8px;border-left:1px solid rgba(17,17,17,.22)}
 .cb:first-of-type{border-left:0}
 .cb small{font-size:12px}
 .cb b{font-size:clamp(12.5px,3.6vw,15px)}
}
header.top .wrap{display:flex;align-items:center;gap:22px;min-height:76px}
.logo{display:flex;flex-direction:column;text-decoration:none;line-height:1}
.logo b{font-weight:900;font-size:23px;letter-spacing:-.035em}
.logo small{font-size:11px;font-weight:600;letter-spacing:.26em;color:var(--ink2);margin-top:6px}
nav.main{display:flex;gap:2px;margin-left:auto}
nav.main a{text-decoration:none;font-weight:600;font-size:16px;padding:10px 13px;border-radius:999px;color:var(--ink2);transition:color .2s,background .2s}
nav.main a:hover{color:var(--ink);background:var(--s2)}
.callpill{display:inline-flex;align-items:center;gap:9px;min-height:50px;background:var(--acc);color:var(--on-acc);text-decoration:none;font-weight:800;font-size:18px;padding:12px 22px;border-radius:999px;white-space:nowrap;font-variant-numeric:tabular-nums;transition:background .2s,transform .2s var(--ease)}
.callpill:hover{background:var(--acc-d)}
.callpill:active{transform:scale(.97)}
@media(max-width:900px){
 header.top .wrap{flex-wrap:wrap;gap:0 12px;padding-top:10px;padding-bottom:0;min-height:0}
 .logo b{font-size:20px}.logo small{font-size:11px;letter-spacing:.18em}
 .callpill.top{margin-left:auto;min-height:44px;font-size:16px;padding:9px 15px}
 nav.main{order:3;width:100%;margin:6px 0 0;overflow-x:auto;white-space:nowrap;scrollbar-width:none}
 nav.main a{font-size:15px;padding:10px 12px 12px}
 nav.main a:first-child{padding-left:0}
}
@media(max-width:380px){.callpill.top .num{display:none}}
.hero{position:relative;min-height:min(68vh,640px);display:flex;align-items:flex-end;overflow:hidden;background:#000}
.strip{position:absolute;inset:0;display:flex;gap:3px}
.strip img{flex:1;min-width:0;height:100%;object-fit:cover;filter:saturate(.95)}
.hero:after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,rgba(12,14,15,.96) 0%,rgba(12,14,15,.86) 38%,rgba(12,14,15,.45) 72%,rgba(12,14,15,.3) 100%),linear-gradient(180deg,rgba(12,14,15,.55) 0%,rgba(12,14,15,0) 30%,rgba(12,14,15,.6) 80%,var(--bg) 100%)}
@media(max-width:700px){.hero:after{background:linear-gradient(180deg,rgba(12,14,15,.4) 0%,rgba(12,14,15,.82) 18%,rgba(12,14,15,.97) 36%,var(--bg) 100%)}}
.hero .wrap{position:relative;z-index:1;width:100%;padding-top:140px;padding-bottom:56px}
.hero h1{font-size:clamp(44px,7vw,96px);margin:0 0 18px;font-weight:900;letter-spacing:-.045em;line-height:1.02;max-width:12em}
.hero h1 em{font-style:normal;color:var(--acc)}
.lede{font-size:20px;color:#e2ddd4;margin:0 0 30px;max-width:34em}
.lede b{color:var(--ink)}
.find{display:flex;max-width:720px;background:var(--ink);border-radius:999px;padding:6px;box-shadow:0 18px 50px rgba(0,0,0,.45)}
.find input{flex:1;min-width:0;border:0;background:transparent;font:inherit;font-size:19px;font-weight:500;padding:12px 20px;color:#111;border-radius:999px;-webkit-appearance:none}
.find input::placeholder{color:#5f5a52}
.find input:focus{outline:none}
.find:focus-within{outline:3px solid var(--acc);outline-offset:3px}
.find button{border:0;background:#111;color:var(--ink);font:inherit;font-weight:800;font-size:18px;padding:0 24px;display:flex;align-items:center;gap:8px;cursor:pointer;min-height:54px;border-radius:999px;transition:background .2s}
.find button:hover{background:#2a2a2a}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chipset{display:grid;grid-template-columns:auto minmax(0,1fr);gap:12px 14px;align-items:start;margin-top:22px;max-width:980px}
.chip-label{font-size:15px;font-weight:700;color:var(--ink2);margin:0;padding-top:11px}
.chip{border:1px solid rgba(244,242,238,.28);background:rgba(12,14,15,.55);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);font:inherit;font-size:16px;font-weight:600;line-height:1.2;padding:10px 16px;border-radius:999px;cursor:pointer;color:var(--ink);min-height:44px;transition:background .2s,border-color .2s,color .2s}
.chip em{font-style:normal;font-weight:500;color:var(--ink2);margin-left:6px;font-variant-numeric:tabular-nums}
.chip:hover{border-color:var(--ink)}
.chip[aria-pressed=true]{background:var(--acc);border-color:var(--acc);color:var(--on-acc)}
.chip[aria-pressed=true] em{color:var(--on-acc)}
section{padding:88px 0}
section.alt{background:var(--s1)}
section h2{font-size:clamp(32px,3.8vw,52px);margin:0 0 12px;font-weight:900;letter-spacing:-.04em}
.sec-sub{color:var(--ink2);margin:0 0 34px;max-width:42em}
.sec-top{display:flex;justify-content:space-between;align-items:flex-end;gap:16px 24px;flex-wrap:wrap;margin-bottom:30px}
.sec-top .sec-sub{margin:0}
.tl-head{display:flex;justify-content:space-between;align-items:flex-end;gap:12px 24px;flex-wrap:wrap;margin-bottom:26px}
.tl-head h2{margin:0}
.tl-head output{font-size:16px;font-weight:600;color:var(--ink2);font-variant-numeric:tabular-nums}
ol.tracks{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:28px 18px}
@media(max-width:1000px){ol.tracks{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:700px){ol.tracks{grid-template-columns:repeat(2,minmax(0,1fr));gap:22px 12px}}
.tracks li{animation:settle .6s var(--ease) both;animation-delay:calc(var(--i,0) * 40ms)}
@keyframes settle{from{transform:translateY(12px)}to{transform:none}}
.tracks a{display:block;text-decoration:none}
.tracks .ph{position:relative;display:block;aspect-ratio:4/5;overflow:hidden;border-radius:14px;background:var(--s2)}
.tracks img{width:100%;height:100%;object-fit:cover;transition:transform .6s var(--ease)}
.tracks a:hover img{transform:scale(1.045)}
.tracks .kind{position:absolute;left:10px;top:10px;display:inline-flex;align-items:center;gap:5px;background:rgba(12,14,15,.78);color:var(--ink);font-size:13px;font-weight:700;padding:5px 10px;border-radius:999px}
.tracks b{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-weight:700;font-size:17px;line-height:1.45;margin-top:12px}
.tracks a:hover b{text-decoration:underline}
.tracks small{display:block;font-size:14px;color:var(--ink2);margin-top:3px;font-variant-numeric:tabular-nums}
.tracks .empty{grid-column:1/-1;padding:30px 0;color:var(--ink2);animation:none}
.tl-more{display:inline-flex;align-items:center;gap:8px;margin-top:34px;font-weight:800;font-size:18px;color:var(--acc);text-decoration:none}
.tl-more:hover{text-decoration:underline}
.svc{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.svc-col{background:var(--s1);border:1px solid var(--line);border-radius:20px;padding:34px 36px}
.svc-col h3{font-size:28px;font-weight:900;margin:0 0 6px;letter-spacing:-.035em}
.svc-col h3+p{margin:0 0 10px;color:var(--ink2);font-size:16px}
.svc-col ul{list-style:none;margin:0;padding:0}
.svc-col li{padding:16px 0;border-top:1px solid var(--line)}
.svc-col li b{display:block;font-size:19px}
.svc-col li p{margin:3px 0 0;color:var(--ink2);font-size:16px;line-height:1.6}
.svc-col.main{background:linear-gradient(160deg,#2a1a12 0%,var(--s1) 55%);border-color:#4a2c1c}
@media(max-width:800px){.svc{grid-template-columns:1fr}.svc-col{padding:26px 22px}}
.btn{display:inline-flex;align-items:center;gap:8px;min-height:50px;padding:12px 22px;border:1px solid var(--line);background:var(--s2);color:var(--ink);text-decoration:none;font:inherit;font-weight:700;font-size:17px;line-height:1.2;border-radius:999px;margin:4px 8px 4px 0;cursor:pointer;transition:background .2s,border-color .2s}
.btn:hover{border-color:var(--ink);background:#262b2f}
.btn.red{background:var(--acc);border-color:var(--acc);color:var(--on-acc)}
.btn.red:hover{background:var(--acc-d)}
.navbtns{margin-top:24px}
.reels{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}
@media(min-width:700px){.reels{grid-template-columns:repeat(4,1fr)}}
@media(min-width:1000px){.reels.home{grid-template-columns:repeat(6,1fr)}}
.reels a{position:relative;display:block;aspect-ratio:9/16;background:var(--s2);overflow:hidden;border-radius:14px}
.reels img{width:100%;height:100%;object-fit:cover;transition:transform .6s var(--ease)}
.reels a:hover img{transform:scale(1.045)}
.reels .play{position:absolute;left:10px;bottom:10px;display:flex;align-items:center;gap:6px;background:rgba(12,14,15,.78);color:var(--ink);font-size:14px;font-weight:700;padding:5px 11px;border-radius:999px;font-variant-numeric:tabular-nums}
.reels.full{gap:28px 16px}
.rc h3{font-size:16px;line-height:1.45;margin:12px 0 4px;font-weight:700;letter-spacing:-.01em}
.rc p{font-size:14px;line-height:1.55;color:var(--ink2);margin:0;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.rc time{font-size:13px;color:var(--ink2)}
.reel-modal{position:fixed;inset:0;z-index:60;background:rgba(5,6,7,.94);display:none;align-items:center;justify-content:center;flex-direction:column;gap:14px;padding:16px}
.reel-modal.on{display:flex}
.reel-modal iframe{width:min(400px,94vw);height:min(720px,78vh);border:0;border-radius:16px;background:#fff}
.reel-modal button{position:absolute;top:16px;right:16px;background:var(--ink);color:#111;border:0;font:inherit;font-weight:800;font-size:17px;padding:10px 20px;border-radius:999px;cursor:pointer}
.reel-modal a{color:var(--ink);font-size:16px;font-weight:700}
.notes{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px}
.notes a{display:block;padding:24px 26px;border:1px solid var(--line);border-radius:18px;background:var(--s1);text-decoration:none;transition:border-color .2s,background .2s}
.notes h3{font-size:20px;margin:0 0 8px;line-height:1.4}
.notes p{margin:0;color:var(--ink2);font-size:16px;line-height:1.6}
.notes a:hover{border-color:var(--ink2);background:var(--s2)}
.contact{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);border:1px solid var(--line);border-radius:20px;overflow:hidden;background:var(--s1)}
.info{margin:0;padding:34px 36px}
.info dt{font-weight:800;font-size:15px;color:var(--ink2);margin-top:22px}
.info dt:first-child{margin-top:0}
.info dd{margin:4px 0 0;font-size:19px}
.info dd a{font-weight:800;font-variant-numeric:tabular-nums}
.map{width:100%;height:100%;min-height:380px;border:0;display:block;filter:grayscale(.3) contrast(.95)}
@media(max-width:800px){.contact{grid-template-columns:1fr}.info{padding:26px 22px}}
footer{border-top:1px solid var(--line);color:var(--ink2);font-size:15px}
footer .wrap{padding:40px 24px 48px}
footer .fname{font-weight:900;font-size:22px;color:var(--ink);margin:0 0 8px;letter-spacing:-.03em}
footer a{color:var(--ink);margin-right:16px;line-height:2.2}
footer p{margin:6px 0}
.page{padding:56px 24px 90px}
.page h1{font-size:clamp(34px,4.6vw,56px);margin:0 0 12px;font-weight:900;letter-spacing:-.04em}
.page .find{margin-bottom:6px}
.page .chip{background:var(--s1)}
.more-btn{margin-top:30px}
article{background:var(--s1);border:1px solid var(--line);border-radius:20px;padding:34px;margin:24px 0;max-width:860px}
article img{margin:0 auto 20px;border-radius:14px}
article .body{white-space:pre-line}
.tags{color:var(--ink2);font-size:15px}
.muted{color:var(--ink2)}
.answer{background:var(--s2);border:1px solid var(--line);border-radius:14px;padding:20px 22px;font-size:18px}
.guide h2{font-size:28px;margin-top:42px}
.guide li{margin:6px 0}
.guide .faq dt{font-weight:800;margin-top:16px}
.guide .faq dd{margin:4px 0 0}
.card{background:var(--s1);border:1px solid var(--line);border-radius:16px;padding:20px}
.grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(260px,1fr))}
@media(max-width:700px){
 .hero{min-height:0}
 .hero .wrap{padding-top:230px;padding-bottom:36px}
 .strip img:nth-child(n+4){display:none}
 .lede{font-size:18px}
 .chipset{grid-template-columns:1fr;gap:8px}
 .chip-label{padding-top:6px}
 .find input{font-size:17px;padding:10px 14px}
 .find button{padding:0 16px;min-height:50px}
 section{padding:64px 0}
 .wrap{padding:0 18px}
}
.findbar{background:var(--s1);border-bottom:1px solid var(--line);padding:22px 0 20px}
.find-title{font-weight:800;font-size:20px;margin:0 0 12px;letter-spacing:-.02em}
.findbar h1{font-size:clamp(32px,4vw,48px);margin:0 0 6px;font-weight:900;letter-spacing:-.04em}
.find-sub{color:var(--ink2);margin:0 0 16px}
.findbar .find{max-width:none}
.findbar .chipset{margin-top:14px;max-width:none;gap:8px 12px}
.findbar .chips{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;padding-bottom:2px;-webkit-mask-image:linear-gradient(90deg,#000 92%,transparent)}
.findbar .chips::-webkit-scrollbar{display:none}
.findbar .chip{flex:none;background:var(--s2)}
.chip-toggle{flex:none;order:99;border:1px solid var(--acc);background:transparent;color:var(--acc);font:inherit;font-size:16px;font-weight:800;padding:10px 16px;border-radius:999px;cursor:pointer;min-height:44px}
.chip-toggle:hover{background:rgba(255,106,42,.12)}
.findbar .chips.wrap{flex-wrap:wrap;overflow:visible;-webkit-mask-image:none}
.findbar .chip[aria-pressed=true],.page .chip[aria-pressed=true]{background:var(--acc);border-color:var(--acc);color:var(--on-acc)}
.findbar .chip[aria-pressed=true] em{color:var(--on-acc)}
.findbar .chip-label{padding-top:10px}
.results{padding:26px 0 44px;border-bottom:1px solid var(--line)}
.results .tl-head{align-items:center;margin-bottom:16px}
.results output{font-size:20px;font-weight:800;color:var(--ink)}
.clear-btn{min-height:44px;padding:8px 16px;font-size:15px;margin:0}
.tracks.list{grid-template-columns:repeat(2,minmax(0,1fr));gap:0 28px}
.tracks.list li{border-bottom:1px solid var(--line)}
.tracks.list a{display:grid;grid-template-columns:104px minmax(0,1fr);gap:16px;align-items:center;padding:12px 0}
.tracks.list .ph{aspect-ratio:1/1;border-radius:10px}
.tracks.list .kind{left:6px;top:6px;font-size:12px;padding:3px 8px}
.tracks.list b{margin-top:0;font-size:18px}
.tracks.list .tx{min-width:0}
.tracks.list small{font-size:15px}
.tracks .noimg{display:flex;align-items:center;justify-content:center;width:100%;height:100%;background:#203038;color:#cfe3ea;font-weight:800;font-size:15px}
.page-results{border-bottom:0;padding-bottom:80px}
@media(max-width:800px){.tracks.list{grid-template-columns:minmax(0,1fr)}}
@media(max-width:700px){
 .findbar{padding:16px 0 14px}
 .find-title{font-size:17px;margin-bottom:10px}
 .findbar .chipset{grid-template-columns:auto minmax(0,1fr);gap:6px 10px}
 .findbar .chip-label{padding-top:10px;font-size:14px}
 .tracks.list a{grid-template-columns:84px minmax(0,1fr);gap:12px;padding:10px 0}
 .tracks.list b{font-size:16.5px}
 .tracks.list small{font-size:14px}
 .calls-row .wrap{grid-template-columns:repeat(2,minmax(0,1fr))}
 header.top{position:static}
 .cb{flex-direction:row;justify-content:center;align-items:baseline;gap:6px;padding:7px 2px;border-left:1px solid rgba(17,17,17,.22);border-top:1px solid rgba(17,17,17,.22)}
 .cb:nth-of-type(odd){border-left:0}
 .cb:nth-of-type(-n+2){border-top:0}
 .cb b{font-size:15px}
 .hero .wrap{padding-top:200px}
}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
"""

PHONE_SVG = ('<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6.7 3.6h2.6l1.4 4.1-1.9 1.5a12.5 12.5 0 0 0 6 6l1.5-1.9 4.1 1.4v2.6a2 2 0 0 1-2.2 2A17 17 0 0 1 4.7 5.8a2 2 0 0 1 2-2.2z" '
             'fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/></svg>')
SEARCH_SVG = ('<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2.4"/>'
              '<path d="M15.5 15.5 21 21" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>')
ARROW_SVG = ('<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h15M13 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.4" '
             'stroke-linecap="round" stroke-linejoin="round"/></svg>')
PLAY_SVG = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/></svg>'

FONT_LINKS = ('<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>'
              '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">')

# 작업사례 검색: 차종·작업 버튼 (글자에 이 말이 있으면 그 버튼으로 찾아짐)
CARS = [("PV5", r"pv\s?5|피브이"), ("타스만", r"타스만|tasman"), ("랭글러", r"랭글러|wrangler|루비콘"),
        ("글래디에이터", r"글래디에이터|gladiator"), ("무쏘", r"무쏘|musso"), ("렉스턴", r"렉스턴|rexton"),
        ("코란도·투리스모", r"코란도|투리스모"), ("토레스", r"토레스"), ("액티언", r"액티언"), ("티볼리", r"티볼리"),
        ("콜로라도", r"콜로라도"), ("카니발", r"카니발"), ("싼타페", r"싼타페|산타페"), ("쏘렌토", r"쏘렌토|소렌토"),
        ("모하비", r"모하비"), ("팰리세이드", r"팰리세이드|펠리세이드"), ("스포티지", r"스포티지"), ("투싼", r"투싼"),
        ("스타리아", r"스타리아"), ("스타렉스", r"스타렉스"), ("캐스퍼", r"캐스퍼"), ("레이", r"(?<![가-힣])레이(?![다더저싱스서])"),
        ("모닝", r"모닝"), ("카렌스", r"카렌스"), ("포터·봉고", r"포터|봉고"), ("쏘나타", r"쏘나타|소나타"),
        ("그랜저", r"그랜저"), ("아반떼", r"아반떼"), ("제네시스", r"제네시스|g80|g90|gv70|gv80|eq900"),
        ("캠핑카", r"캠핑카|카라반"), ("체로키", r"체로키"), ("포드", r"포드|f150|f-150|브롱코|익스플로러"),
        ("벤츠", r"벤츠|g바겐|마이바흐|amg"), ("BMW", r"bmw"), ("포르쉐", r"포르쉐|파나메라|카이엔"), ("테슬라", r"테슬라"),
        ("수입차", r"포르쉐|벤츠|bmw|아우디|페라리|마이바흐|g바겐|머스탱|카마로|f150|포드|에스컬레이드|레인지로버|디스커버리|테슬라")]
JOBS = [("리프트업", r"리프트\s?업|빅풋|바디업|인치업|스프링"), ("오프로드 타이어", r"오프로드|올터레인|머드|ko2|ko3|레이다|at2|(?<![a-z])[am]/?t(?![a-z])|(?<![a-z])rt(?![a-z])"),
        ("오버휀다·구조변경", r"오버\s?휀다|오버\s?펜더|구조\s?변경"), ("하체 정비", r"하체|쇼바|어퍼암|로워암|타이로드|레트럴"),
        ("얼라인먼트", r"얼라인|얼라이"), ("타이어 교체", r"타이어\s?교체|타이어\s?장착|피렐리|미쉐린|한국타이어|금호|넥센|콘티|사일룬"),
        ("엔진오일", r"엔진\s?오일|오일\s?교환")]


def tag_text(text: str) -> tuple[list[str], list[str]]:
    t = (text or "").lower()
    return ([n for n, p in CARS if re.search(p, t)], [n for n, p in JOBS if re.search(p, t)])


def search_items(cfg: dict, posts: list[dict], blogs: list[dict], reels: list[dict]) -> list[dict]:
    """작업사례 검색에 쓰는 목록 = 제목 있는 릴스 + 작업사례(블로그·인스타 게시물), 최신순."""
    items = []
    for r in reels:
        if not (r.get("title") and r.get("image")):
            continue
        c, j = tag_text(r["title"] + " " + r.get("desc", ""))
        items.append({"t": r["title"], "d": (r.get("desc") or "")[:160], "date": r.get("date", ""), "img": r["image"],
                      "code": r["code"], "k": "영상", "c": c, "j": j})
    for it in work_items(cfg, posts, blogs):
        if not it.get("image"):
            continue
        c, j = tag_text(it["title"])
        items.append({"t": it["title"], "d": "", "date": it.get("date", ""), "img": it["image"], "href": it["href"],
                      "ext": it["ext"], "k": "블로그" if it["ext"] else "인스타", "c": c, "j": j})
    # 사진을 못 받은 블로그 글도 검색에는 넣음 (사진 자리는 '블로그' 표시)
    have = {it["href"] for it in items if it.get("href")}
    for b in blogs:
        if b.get("link") and b["link"] not in have and not b.get("image"):
            c, j = tag_text(b["title"] + " " + b.get("summary", ""))
            items.append({"t": full_name(b["title"]), "d": b.get("summary", "")[:160], "date": b.get("date", ""), "img": "",
                          "href": b["link"], "ext": True, "k": "블로그", "c": c, "j": j})
    items.sort(key=lambda x: x.get("date") or "", reverse=True)
    return items


def track_href(it: dict, prefix: str) -> str:
    if it.get("code"):
        return (f'href="https://www.instagram.com/reel/{esc(it["code"])}/" data-code="{esc(it["code"])}" '
                f'target="_blank" rel="noopener"')
    if it.get("ext"):
        return f'href="{esc(it["href"])}" target="_blank" rel="noopener"'
    return f'href="{prefix}{esc(it["href"])}"'


def track_rows(items: list[dict], prefix: str) -> str:
    rows = []
    for i, it in enumerate(items):
        kind = (PLAY_SVG if it.get("code") else "") + esc(it.get("k", ""))
        pic = f'<img src="{prefix}{esc(it["img"])}" alt="" loading="lazy">' if it.get("img") else '<span class="noimg">블로그 글</span>'
        rows.append(f'<li style="--i:{i}"><a {track_href(it, prefix)}><span class="ph">'
                    f'{pic}<span class="kind">{kind}</span></span>'
                    f'<span class="tx"><b>{esc(it["t"])}</b><small>{esc(it.get("date", "").replace("-", "."))}</small></span></a></li>')
    return "".join(rows)


def chip_rows(items: list[dict]) -> str:
    def row(group: str, defs: list) -> str:
        out = []
        counted = [(name, sum(1 for it in items if name in it[group])) for name, _ in defs]
        if group == "c":
            counted.sort(key=lambda x: (x[0] == "수입차", -x[1]))  # 많은 순, '수입차' 묶음은 맨 끝
        for name, n in counted:
            if n >= (1 if group == "c" else 2):
                out.append(f'<button type="button" class="chip" data-g="{group}" data-v="{esc(name)}" aria-pressed="false">{esc(name)}<em>{n}</em></button>')
        return "".join(out)
    kinds = "".join(f'<button type="button" class="chip" data-g="k" data-v="{k}" aria-pressed="false">{k}<em>{n}</em></button>'
                    for k, n in ((k, sum(1 for it in items if it["k"] == k)) for k in ("영상", "블로그")) if n)
    return (f'<div class="chipset"><p class="chip-label" id="lab-c">차종</p><div class="chips cars" role="group" aria-labelledby="lab-c">{row("c", CARS)}<button type="button" class="chip-toggle" aria-expanded="false">차종 전체</button></div>'
            f'<p class="chip-label" id="lab-j">작업</p><div class="chips" role="group" aria-labelledby="lab-j">{row("j", JOBS)}</div>'
            f'<p class="chip-label" id="lab-k">보기</p><div class="chips" role="group" aria-labelledby="lab-k">{kinds}</div></div>')


def search_form(action: str) -> str:
    return (f'<form class="find" role="search" action="{action}"><label class="vh" for="q">작업사례 검색</label>'
            f'<input id="q" name="q" type="search" placeholder="예: PV5 리프트업" autocomplete="off" enterkeyhint="search">'
            f'<button type="submit">{SEARCH_SVG}<span>찾기</span></button></form>')


SEARCH_JS = r"""(function(){
var box=document.querySelector('[data-search]');if(!box)return;var root=document.querySelector('[data-search-root]')||box;
var P=box.getAttribute('data-prefix')||'',HOME=box.hasAttribute('data-home'),PAGE=HOME?12:30,shown=PAGE;
var input=root.querySelector('input[type=search]'),form=root.querySelector('form.find'),list=(root.querySelector('.results')||root).querySelector('ol.tracks'),
rs=root.querySelector('.results')||root,out=rs.querySelector('output'),more=rs.querySelector('.tl-more'),moreBtn=rs.querySelector('.more-btn'),clr=root.querySelector('.clear-btn'),band=root.querySelector('.band.thin'),
chips=[].slice.call(root.querySelectorAll('.chip')),data=null,t=null;
function norm(s){return (s||'').toLowerCase().replace(/\s+/g,'')}
function esc(s){return String(s||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function sel(){var c={};chips.forEach(function(b){if(b.getAttribute('aria-pressed')==='true')c[b.getAttribute('data-g')]=b.getAttribute('data-v')});return c}
function ok(it,words,c){if(c.c&&it.c.indexOf(c.c)<0)return false;if(c.j&&it.j.indexOf(c.j)<0)return false;if(c.k&&it.k!==c.k)return false;
for(var i=0;i<words.length;i++){if(it._n.indexOf(words[i])<0)return false}return true}
function href(it){if(it.code)return 'href="https://www.instagram.com/reel/'+esc(it.code)+'/" data-code="'+esc(it.code)+'" target="_blank" rel="noopener"';
if(it.ext)return 'href="'+esc(it.href)+'" target="_blank" rel="noopener"';return 'href="'+P+esc(it.href)+'"'}
var PLAY='<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/></svg>';
function row(it,i){return '<li style="--i:'+(i%PAGE)+'"><a '+href(it)+'><span class="ph">'+(it.img?'<img src="'+P+esc(it.img)+'" alt="" loading="lazy">':'<span class="noimg">블로그 글</span>')+'<span class="kind">'+(it.code?PLAY:'')+esc(it.k)+'</span></span><span class="tx"><b>'+esc(it.t)+'</b><small>'+esc((it.date||'').replace(/-/g,'.'))+'</small></span></a></li>'}
function params(q,c){var p=[];if(q)p.push('q='+encodeURIComponent(q));['c','j','k'].forEach(function(g){if(c[g])p.push(g+'='+encodeURIComponent(c[g]))});return p.join('&')}
function render(fresh){if(!data)return;var q=input.value.trim(),c=sel(),words=q.split(/\s+/).map(norm).filter(Boolean);
var res=data.filter(function(it){return ok(it,words,c)});var filtering=!!(q||c.c||c.j||c.k);
if(HOME){var was=rs.hidden;rs.hidden=!filtering;if(filtering&&was&&fresh){var off=0;[].forEach.call(document.querySelectorAll('.calls-row,header.top'),function(el){if(getComputedStyle(el).position==='sticky')off+=el.offsetHeight});var y=rs.getBoundingClientRect().top+scrollY-off-8;if(y>scrollY+40||y<scrollY)scrollTo({top:y,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})}}
if(clr)clr.hidden=!filtering;
var what=[q,c.c,c.j,c.k].filter(Boolean).join(' · ');out.textContent=filtering?('“'+what+'” 찾은 사례 '+res.length+'건'):('전체 '+data.length+'건 · 최신순');
list.innerHTML=res.length?res.slice(0,shown).map(row).join(''):'<li class="empty">맞는 작업사례가 아직 없어요. 다른 말로 찾아보시거나 전화로 물어보세요.</li>';
var ps=params(q,c);
if(more){more.setAttribute('href',P+'posts/index.html'+(ps?'?'+ps:''));more.lastChild&&(more.querySelector('span').textContent=filtering?('찾은 사례 '+res.length+'건 전부 보기'):('작업사례 '+data.length+'건 전부 보기'))}
if(moreBtn)moreBtn.hidden=res.length<=shown;
if(!HOME&&history.replaceState)history.replaceState(null,'',location.pathname+(ps?'?'+ps:''));
if(fresh&&band){band.classList.remove('ff');void band.offsetWidth;band.classList.add('ff')}}
function later(){clearTimeout(t);t=setTimeout(function(){shown=PAGE;render(true)},140)}
input.addEventListener('input',later);
chips.forEach(function(b){b.addEventListener('click',function(){var on=b.getAttribute('aria-pressed')==='true',g=b.getAttribute('data-g');
chips.forEach(function(x){if(x.getAttribute('data-g')===g)x.setAttribute('aria-pressed','false')});b.setAttribute('aria-pressed',on?'false':'true');shown=PAGE;render(true)})});
if(form)form.addEventListener('submit',function(e){if(HOME){e.preventDefault();location.href=P+'posts/index.html'+(params(input.value.trim(),sel())?'?'+params(input.value.trim(),sel()):'')}else{e.preventDefault();input.blur()}});
if(moreBtn)moreBtn.addEventListener('click',function(){shown+=PAGE;render(false)});
var tg=root.querySelector('.chip-toggle');if(tg)tg.addEventListener('click',function(){var open=tg.getAttribute('aria-expanded')!=='true';tg.setAttribute('aria-expanded',open);tg.textContent=open?'접기':'차종 전체';tg.parentNode.classList.toggle('wrap',open)});
if(clr)clr.addEventListener('click',function(){input.value='';chips.forEach(function(x){x.setAttribute('aria-pressed','false')});shown=PAGE;render(true);input.focus()});
if(!HOME){var u=new URLSearchParams(location.search);if(u.get('q'))input.value=u.get('q');
['c','j','k'].forEach(function(g){var v=u.get(g);if(v)chips.forEach(function(b){if(b.getAttribute('data-g')===g&&b.getAttribute('data-v')===v)b.setAttribute('aria-pressed','true')})})}
fetch(P+'search.json').then(function(r){return r.json()}).then(function(d){d.forEach(function(it){it._n=norm(it.t+' '+(it.d||'')+' '+it.c.join(' ')+' '+it.j.join(' '))});data=d;
if(!HOME||input.value)render(false);else if(more)render(false)}).catch(function(){});
})();"""

MODAL = """<div class="reel-modal" id="reelModal" role="dialog" aria-modal="true" aria-label="작업 영상"><button type="button">닫기</button><iframe title="인스타그램 작업 영상" allow="autoplay; encrypted-media" allowfullscreen></iframe><a target="_blank" rel="noopener">인스타그램에서 보기</a></div>
<script>(function(){var m=document.getElementById('reelModal'),f=m.querySelector('iframe'),l=m.querySelector('a'),b=m.querySelector('button'),last=null;
function close(){m.classList.remove('on');f.src='about:blank';if(last)last.focus()}
document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[data-code]');if(!a)return;e.preventDefault();last=a;
f.src='https://www.instagram.com/reel/'+a.getAttribute('data-code')+'/embed/captioned/';l.href=a.href;m.classList.add('on');b.focus()});
m.addEventListener('click',function(e){if(e.target!==f&&e.target!==l)close()});document.addEventListener('keydown',function(e){if(e.key==='Escape'&&m.classList.contains('on'))close()})})();</script>"""


def analytics(cfg: dict) -> str:
    """하루 방문자 수 세기: site_config 의 ga4_id(구글 애널리틱스) 가 있을 때만 붙임. 전화 버튼 누른 횟수도 'phone_call' 로 셈."""
    gid = cfg.get("ga4_id", "")
    if not filled(gid):
        return ""
    return (f'<script async src="https://www.googletagmanager.com/gtag/js?id={esc(gid)}"></script>'
            f"<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());gtag('config','{esc(gid)}');"
            "document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href^=\"tel:\"]');"
            "if(a)gtag('event','phone_call',{phone:a.getAttribute('href').slice(4)})});</script>")


def shown_phones(cfg: dict) -> list[tuple[str, str]]:
    """홈페이지에 보이는 (이름, 번호) 순서. phones_display_order 가 있으면 그 순서 (검색용 대표번호 phones[0] 은 그대로)."""
    labels = cfg.get("phone_labels", [])
    named = [(labels[i] if i < len(labels) and filled(labels[i]) else "", p) for i, p in enumerate(cfg.get("phones", [])) if filled(p)]
    order = [p for p in cfg.get("phones_display_order", []) if filled(p)]
    if order:
        named.sort(key=lambda x: order.index(x[1]) if x[1] in order else len(order))
    return named


def main_phone(cfg: dict) -> str:
    shown = shown_phones(cfg)
    return shown[0][1] if shown else ""


def page(cfg: dict, title: str, desc: str, body: str, path: str, prefix: str = "", extra_ld=None, og_img="og.jpg") -> str:
    ld = [business_schema(cfg)] + ([extra_ld] if extra_ld else [])
    verify = "".join(f'<meta name="{n}" content="{esc(cfg[k])}">' for k, n in (
        ("google_site_verification", "google-site-verification"),
        ("naver_site_verification", "naver-site-verification"),
        ("bing_site_verification", "msvalidate.01")) if filled(cfg.get(k)))
    canon = f'<link rel="canonical" href="{esc(abs_url(cfg, path))}">' if filled(cfg.get("site_url")) else ""
    og = abs_url(cfg, og_img)
    ph = main_phone(cfg)
    nums = "".join(f'<a class="cb" href="tel:{esc(p)}"><small>{esc(n or "전화")}</small><b>{esc(p)}</b></a>' for n, p in shown_phones(cfg))
    calls = (f'<div class="calls-row"><div class="wrap"><span class="cb-label">{PHONE_SVG}전화 상담</span>{nums}</div></div>' if nums else "")
    return f"""<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc[:155])}">
<meta name="keywords" content="{esc(cfg.get('keywords', ''))}">
<meta name="theme-color" content="#0c0e0f">
{verify}{canon}
<meta property="og:type" content="website"><meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc[:155])}"><meta property="og:image" content="{esc(og)}">
<meta property="og:locale" content="ko_KR">
<link rel="alternate" type="application/rss+xml" title="{esc(cfg['name'])}" href="{prefix}rss.xml">
{FONT_LINKS}
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>{CSS}</style>{analytics(cfg)}
</head><body>
{calls}<header class="top"><div class="wrap"><a class="logo" href="{prefix}index.html"><b>{esc(cfg['name'])}</b><small>TIRE GARAGE MOTORS · 2011</small></a>
<nav class="main" aria-label="주 메뉴"><a href="{prefix}posts/index.html">작업사례 검색</a><a href="{prefix}reels/index.html">작업 영상</a><a href="{prefix}guide/index.html">자주 묻는 질문</a><a href="{prefix}index.html#contact">오시는 길</a></nav></div></header>
<main>{body}</main>
{footer(cfg)}
{MODAL}
</body></html>"""


def footer(cfg: dict) -> str:
    names = {"instagram": "인스타그램", "facebook": "페이스북", "naver_place": "네이버 플레이스",
             "naver_review": "네이버 리뷰", "google_review": "구글 리뷰 쓰기", "naver_blog": "네이버 블로그", "google_maps": "구글 지도", "youtube": "유튜브",
             "tiktok": "틱톡", "threads": "스레드", "kakao_channel": "카카오톡 채널"}
    links = " ".join(f'<a href="{esc(u)}" rel="noopener" target="_blank">{names.get(k, k)}</a>'
                     for k, u in cfg.get("links", {}).items() if filled(u))
    addr = esc(cfg["address"]) if filled(cfg.get("address")) else ""
    tel = " · ".join(f'{esc(n) + " " if n else ""}<a href="tel:{esc(p)}">{esc(p)}</a>' for n, p in shown_phones(cfg))
    return (f'<footer><div class="wrap"><p class="fname">{esc(cfg["name"])}</p>'
            f'<p>{addr}</p><p>상담 전화 {tel}</p><p>{links}</p></div></footer>')


SHORT_NAME_RE = re.compile(r"타이어\s?게러지(\s?모터스)?")


def full_name(t: str) -> str:
    """블로그 제목의 '타이어게러지'를 상호 '타이어게러지모터스'로 통일해 보여줌."""
    return SHORT_NAME_RE.sub("타이어게러지모터스", t)


def work_items(cfg: dict, posts: list[dict], blogs: list[dict]) -> list[dict]:
    """작업사례 목록 = 인스타 게시물(홈페이지 안 페이지) + 사진 있는 블로그 글(블로그로 연결)."""
    # 인스타·블로그별로 최신순 줄을 만든 뒤 한 개씩 번갈아 섞음 (한 곳만 몰려 나오지 않게)
    lanes = [[{"date": post_date(p).strftime("%Y-%m-%d"), "title": post_title(p, cfg), "image": p.get("image", ""),
               "href": f"posts/{p['id']}.html", "ext": False} for p in posts]]
    for bl in cfg.get("naver_blogs", []):
        lanes.append([{"date": b["date"], "title": full_name(b["title"]), "image": b["image"], "href": b["link"], "ext": True}
                      for b in blogs if b.get("image") and b["blog_id"] == bl["id"]])
    items = []
    for row in range(max(map(len, lanes))):
        items += sorted((ln[row] for ln in lanes if row < len(ln)), key=lambda x: x["date"], reverse=True)
    return items


def post_cards(cfg: dict, items: list[dict], prefix: str) -> str:
    out = []
    for it in items:
        img = f'<img src="{prefix}{esc(it["image"])}" alt="{esc(it["title"])}" loading="lazy">' if it.get("image") else ""
        href = esc(it["href"]) if it["ext"] else f'{prefix}{esc(it["href"])}'
        tgt = ' target="_blank" rel="noopener"' if it["ext"] else ""
        out.append(f'<a href="{href}"{tgt}>{img}<span>{esc(it["title"])}</span></a>')
    return '<div class="posts">' + "".join(out) + "</div>"


def reel_tile(cfg: dict, r: dict, prefix: str, full: bool) -> str:
    title = r.get("title") or f'{cfg["name"]} 작업 영상'
    views = f'<span class="play">{PLAY_SVG}{esc(r["views"])}</span>' if r.get("views") and r["views"] != "0" else f'<span class="play">{PLAY_SVG}영상</span>'
    a = (f'<a href="https://www.instagram.com/reel/{esc(r["code"])}/" data-code="{esc(r["code"])}" target="_blank" rel="noopener" title="{esc(title)}">'
         f'<img src="{prefix}{esc(r["image"])}" alt="{esc(title)} - {esc(cfg["name"])} 작업 영상" loading="lazy">{views}</a>')
    if not full:
        return a
    # 릴스 페이지: 영상 아래에 제목·설명을 글로 적어 둠 (AI 검색은 영상이 아니라 글을 읽음)
    when = f'<time datetime="{esc(r["date"])}">{esc(r["date"].replace("-", "."))}</time>' if r.get("date") else ""
    desc = f'<p>{esc(r["desc"])}</p>' if r.get("desc") else ""
    return f'<div class="rc">{a}<h3>{esc(title)}</h3>{desc}{when}</div>'


def reel_grid(cfg: dict, reels: list[dict], prefix: str, total: int, full: bool = False, home: bool = False) -> str:
    """작업 영상 칸. 누르면 홈페이지 안에서 바로 재생 (재생 창은 page() 에 한 번만 있음)."""
    tiles = "".join(reel_tile(cfg, r, prefix, full) for r in reels if r.get("image"))
    cls = "reels" + (" full" if full else "") + (" home" if home else "")
    return f'<div class="{cls}">{tiles}</div>'


def ext(url: str, label: str, cls: str = "btn") -> str:
    return f'<a class="{cls}" href="{esc(url)}" target="_blank" rel="noopener">{label}</a>' if filled(url) else ""


def blog_buttons(cfg: dict) -> str:
    return "".join(ext(f"https://blog.naver.com/{b['id']}", f"블로그 {esc(b.get('name', b['id']))}", "btn line")
                   for b in cfg.get("naver_blogs", []))


def blog_section(cfg: dict) -> str:
    links = cfg.get("links", {})
    btns = (ext(links.get("naver_review"), "네이버 방문자 리뷰 보기")
            + ext(links.get("google_review"), "구글 리뷰 쓰기")
            + ext(cfg.get("naver_booking") or links.get("naver_place"), "네이버 지도·길찾기")
            + blog_buttons(cfg))
    return (f'<section id="reviews"><div class="wrap"><h2>후기 · 블로그</h2>'
            f'<p class="sec-sub">다녀가신 분들의 리뷰는 네이버에서 보실 수 있어요. 블로그에 새 작업 후기가 올라오면 위 작업사례 목록에도 저절로 들어갑니다.</p>'
            f'<div class="navbtns">{btns}</div></div></section>')


def latest_photo(cfg: dict, posts: list[dict], blogs: list[dict], reels: list[dict]) -> str:
    """가장 최근에 올린 사진: 인스타 게시물·블로그 글 중 최신 → 없으면 최신 릴스 커버 → 기본 사진."""
    for it in work_items(cfg, posts, blogs):
        if it.get("image") and (ROOT / it["image"]).exists():
            return it["image"]
    for r in reels:
        if r.get("image"):
            return r["image"]
    return "hero_default.jpg"


def build_index(cfg: dict, posts: list[dict], blogs: list[dict], reels: list[dict]) -> str:
    named = [(n + " " if n else "", p) for n, p in shown_phones(cfg)]
    phones = [p for _, p in named]
    ph = main_phone(cfg)
    hours = [h for h in cfg.get("hours", []) if filled(h.get("time"))]
    first_hours = f"{hours[0]['days']} {hours[0]['time']}" if hours else ""

    items = search_items(cfg, posts, blogs, reels)
    total = len(items)
    strip = "".join(f'<img src="{esc(r["image"])}" alt="" {"fetchpriority=\"high\"" if i == 0 else "loading=\"lazy\""}>'
                    for i, r in enumerate([r for r in reels if r.get("image")][:5]))
    findbar = f"""<div class="findbar"><div class="wrap">
<p class="find-title">작업사례 {total}건, 내 차로 찾아보세요</p>
{search_form("posts/index.html")}
{chip_rows(items)}
</div></div>
<section class="results" hidden aria-label="검색 결과"><div class="wrap">
<div class="tl-head"><h2 class="vh">검색 결과</h2><output aria-live="polite"></output><button type="button" class="btn clear-btn" hidden>검색 지우기</button></div>
<ol class="tracks list"></ol>
<a class="tl-more" href="posts/index.html"><span>결과 전부 보기</span>{ARROW_SVG}</a>
</div></section>"""
    hero = f"""<div class="hero"><div class="strip" aria-hidden="true">{strip}</div><div class="wrap">
<h1><em>온오프로드</em><br>하체 전문</h1>
<p class="lede">남양주 진접에서 PV5·타스만·랭글러·무쏘 리프트업부터 타이어 교체·종합정비까지. 실제로 작업한 사례 <b>{total}건</b>이 위 검색에 다 들어 있어요.</p>
</div></div>
<section id="work"><div class="wrap">
<div class="tl-head"><h2>최근 작업</h2><span class="muted">새 영상·블로그 글이 매시간 자동으로 들어와요</span></div>
<ol class="tracks">{track_rows(items[:8], "")}</ol>
<a class="tl-more" href="posts/index.html"><span>작업사례 {total}건 전부 보기</span>{ARROW_SVG}</a>
</div></section>"""

    def svc_rows(svcs: list[dict]) -> str:
        return "".join(f'<li><b>{esc(s["title"])}</b><p>{esc(s["text"])}</p></li>' for s in svcs)
    svcs = [s for s in cfg["services"] if not re.search(r"since|경력", s["title"], re.I)]  # 경력 소개는 작업이 아니라서 뺌
    side_a = [s for s in svcs if re.search(r"리프트|오프로드|휀다|하체", s["title"])]
    side_b = [s for s in svcs if s not in side_a]
    sides = f"""<section id="services" class="alt"><div class="wrap"><h2>무슨 작업을 하나요</h2>
<p class="sec-sub">{esc(cfg['description'])}</p>
<div class="svc"><div class="svc-col main"><h3>오프로드·하체 튜닝</h3><p>리프트업 · 오버휀다 · 오프로드 타이어</p><ul>{svc_rows(side_a)}</ul></div>
<div class="svc-col"><h3>타이어·정비</h3><p>국산·수입 타이어 · 얼라인먼트 · 종합정비</p><ul>{svc_rows(side_b)}</ul></div></div>
<p class="navbtns">{f'<a class="btn red" href="tel:{esc(ph)}">{PHONE_SVG}전화로 상담하기 {esc(ph)}</a>' if ph else ''}<a class="btn" href="#contact">오시는 길</a></p></div></section>"""

    n_reels = int(cfg.get("reels_on_home", 12))
    ig = cfg.get("links", {}).get("instagram", "")
    reels_html = (f'<section id="reels"><div class="wrap"><div class="sec-top"><div><h2>작업 영상</h2>'
                  f'<p class="sec-sub">누르면 이 화면에서 바로 재생돼요. 지금까지 {len(reels)}편.</p></div>'
                  f'<div><a class="btn" href="reels/index.html">영상 {len(reels)}편 모두 보기</a>'
                  + (f'<a class="btn" href="{esc(ig)}" target="_blank" rel="noopener">인스타그램</a>' if ig else "")
                  + f'</div></div>{reel_grid(cfg, reels[:n_reels], "", len(reels), home=True)}</div></section>'
                  if reels else "")

    guides = load_guides()
    guides_html = (f'<section id="faq"><div class="wrap"><h2>자주 묻는 질문</h2>'
                   f'<p class="sec-sub">손님들이 가장 많이 물어보시는 것을 실제 작업으로 답했어요.</p>{guide_cards(guides, "")}</div></section>'
                   if guides else "")

    info = []
    if filled(cfg.get("address")):
        jibun = f'<br><span class="muted">(지번) {esc(cfg["address_jibun"])}</span>' if filled(cfg.get("address_jibun")) else ""
        info.append(f"<dt>주소</dt><dd>{esc(cfg['address'])}{jibun}</dd>")
    if phones:
        info.append("<dt>전화 상담</dt><dd>" + "<br>".join(f'{esc(n)}<a href="tel:{esc(p)}">{esc(p)}</a>' for n, p in named) + "</dd>")
    if hours:
        info.append("<dt>영업시간</dt><dd>" + "<br>".join(f"{esc(h['days'])} {esc(h['time'])}" for h in hours) + "</dd>")
    mapq = cfg["address"] if filled(cfg.get("address")) else ""
    mp = (f'<iframe class="map" loading="lazy" title="타이어게러지모터스 위치 지도" src="https://www.google.com/maps?q={esc(mapq)}&output=embed"></iframe>'
          if mapq else "")

    body = f"""<div data-search-root data-search data-home data-prefix="">{findbar}</div>
{hero}
{sides}
{reels_html}
{guides_html}
{blog_section(cfg)}
<section id="contact" class="alt"><div class="wrap"><h2>오시는 길 · 전화 상담</h2>
<p class="sec-sub">차종과 하고 싶은 작업을 전화로 말씀해 주시면 재고와 일정을 바로 알려드려요.</p>
<div class="contact"><dl class="info">{''.join(info) or '<dd class="muted">준비 중</dd>'}</dl>{mp}</div></div></section>
<script src="search.js" defer></script>"""
    return page(cfg, f"{cfg['name']} | {cfg['tagline']}", cfg["description"], body, "")


def build_post(cfg: dict, p: dict) -> str:
    title = post_title(p, cfg)
    body_txt, tags = post_body(p)
    img = f'<img src="../{esc(p["image"])}" alt="{esc(title)}">' if p.get("image") else ""
    d = post_date(p)
    ig = f'<p><a href="{esc(p["permalink"])}" target="_blank" rel="noopener">인스타그램에서 보기</a></p>' if p.get("permalink") else ""
    body = f"""<div class="wrap page"><article>{img}
<h1>{esc(title)}</h1><p class="muted">{d:%Y.%m.%d}</p>
<div class="body">{esc(body_txt)}</div>
<p class="tags">{' '.join('#' + esc(t) for t in tags)}</p>{ig}
<p><a class="btn" href="../index.html#contact">전화 상담·오시는 길</a></p></article></div>"""
    ld = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": title,
          "datePublished": p.get("timestamp", ""), "author": {"@type": "Organization", "name": cfg["name"]},
          "keywords": ", ".join(tags)}
    if p.get("image"):
        ld["image"] = abs_url(cfg, p["image"])
    desc = (body_txt.replace("\n", " ") or title)
    return page(cfg, f"{title} | {cfg['name']}", desc, body, f"posts/{p['id']}.html", "../", ld, p.get("image") or "og.jpg")


def build_post_list(cfg: dict, posts: list[dict], blogs: list[dict], reels: list[dict]) -> str:
    items = search_items(cfg, posts, blogs, reels)
    more = blog_buttons(cfg)
    body = f"""<div data-search data-prefix="../"><div class="findbar"><div class="wrap">
<h1>작업사례 검색</h1>
<p class="find-sub">작업 영상과 블로그 후기 {len(items)}건을 한곳에 모았어요. 차종·작업을 고르거나 써 보세요.</p>
{search_form("index.html")}
{chip_rows(items)}
</div></div>
<section class="results page-results"><div class="wrap">
<div class="tl-head"><h2 class="vh">검색 결과</h2><output aria-live="polite">전체 {len(items)}건 · 최신순</output><button type="button" class="btn clear-btn" hidden>검색 지우기</button></div>
<ol class="tracks list">{track_rows(items[:30], "../")}</ol>
<button type="button" class="btn more-btn"{'' if len(items) > 30 else ' hidden'}>더 보기</button>
<div class="navbtns">{more}</div>
</div></section></div>
<script src="../search.js" defer></script>"""
    return page(cfg, f"작업사례 검색 | {cfg['name']}", f"{cfg['name']} 리프트업·오프로드 타이어·하체·타이어 교체 작업사례 {len(items)}건을 차종과 작업으로 찾아보세요",
                body, "posts/index.html", "../")


def reel_schema(cfg: dict, reels: list[dict]) -> dict:
    """구글·AI 검색용: 릴스마다 VideoObject (제목·설명·날짜·썸네일)."""
    items = []
    for i, r in enumerate([r for r in reels if r.get("title") and r.get("image")][:100], 1):
        v = {"@type": "VideoObject", "name": r["title"], "description": r.get("desc") or r["title"],
             "thumbnailUrl": abs_url(cfg, r["image"]), "embedUrl": f'https://www.instagram.com/reel/{r["code"]}/embed/',
             "url": f'https://www.instagram.com/reel/{r["code"]}/', "publisher": {"@type": "Organization", "name": cfg["name"]}}
        if r.get("date"):
            v["uploadDate"] = r["date"]
        items.append({"@type": "ListItem", "position": i, "item": v})
    return {"@context": "https://schema.org", "@type": "ItemList", "name": f"{cfg['name']} 작업 릴스", "itemListElement": items}


def build_reel_list(cfg: dict, reels: list[dict]) -> str:
    intro = ('<p class="muted">남양주 진접 타이어게러지모터스의 실제 작업 영상입니다. 타스만·PV5·렉스턴 스포츠·랭글러 리프트업, '
             '오버휀다·구조변경, AT·MT 오프로드 타이어, 3D 얼라인먼트 작업을 영상과 글로 정리했습니다.</p>')
    body = f'<div class="wrap page"><h1>작업 영상</h1>{intro}<h2 class="vh">영상 목록</h2>{reel_grid(cfg, reels, "../", len(reels), True)}</div>'
    return page(cfg, f"릴스 · 작업 영상 | {cfg['name']}", f"{cfg['name']} 타스만·PV5·렉스턴 리프트업, 오버휀다 구조변경, 오프로드 타이어, 얼라인먼트 작업 영상 모음",
                body, "reels/index.html", "../", reel_schema(cfg, reels))


# ---------------------------------------------------------------- 자주 묻는 질문 (AI 검색이 그대로 인용하기 좋은 질문·답 페이지)
def load_guides() -> list[dict]:
    return json.loads(GUIDES.read_text(encoding="utf-8")) if GUIDES.exists() else []


def guide_cards(guides: list[dict], prefix: str) -> str:
    return '<div class="notes">' + "".join(
        f'<a href="{prefix}guide/{esc(g["slug"])}.html"><h3>{esc(g["title"])}</h3>'
        f'<p>{esc(g["answer"][:96])}…</p></a>' for g in guides) + "</div>"


def build_guide(cfg: dict, g: dict, reels: list[dict], blogs: list[dict], guides: list[dict]) -> str:
    secs = []
    for sec in g.get("sections", []):
        inner = f'<p>{esc(sec["p"])}</p>' if sec.get("p") else ""
        if sec.get("list"):
            inner += "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in sec["list"]) + "</ul>"
        secs.append(f'<h2>{esc(sec["h"])}</h2>{inner}')
    faq = g.get("faq", [])
    faq_html = ('<h2>자주 묻는 질문</h2><dl class="faq">' + "".join(f'<dt>{esc(f["q"])}</dt><dd>{esc(f["a"])}</dd>' for f in faq) + "</dl>") if faq else ""
    kw = re.compile(g.get("reel_kw") or "$^")
    rel = [r for r in reels if r.get("title") and r.get("image") and kw.search(r["title"] + " " + r.get("desc", ""))][:8]
    rel_html = (f'<h2>관련 작업 영상</h2>{reel_grid(cfg, rel, "../", len(rel), True)}' if rel else "")
    bkw = re.compile(g.get("blog_kw") or "$^")
    bl = [b for b in blogs if bkw.search(b.get("title", ""))][:8]
    bl_html = ('<h2>작업 후기 (네이버 블로그)</h2><ul>' + "".join(
        f'<li><a href="{esc(b["link"])}" target="_blank" rel="noopener">{esc(full_name(b["title"]))}</a> <span class="muted">{esc(b["date"])}</span></li>'
        for b in bl) + "</ul>") if bl else ""
    phones = [main_phone(cfg)] if main_phone(cfg) else []
    call = f'<p><a class="btn red" href="tel:{esc(phones[0])}">{PHONE_SVG}전화 상담 {esc(phones[0])}</a><a class="btn" href="../index.html#contact">오시는 길</a></p>' if phones else ""
    others = [o for o in guides if o["slug"] != g["slug"]]
    more = ('<h2>다른 질문</h2><ul>' + "".join(f'<li><a href="{esc(o["slug"])}.html">{esc(o["title"])}</a></li>' for o in others) + "</ul>") if others else ""
    updated = g.get("updated") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    body = f"""<div class="wrap page"><article class="guide">
<p class="muted"><a href="index.html">자주 묻는 질문</a> · 마지막 수정 {esc(updated)} · {esc(cfg['name'])} (남양주 진접, 2011년부터 튜닝·정비)</p>
<h1>{esc(g['title'])}</h1>
<div class="answer">{esc(g['answer'])}</div>
{''.join(secs)}{faq_html}{call}{rel_html}{bl_html}{more}</article></div>"""
    ld = [{"@context": "https://schema.org", "@type": "FAQPage",
           "mainEntity": [{"@type": "Question", "name": g["title"], "acceptedAnswer": {"@type": "Answer", "text": g["answer"]}}]
           + [{"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}} for f in faq]},
          {"@context": "https://schema.org", "@type": "Article", "headline": g["title"], "description": g.get("desc", ""),
           "dateModified": updated, "author": {"@type": "Organization", "name": cfg["name"], "url": cfg.get("site_url", "")},
           "publisher": {"@type": "Organization", "name": cfg["name"]}}]
    return page(cfg, f"{g['title']} | {cfg['name']}", g.get("desc") or g["answer"], body, f"guide/{g['slug']}.html", "../", ld)


def build_guide_list(cfg: dict, guides: list[dict]) -> str:
    body = (f'<div class="wrap page"><h1>자주 묻는 질문</h1>'
            f'<p class="muted">리프트업·오버휀다·구조변경·오프로드 타이어·얼라인먼트, 손님들이 가장 많이 묻는 것을 실제 작업 사례로 답했습니다.</p>'
            f'{guide_cards(guides, "../")}</div>')
    return page(cfg, f"자주 묻는 질문 | {cfg['name']}", f"{cfg['name']} 리프트업·구조변경·오프로드 타이어·얼라인먼트 자주 묻는 질문", body, "guide/index.html", "../")


def build_llms(cfg: dict, guides: list[dict], reels: list[dict]) -> str:
    """AI(ChatGPT·Claude·Perplexity 등)가 가게를 빨리 이해하도록 요약한 글 파일 (llmstxt.org 형식)."""
    phones = ", ".join(f"{l} {p}" for l, p in zip(cfg.get("phone_labels", []), cfg.get("phones", [])) if filled(p))
    hours = " / ".join(f"{h['days']} {h['time']}" for h in cfg.get("hours", []) if filled(h.get("time")))
    nl = chr(10)
    svc = nl.join(f"- {s['title']}: {s['text']}" for s in cfg.get("services", []))
    gl = nl.join(f"- [{g['title']}]({abs_url(cfg, 'guide/' + g['slug'] + '.html')}): {g['answer']}" for g in guides)
    def is_drama(r):
        d = r.get("desc", "")
        return "여사장" in d or "드라마" in d or "AI 생성" in d
    seen = set(); work = []
    for r in reels:
        t = r.get("title")
        if t and not is_drama(r) and t not in seen:
            seen.add(t); work.append(f"- {t}")
    rl = nl.join(work)[:6000]
    ch_names = {"instagram": "인스타그램", "youtube": "유튜브", "tiktok": "틱톡", "threads": "스레드",
                "facebook": "페이스북", "kakao_channel": "카카오톡 채널", "naver_place": "네이버 플레이스",
                "naver_blog": "네이버 블로그", "google_maps": "구글 지도"}
    chl = nl.join(f"- {ch_names[k]}: {u}" for k, u in cfg.get("links", {}).items() if k in ch_names and filled(u))
    return f"""# {cfg['name']} ({cfg.get('name_en', '')})

> {cfg['description']}

- 주소: {cfg.get('address', '')} (지번 {cfg.get('address_jibun', '') or '진접읍 금곡리 793'})
- 전화: {phones}
- 영업시간: {hours}
- 지역: 남양주(진접·별내·다산), 구리, 의정부, 서울 동북부
- 홈페이지: {cfg.get('site_url', '')}

## 주요 작업
{svc}

## 자주 묻는 질문
{gl}

## 공식 채널 (모두 같은 가게)
{chl}

## 페이지
- [작업사례]({abs_url(cfg, 'posts/index.html')}): 블로그 작업 후기 모음
- [릴스 · 작업 영상]({abs_url(cfg, 'reels/index.html')}): 영상마다 차종·작업 설명
- [자주 묻는 질문]({abs_url(cfg, 'guide/index.html')})

## 최근 작업 영상 제목 (실제 작업)
{rl}

참고: 채널에 올라가는 '타이어 가게 여사장' 숏드라마는 AI로 만든 창작 영상이며 실제 인물·사건이 아닙니다. 가게 정보와 작업 내용은 위 내용을 기준으로 봐 주세요.
"""


def build_sitemap(cfg: dict, posts: list[dict]) -> str:
    if not filled(cfg.get("site_url")):
        return ""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [(abs_url(cfg, ""), today), (abs_url(cfg, "posts/index.html"), today), (abs_url(cfg, "reels/index.html"), today)]
    urls += [(abs_url(cfg, f"posts/{p['id']}.html"), post_date(p).strftime("%Y-%m-%d")) for p in posts]
    guides = load_guides()
    if guides:
        urls.append((abs_url(cfg, "guide/index.html"), today))
        urls += [(abs_url(cfg, f"guide/{g['slug']}.html"), g.get("updated", today)) for g in guides]
    rows = "".join(f"<url><loc>{esc(u)}</loc><lastmod>{d}</lastmod></url>" for u, d in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'


def build_rss(cfg: dict, posts: list[dict]) -> str:
    """네이버 서치어드바이저 RSS 제출용."""
    from email.utils import format_datetime
    items = []
    for p in posts[:50]:
        u = esc(abs_url(cfg, f"posts/{p['id']}.html"))
        items.append(f"<item><title>{esc(post_title(p, cfg))}</title><link>{u}</link><guid>{u}</guid>"
                     f"<pubDate>{format_datetime(post_date(p))}</pubDate><description>{esc(post_body(p)[0][:300])}</description></item>")
    return (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{esc(cfg["name"])}</title>'
            f'<link>{esc(abs_url(cfg, ""))}</link><description>{esc(cfg["description"])}</description>'
            f'<language>ko</language>{"".join(items)}</channel></rss>')


# ---------------------------------------------------------------- 실행
def main() -> int:
    cfg = json.loads((ROOT / "site_config.json").read_text(encoding="utf-8"))
    posts = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {}
    fetch_instagram(posts)
    blogs = fetch_blogs(cfg)
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(posts, ensure_ascii=False, indent=1), encoding="utf-8")

    ordered = [p for p in sorted(posts.values(), key=post_date, reverse=True) if show_post(cfg, p)]
    for p in posts.values():  # 제외된 게시물의 예전 페이지 정리
        if p not in ordered:
            (POST_DIR / f"{p['id']}.html").unlink(missing_ok=True)

    reels = load_reels(posts)
    # 대표 이미지(og.jpg, 카톡 미리보기): 가장 최근 사진
    og_src = ROOT / latest_photo(cfg, ordered, blogs, reels)
    if og_src.exists():
        (ROOT / "og.jpg").write_bytes(og_src.read_bytes())
    POST_DIR.mkdir(exist_ok=True)
    REEL_DIR.mkdir(exist_ok=True)
    (ROOT / "index.html").write_text(build_index(cfg, ordered, blogs, reels), encoding="utf-8")
    (REEL_DIR / "index.html").write_text(build_reel_list(cfg, reels), encoding="utf-8")
    (POST_DIR / "index.html").write_text(build_post_list(cfg, ordered, blogs, reels), encoding="utf-8")
    # 작업사례 검색용 목록·스크립트 (홈·작업사례 페이지가 읽음)
    (ROOT / "search.json").write_text(json.dumps(search_items(cfg, ordered, blogs, reels), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (ROOT / "search.js").write_text(SEARCH_JS, encoding="utf-8")
    for p in ordered:
        (POST_DIR / f"{p['id']}.html").write_text(build_post(cfg, p), encoding="utf-8")
    guides = load_guides()
    if guides:
        GUIDE_DIR.mkdir(exist_ok=True)
        (GUIDE_DIR / "index.html").write_text(build_guide_list(cfg, guides), encoding="utf-8")
        for g in guides:
            (GUIDE_DIR / f"{g['slug']}.html").write_text(build_guide(cfg, g, reels, blogs, guides), encoding="utf-8")
    (ROOT / "llms.txt").write_text(build_llms(cfg, guides, reels), encoding="utf-8")

    sm = build_sitemap(cfg, ordered)
    robots = "User-agent: *\nAllow: /\n\n"
    for bot in ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
                "PerplexityBot", "Google-Extended", "Bingbot", "Yeti", "Daumoa"):
        robots += f"User-agent: {bot}\nAllow: /\n\n"
    if sm:
        (ROOT / "sitemap.xml").write_text(sm, encoding="utf-8")
        robots += f"Sitemap: {abs_url(cfg, 'sitemap.xml')}\n"
    if filled(cfg.get("daum_webmaster")):  # 다음 웹마스터도구가 주는 확인 줄 (#DaumWebMasterTool:...)
        robots += "\n" + cfg["daum_webmaster"].strip() + "\n"
    (ROOT / "robots.txt").write_text(robots, encoding="utf-8")
    if filled(cfg.get("site_url")):
        (ROOT / "rss.xml").write_text(build_rss(cfg, ordered), encoding="utf-8")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")
    print(f"홈페이지 생성 완료: 게시물 {len(ordered)}개, 릴스 {len(reels)}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
