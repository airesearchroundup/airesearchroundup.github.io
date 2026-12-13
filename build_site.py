"""Static site generator for the AI Research Roundup website.

Inputs: data/episodes.json, data/transcripts.json (optional), config.json.
Output: an allowlisted folder (default site/) with episode pages, topic hubs, monthly archive,
about/privacy pages, XML and text sitemaps (indexable pages only), robots.txt and feed.xml.
Usage: python build_site.py [--out site] [--config config.json]
Pure standard library so it runs unchanged in GitHub Actions.
"""
import argparse
import datetime as dt
import hashlib
import html
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
E = html.escape
PAPER_PLAYLISTS = {"Huggingface trending papers", "Trending on X"}
SOURCE_PLAYLISTS = PAPER_PLAYLISTS | {"ICLR papers"}
PER_PAGE = 60
PULSE_PLAYLIST = "The AI Pulse on X"
HUES = [222, 268, 190, 152, 32, 340, 12, 200, 290, 48, 168, 236, 310, 100, 18, 255, 130]
LOGO = ('<svg class="logo" viewBox="0 0 32 32" aria-hidden="true"><defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#5b8cff"/><stop offset="1" stop-color="#a45bff"/></linearGradient></defs>'
        '<rect width="32" height="32" rx="9" fill="url(#lg)"/><circle cx="11" cy="12" r="2.6" fill="#fff"/>'
        '<circle cx="21" cy="12" r="2.6" fill="#fff" opacity=".75"/><circle cx="16" cy="21" r="2.6" fill="#fff" opacity=".9"/>'
        '<path d="M11 12L21 12L16 21Z" fill="none" stroke="#fff" stroke-width="1.4" opacity=".6"/></svg>')


# ---------- helpers ----------
PULSE_TITLE = re.compile(r"^[A-Z][a-z]{2,4}\.? \d{1,2}, '\d\d:")


def safe_url(u):
    """Only public web links reach the site (a local file path once slipped into transcripts.json)."""
    return u if isinstance(u, str) and re.match(r"https?://[^\s<>\"]+$", u) else None


def ld_json(obj):
    """JSON for a <script> block; '<' escaped so no value can close the script element."""
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def slugify(s, n=70):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:n].rstrip("-") or "episode"


def iso_duration_to_text(d):
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return ""
    h, mi, s = (int(x or 0) for x in m.groups())
    return f"{h}:{mi:02d}:{s:02d}" if h else f"{mi}:{s:02d}"


URL_RE = re.compile(r"https?://[^\s<>()\"']+")


def parse_description(desc):
    """Split the YouTube description into summary text, paper title, paper url and resource links."""
    paper_title = None
    m = re.search(r"discusses the paper:\s*['‘“\"](.+?)['’”\"]\s", desc)
    if m:
        paper_title = m.group(1).strip()
    body = desc
    links = []
    for label, url in re.findall(r"^-\s*([^:\n]{2,40}):\s*(https?://\S+)", desc, flags=re.M):
        links.append((label.strip(), url.strip()))
    body = re.split(r"\n\s*Resources:\s*\n", body)[0]
    paper_url = None
    pm = re.search(r"Paper URL:\s*(https?://\S+)", body)
    if pm:
        paper_url = pm.group(1).rstrip(".,")
        body = body[: pm.start()] + body[pm.end():]
    body = re.sub(r"(?:\s*#[\w-]+)+\s*$", "", body.strip())
    body = re.sub(r"^In this AI Research Roundup episode, Alex discusses the paper:\s*['‘“\"].+?['’”\"]\s*", "", body)
    body = re.sub(r"\s*#[\w-]+", "", body).strip()
    return body, paper_title, paper_url, links


def fmt_date(iso):
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def arxiv_id(url):
    if not isinstance(url, str):
        return None
    m = re.fullmatch(
        r"https?://(?:www\.)?arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})"
        r"(?:v\d+)?(?:\.pdf)?(?:[?#][^\s]*)?",
        url,
        flags=re.I,
    )
    return m.group(1) if m else None


def paragraphs(text):
    parts = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    return "".join(f"<p>{E(p)}</p>" for p in parts)


def linkify_paragraphs(text):
    out = []
    for p in [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]:
        esc = E(p)
        esc = URL_RE.sub(lambda m: f'<a href="{m.group(0)}" rel="nofollow noopener">{m.group(0)}</a>', esc)
        out.append(f"<p>{esc}</p>")
    return "".join(out)


# ---------- site model ----------
class Site:
    def __init__(self, cfg, data, transcripts, out, infographics):
        self.cfg, self.out = cfg, out
        self.base_url = cfg["base_url"].rstrip("/")
        self.base_path = cfg.get("base_path", "").rstrip("/")
        self.style_version = hashlib.sha256((HERE / "assets" / "style.css").read_bytes()).hexdigest()[:12]
        self.playlists = {p["id"]: p for p in data["playlists"]}
        for i, p in enumerate(sorted(self.playlists.values(), key=lambda p: p["title"])):
            p["slug"] = slugify(p["title"])
            p["hue"] = HUES[i % len(HUES)]
        self.transcripts = transcripts
        self.infographics = infographics
        seen = set()  # one page per video ID (the uploads playlist can list a video twice)
        self.episodes = [e for e in data["episodes"] if not (e["id"] in seen or seen.add(e["id"]))]
        self.channel_url = cfg["channel_url"]
        today = dt.datetime.now(dt.timezone.utc)
        # fixed floor: once a recent episode is indexable it stays indexable (no rolling de-indexing)
        recent_cut = cfg.get("index_since") or (today - dt.timedelta(days=90)).date().isoformat()
        top_ids = {e["id"] for e in sorted(self.episodes, key=lambda e: -e.get("views", 0))[: cfg.get("index_top_n", 300)]}
        for e in self.episodes:
            e["path"] = f"/episodes/{e['id']}/"  # keyed on the video ID: title edits never break links
            desc = e.get("description", "")
            # The line appended to YouTube is redundant on its own episode page.
            backlink = f"Episode page: {self.abs(e['path'])}"
            desc = "\n".join(line for line in desc.splitlines() if line != backlink)
            body, ptitle, purl, links = parse_description(desc)
            t = transcripts.get(e["id"], {})
            brief = t.get("brief")
            e["summary"] = re.sub(r"\n*Paper URL: Local PDF:[^\n]*", "", body or "").strip()
            e["paper_title"] = ptitle
            e["paper_url"] = safe_url(purl) or (None if brief else safe_url(t.get("paper_url")))
            e["links"] = [(l, u) for l, u in links if safe_url(u)]
            e["transcript"] = t.get("text")
            e["indexable"] = bool(e["transcript"]) and (e["published"] >= recent_cut or e["id"] in top_ids)
            e["topics"] = [pid for pid in e.get("playlists", []) if pid in self.playlists]
            e["primary"] = next((p for p in e["topics"] if self.playlists[p]["title"] not in SOURCE_PLAYLISTS),
                                e["topics"][0] if e["topics"] else None)
            e["pulse"] = any(self.playlists[p]["title"] == PULSE_PLAYLIST for p in e["topics"]) or bool(PULSE_TITLE.match(e["title"]))
            e["arxiv"] = arxiv_id(e["paper_url"])
            e["brief"] = None
            if brief and not e["pulse"]:
                paper_title = brief["paper_title"]
                titles_match = ptitle and re.sub(r"[^\w]", "", ptitle.casefold()) == re.sub(
                    r"[^\w]", "", paper_title.casefold()
                )
                if brief.get("arxiv_id") and e["paper_url"]:
                    matches = brief["arxiv_id"] == e["arxiv"]
                else:
                    matches = titles_match or (not ptitle and not e["paper_url"])
                if matches:
                    e["brief"] = brief
                    e["paper_title"] = paper_title
            # The public RSS feed has descriptions but no playlist membership yet.
            e["paper"] = (bool(ptitle or purl or re.search(r"(?m)^\s*Paper URL:\s*Local PDF:", body or ""))
                          or any(self.playlists[p]["title"] in PAPER_PLAYLISTS for p in e["topics"]))
        self.by_playlist = defaultdict(list)
        for e in self.episodes:  # episodes are newest first
            for pid in e["topics"]:
                self.by_playlist[pid].append(e)
        self.sitemap = []

    def url(self, path):
        return self.base_path + path

    def abs(self, path):
        return self.base_url + self.base_path + path

    def write(self, path, content):
        f = self.out / path.lstrip("/")
        if path.endswith("/"):
            f = f / "index.html"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8")

    # ---------- layout ----------
    def page(self, path, title, description, body, *, index=True, jsonld=None, og_image=None, og_type="website", lastmod=None):
        canonical = self.abs(path)
        if index:
            self.sitemap.append((canonical, (lastmod or self.episodes[0]["published"])[:10]))
        robots = "index,follow" if index else "noindex,follow"
        ld = "".join(f'<script type="application/ld+json">{ld_json(j)}</script>' for j in (jsonld or []))
        verify = self.cfg.get("google_site_verification")
        verify_tag = f'<meta name="google-site-verification" content="{E(verify)}">' if verify else ""
        og_img = og_image or self.abs("/assets/og.png")
        name = self.cfg["site_name"]
        full_title = title if title == name else f"{title} | {name}"
        nav = "".join(f'<a href="{self.url(p)}">{E(t)}</a>' for p, t in
                      [("/", "Latest"), ("/topics/", "Topics"), ("/search/", "Search"), ("/about/", "About")])
        return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(full_title)}</title><meta name="description" content="{E(description[:300])}">
<link rel="canonical" href="{canonical}"><meta name="robots" content="{robots}">{verify_tag}
<meta property="og:site_name" content="{E(name)}"><meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(description[:300])}"><meta property="og:url" content="{canonical}">
<meta property="og:type" content="{og_type}"><meta property="og:image" content="{og_img}">
<meta name="twitter:card" content="summary_large_image">
<link rel="alternate" type="application/rss+xml" title="{E(name)}" href="{self.abs('/feed.xml')}">
<link rel="icon" href="{self.url('/favicon.ico')}" sizes="any">
<link rel="icon" href="{self.url('/assets/favicon.svg')}" type="image/svg+xml">
<link rel="stylesheet" href="{self.url('/assets/style.css')}?v={self.style_version}">{ld}</head>
<body><header class="top"><div class="wrap"><a class="brand" href="{self.url('/')}">{LOGO}<span>{E(name)}</span></a>
<nav>{nav}<a class="sub" href="{self.channel_url}?sub_confirmation=1">Subscribe</a></nav></div></header>
<main class="wrap">{body}</main>
<footer class="foot"><div class="wrap cols">
<div><a class="brand" href="{self.url('/')}">{LOGO}<span>{E(name)}</span></a>
<p class="muted">New AI research papers explained in under five minutes: the problem, the method, the results and the limits.</p></div>
<div><h3>Explore</h3><a href="{self.url('/')}">Latest</a><a href="{self.url('/topics/')}">Topics</a><a href="{self.url('/archive/')}">Archive</a><a href="{self.url('/about/')}">About</a></div>
<div><h3>Follow</h3><a href="{self.channel_url}?sub_confirmation=1">YouTube</a>{''.join(f'<a href="{E(u)}" rel="me">{E(l)}</a>' for l, u in self.cfg.get('follow_links', []))}<a href="{self.abs('/feed.xml')}">RSS feed</a><a href="{self.url('/privacy/')}">Privacy</a></div>
</div><p class="wrap muted small">Presenter Alex is an AI-generated voice and avatar. Summaries are AI-assisted; check the paper for details.</p></footer>
<script src="{self.url('/assets/site.js')}" defer></script></body></html>"""

    def chip(self, pid):
        if not pid:
            return ""
        p = self.playlists[pid]
        short = re.split(r"[,&]| and ", p["title"])[0].strip() if len(p["title"]) > 22 else p["title"]
        return f'<span class="chip" style="--h:{p["hue"]}">{E(short)}</span>'

    def card(self, e, *, show_topic=True):
        thumb = f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg"
        dur = iso_duration_to_text(e["duration"])
        hue = self.playlists[e["primary"]]["hue"] if e["primary"] else 222
        topic = self.chip(e["primary"]) if show_topic else ""
        return (f'<li class="card" style="--h:{hue}"><a href="{self.url(e["path"])}"><span class="thumb">'
                f'<img loading="lazy" src="{thumb}" alt="" width="320" height="180">{f"<span class=dur>{dur}</span>" if dur else ""}</span>'
                f'<span class="body">{topic}<span class="t">{E(e["title"])}</span>'
                f'<span class="meta">{fmt_date(e["published"])}</span></span></a></li>')

    def cards(self, eps, *, show_topic=True):
        return '<ul class="cards">' + "".join(self.card(e, show_topic=show_topic) for e in eps) + "</ul>"

    def ordered_topics(self):
        return sorted(self.playlists.items(), key=lambda kv: (kv[1]["title"] in SOURCE_PLAYLISTS, -len(self.by_playlist[kv[0]])))

    def topic_tiles(self):
        tiles = []
        for pid, p in self.ordered_topics():
            eps = self.by_playlist[pid]
            if not eps:
                continue
            thumbs = "".join(f'<img loading="lazy" src="https://i.ytimg.com/vi/{x["id"]}/mqdefault.jpg" alt="" width="160" height="90">'
                             for x in eps[:3])
            tiles.append(f'<li class="tile" style="--h:{p["hue"]}"><a href="{self.url("/topics/" + p["slug"] + "/")}">'
                         f'<span class="stack">{thumbs}</span><span class="tt">{E(p["title"])}</span>'
                         f'<span class="tc">{len(eps):,} episodes · latest {fmt_date(eps[0]["published"])}</span></a></li>')
        return '<ul class="tiles">' + "".join(tiles) + "</ul>"

    def pager(self, base, page, pages):
        if pages <= 1:
            return ""
        links = []
        if page > 1:
            links.append(f'<a href="{self.url(base if page == 2 else f"{base}page/{page - 1}/")}">← Newer</a>')
        links.append(f"<span>Page {page} of {pages}</span>")
        if page < pages:
            links.append(f'<a href="{self.url(f"{base}page/{page + 1}/")}">Older →</a>')
        return '<nav class="pager">' + " ".join(links) + "</nav>"

    # ---------- pages ----------
    def build_episode(self, e, idx_in_topic):
        name = self.cfg["site_name"]
        watch = f"https://www.youtube.com/watch?v={e['id']}"
        desc = (e["summary"] or e["title"]).replace("\n", " ")
        ptitle = e["paper_title"] or e["title"]
        topics_html = " ".join(f'<a class="tag" href="{self.url("/topics/" + self.playlists[p]["slug"] + "/")}">{E(self.playlists[p]["title"])}</a>' for p in e["topics"])
        links = []
        links += [f'<a href="{E(u)}" rel="nofollow noopener">{E(l)}</a>' for l, u in e["links"]]
        links.append(f'<a href="{watch}">Watch on YouTube</a>')
        # related: same topical playlist, nearest in time
        topical = [p for p in e["topics"] if self.playlists[p]["title"] not in SOURCE_PLAYLISTS] or e["topics"]
        related = []
        if topical:
            lst = self.by_playlist[topical[0]]
            i = idx_in_topic.get((topical[0], e["id"]), 0)
            related = [x for x in lst[max(0, i - 3): i + 4] if x["id"] != e["id"]][:6]
        transcript = ""
        if e["transcript"]:
            transcript = f'<section class="transcript"><h2>Transcript</h2>{paragraphs(e["transcript"])}</section>'
        video_ld = {
            "@context": "https://schema.org", "@type": "VideoObject", "name": e["title"],
            "description": desc[:1000] or e["title"],
            "thumbnailUrl": [f"https://i.ytimg.com/vi/{e['id']}/maxresdefault.jpg", f"https://i.ytimg.com/vi/{e['id']}/hqdefault.jpg"],
            "uploadDate": e["published"],
            "embedUrl": f"https://www.youtube-nocookie.com/embed/{e['id']}", "url": self.abs(e["path"]),
            "publisher": {"@type": "Organization", "name": name, "url": self.abs("/")},
        }
        if e["duration"]:
            video_ld["duration"] = e["duration"]
        if e["paper_url"]:
            video_ld["about"] = {"@type": "ScholarlyArticle", "name": ptitle, "sameAs": e["paper_url"]}
        crumbs = [("Home", "/")]
        if e["topics"]:
            p0 = self.playlists[topical[0]]
            crumbs.append((p0["title"], f"/topics/{p0['slug']}/"))
        crumbs.append((e["title"], e["path"]))
        crumb_ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": self.abs(p)} for i, (n, p) in enumerate(crumbs)]}
        crumb_html = " › ".join(f'<a href="{self.url(p)}">{E(n)}</a>' for n, p in crumbs[:-1])
        hue = self.playlists[e["primary"]]["hue"] if e["primary"] else 222
        paper_box = ""
        if e["paper_title"] or e["paper_url"]:
            arx = f'<span class="muted">arXiv {E(e["arxiv"])}</span>' if e["arxiv"] else ""
            read = f'<a class="btn" href="{E(e["paper_url"])}" rel="noopener">Read the paper</a>' if e["paper_url"] else ""
            paper_box = f'<div class="paperbox"><span class="label">The paper</span><strong>{E(ptitle)}</strong>{arx}{read}</div>'
        infographic = ""
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", e["id"]):
            source = self.infographics / f"{e['id']}.jpg"
            if source.is_file():
                image_path = e["path"] + "infographic.jpg"
                image_out = self.out / image_path.lstrip("/")
                image_out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, image_out)
                image_url = E(self.url(image_path))
                infographic = (
                    '<section class="episode-infographic" aria-labelledby="episode-infographic-title">'
                    f'<a class="infographic-image" href="{image_url}" aria-label="Open full-size infographic">'
                    f'<img src="{image_url}" alt="Infographic for {E(e["title"])}." decoding="async"></a>'
                    '<div class="infographic-caption"><h2 id="episode-infographic-title">Episode infographic</h2>'
                    f'<a href="{image_url}" download>Download infographic</a></div></section>'
                )
        layout = "ep-grid has-infographic" if infographic else "ep-grid"
        brief = e["brief"]
        if brief:
            labels = (("problem", "Problem"), ("findings", "Approach and findings"),
                      ("limitation", "Limitations"))
            bullets = "".join(f'<li><strong>{label}.</strong> {E(brief[key])}</li>'
                              for key, label in labels if brief.get(key))
            summary = f'<section class="summary"><h2>Paper brief</h2><ul>{bullets}</ul></section>'
        else:
            prose = linkify_paragraphs(e["summary"]) if e["summary"] else f'<p>{E(e["title"])}</p>'
            summary = f'<section class="summary"><h2>Summary</h2>{prose}</section>'
        body = f"""<p class="crumbs">{crumb_html}</p>
<div class="{layout}" style="--h:{hue}"><div class="ep-head">{self.chip(e['primary'])}<h1>{E(e['title'])}</h1>
<p class="meta">{fmt_date(e['published'])} · {iso_duration_to_text(e['duration'])}{' · arXiv ' + E(e['arxiv']) if e['arxiv'] else ''}</p></div>
<div class="ep-media"><div class="ep-video">
<div class="player"><iframe src="https://www.youtube-nocookie.com/embed/{e['id']}?rel=0" title="{E(e['title'])}" loading="lazy" allow="accelerometer; autoplay; clipboard-write; encrypted-media; picture-in-picture" allowfullscreen></iframe></div>
<p class="ep-cta"><a class="btn sm" href="{self.channel_url}?sub_confirmation=1">Subscribe for daily papers</a> <a class="btn alt sm" href="{watch}">Watch on YouTube</a></p>
</div>{infographic}</div>
<article class="episode">
{summary}
{transcript}</article>
<aside class="side">{paper_box}<div class="panel"><span class="label">Links</span><p class="links">{''.join(links)}</p></div>
{('<div class="panel"><span class="label">Topics</span><p>' + topics_html + '</p></div>') if topics_html else ''}
<div class="panel subbox"><span class="label">Never miss a paper</span><p>New explainers every day.</p><a class="btn" href="{self.channel_url}?sub_confirmation=1">Subscribe on YouTube</a></div></aside></div>
{('<section><h2 class="sec">Related episodes</h2>' + self.cards(related) + '</section>') if related else ''}"""
        self.write(e["path"], self.page(e["path"], e["title"], desc, body, index=e["indexable"], lastmod=e["published"],
                                        jsonld=[video_ld, crumb_ld], og_image=f"https://i.ytimg.com/vi/{e['id']}/maxresdefault.jpg", og_type="video.other"))

    def link_list(self, eps):
        # plain text links: lets crawlers reach indexable episodes without noindex pagination
        return '<ul class="topics-list ep-links">' + "".join(
            f'<li><a href="{self.url(e["path"])}">{E(e["title"])}</a></li>' for e in eps) + "</ul>"

    def build_listing(self, base, title, intro_html, eps, description, index_first=True, hue=222, top_html="", bottom_html=""):
        pages = max(1, -(-len(eps) // PER_PAGE))
        for page in range(1, pages + 1):
            path = base if page == 1 else f"{base}page/{page}/"
            chunk = eps[(page - 1) * PER_PAGE: page * PER_PAGE]
            body = (f'<section class="banner" style="--h:{hue}"><h1>{E(title)}</h1>{intro_html if page == 1 else ""}</section>'
                    f"{top_html if page == 1 else ''}{self.cards(chunk)}{self.pager(base, page, pages)}{bottom_html if page == 1 else ''}")
            self.write(path, self.page(path, title if page == 1 else f"{title} (page {page})", description, body,
                                       index=index_first and page == 1, lastmod=eps[0]["published"] if eps else None))

    def build(self):
        if self.out.exists():
            shutil.rmtree(self.out)
        (self.out / "assets").mkdir(parents=True)
        for f in (HERE / "assets").iterdir():
            shutil.copy2(f, self.out / "assets" / f.name)
        if (HERE / "assets" / "favicon.ico").is_file():  # browsers and crawlers request /favicon.ico at the root
            shutil.copy2(HERE / "assets" / "favicon.ico", self.out / "favicon.ico")
        name = self.cfg["site_name"]
        idx_in_topic = {(pid, e["id"]): i for pid, lst in self.by_playlist.items() for i, e in enumerate(lst)}
        for e in self.episodes:
            self.build_episode(e, idx_in_topic)
        # topics
        topic_items = []
        for pid, p in sorted(self.playlists.items(), key=lambda kv: -len(self.by_playlist[kv[0]])):
            eps = self.by_playlist[pid]
            if not eps:
                continue
            intro = f'<p class="lead">{E(p["description"])}</p>' if p.get("description") else ""
            intro += (f'<p class="cta"><span class="pill">{len(eps):,} episodes</span> '
                      f'<a class="btn alt sm" href="https://www.youtube.com/playlist?list={pid}">Open the playlist on YouTube</a></p>')
            top = sorted(eps, key=lambda x: -x.get("views", 0))[:6]
            if len(eps) > 12:  # links the best older pages from an indexable page, not only from noindex pagination
                top_html = '<h2 class="sec">Most watched</h2>' + self.cards(top) + '<h2 class="sec">All episodes, newest first</h2>'
            else:
                top_html = ""
            shown = {x["id"] for x in eps[:PER_PAGE]} | ({x["id"] for x in top} if top_html else set())
            rest = [x for x in eps if x["indexable"] and x["id"] not in shown]
            bottom_html = (f'<h2 class="sec">More {E(p["title"])} episodes</h2>' + self.link_list(rest)) if rest else ""
            self.build_listing(f"/topics/{p['slug']}/", p["title"], intro, eps, top_html=top_html, bottom_html=bottom_html, description=
                               p.get("description") or f"{p['title']}: AI research paper explainers from {name}.", hue=p["hue"])
        self.write("/topics/", self.page("/topics/", "Topics", f"Browse {name} episodes by research topic.",
                                         f'<section class="banner"><h1>Topics</h1><p class="lead">Every episode, grouped by research area and by where the paper was trending.</p></section>{self.topic_tiles()}'))
        # archive by month
        months = defaultdict(list)
        for e in self.episodes:
            months[e["published"][:7]].append(e)
        month_items = []
        for m in sorted(months, reverse=True):
            label = dt.datetime.strptime(m, "%Y-%m").strftime("%B %Y")
            self.build_listing(f"/archive/{m}/", f"Episodes from {label}", "", months[m],
                               f"All {name} episodes published in {label}.", index_first=False)
            month_items.append(f'<li><a href="{self.url("/archive/" + m + "/")}">{label}</a> <span class="muted">{len(months[m])}</span></li>')
        listed = []
        for m in sorted(months, reverse=True):
            idx = [x for x in months[m] if x["indexable"]]
            if idx:
                label = dt.datetime.strptime(m, "%Y-%m").strftime("%B %Y")
                listed.append(f'<h3>{label}</h3>' + self.link_list(idx))
        self.write("/archive/", self.page("/archive/", "Archive", f"Every {name} episode by month.",
                                          f'<h1>Archive</h1><p>{len(self.episodes)} episodes.</p><ul class="topics-list">{"".join(month_items)}</ul>'
                                          + (f'<h2 class="sec">Episode pages</h2>{"".join(listed)}' if listed else "")))
        # home
        org_ld = {"@context": "https://schema.org", "@type": "Organization", "name": name, "url": self.abs("/"),
                  "logo": self.abs("/assets/og.png"), "sameAs": [self.channel_url] + self.cfg.get("same_as", [])}
        site_ld = {"@context": "https://schema.org", "@type": "WebSite", "name": name, "url": self.abs("/")}
        newsletter = ""
        if self.cfg.get("newsletter_url"):
            newsletter = f'<p class="cta"><a class="btn" href="{E(self.cfg["newsletter_url"])}">Get the weekly top papers by email</a></p>'
        intro = ('<header class="home-intro"><h1>AI research in under five minutes</h1>'
                 '<p>Video explainers for new ArXiv papers and a daily digest of AI posts from X.</p></header>')
        newest = sorted(self.episodes, key=lambda e: e["published"], reverse=True)
        papers = [e for e in newest if e["paper"] and not e["pulse"]][:3]
        pulse = [e for e in newest if e["pulse"]][:3]
        paper_section = (f'<section aria-labelledby="new-videos"><h2 id="new-videos">Newest videos</h2>'
                         f'{self.cards(papers, show_topic=False)}</section>') if papers else ""
        pulse_section = ""
        if pulse:
            pulse_topic = next((p for pid, p in self.playlists.items()
                                if p["title"] == PULSE_PLAYLIST and self.by_playlist[pid]), None)
            pulse_label = E(PULSE_PLAYLIST)
            if pulse_topic:
                pulse_label = f'<a href="{self.url("/topics/" + pulse_topic["slug"] + "/")}">{pulse_label}</a>'
            pulse_section = (f'<section class="home-pulse" aria-labelledby="latest-pulse"><h2 id="latest-pulse">{pulse_label}</h2>'
                             f'{self.cards(pulse, show_topic=False)}</section>')
        featured = f'<div class="home-featured">{paper_section}{pulse_section}</div>'
        topics = [p for pid, p in self.ordered_topics() if self.by_playlist[pid]]
        topic_links = "".join(f'<li><a href="{self.url("/topics/" + p["slug"] + "/")}">{E(p["title"])}</a></li>'
                              for p in topics)
        browse = ('<nav class="home-topics" aria-labelledby="topics">'
                  f'<h2 id="topics">Browse by topic</h2><ul>{topic_links}</ul></nav>')
        shown = {e["id"] for e in papers + pulse}
        older = [e for e in newest if e["id"] not in shown][:24]
        body = (intro + featured + browse + '<h2 class="sec home-more">More episodes</h2>'
                + '<p class="home-order">Sorted by date, newest first.</p>' + self.cards(older)
                + f'<p class="more"><a class="btn alt" href="{self.url("/archive/")}">All {len(self.episodes):,} episodes →</a></p>'
                + newsletter)
        self.write("/", self.page("/", name, "Short explainers of new AI research papers: problem, method, results and limits in under five minutes. New episodes daily.",
                                  body, jsonld=[org_ld, site_ld]))
        # search: one small JSON index + a client-side filter
        idx = [[e["id"], e["title"], e["published"][:10]] for e in self.episodes]
        (self.out / "search.json").write_text(json.dumps(idx, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        self.write("/search/", self.page("/search/", "Search", f"Search all {name} episodes.",
                                         f'<section class="banner"><h1>Search {len(self.episodes):,} episodes</h1>'
                                         f'<input id="q" class="search" type="search" placeholder="e.g. diffusion, agents, RLHF" aria-label="Search episodes" autofocus></section>'
                                         f'<ul id="results" class="results" data-base="{self.url("/episodes/")}"></ul>', index=False))
        # about / privacy
        about = f"""<h1>About {E(name)}</h1>
<p>{E(name)} is a YouTube channel that explains new AI research papers. Each episode covers one paper in under five minutes: what problem it tackles, how the method works, what the results show and where the limits are. A daily <em>AI Pulse on X</em> episode covers the week's AI news as discussed on X.</p>
<p>Papers are picked from trending lists on Hugging Face Papers, arXiv and X. Scripts are written with AI assistance from the paper itself and checked automatically against it. The presenter, Alex, is an AI-generated voice and avatar, and YouTube labels the videos as altered or synthetic content.</p>
<p>Spotted a mistake, or are you an author who wants a correction? Leave a comment on the episode on <a href="{self.channel_url}">YouTube</a>.</p>"""
        self.write("/about/", self.page("/about/", "About", f"What {name} is and how episodes are made.", about))
        privacy = f"""<h1>Privacy policy</h1><p>Last updated {dt.date.today().isoformat()}.</p>
<p>This website is a static site. It sets no cookies, runs no analytics and has no user accounts. Episode pages embed the video from YouTube in privacy-enhanced mode (youtube-nocookie.com); when the player loads, YouTube's privacy policy applies to it.</p>
<p>The site is hosted on GitHub Pages, which may log IP addresses for security purposes (see GitHub's privacy statement).</p>
<p>Our social promotion tool publishes posts about episodes to our own pages. Separate tools help manage the channel and its comments.</p>
<p>Contact: through the comments on our <a href="{self.channel_url}">YouTube channel</a>.</p>"""
        self.write("/privacy/", self.page("/privacy/", "Privacy policy", f"Privacy policy for the {name} website and social accounts.", privacy))
        # Public consent information for the owner's desktop tools, outside the episode index.
        tools = """<h1>Calendar and Video Tools</h1>
<p>These desktop tools help the channel owner manage a calendar, publish videos and respond to comments. Only the owner signs in. Viewers can watch videos and leave comments on YouTube without granting this app access to their Google account.</p>
<p>Google authorization connects each tool to the account the owner selects. The comment assistant reads public discussions, uses AI to draft and check replies, and can post a reply on the channel’s behalf. It sets uncertain cases aside for the owner.</p>
<p><a href="/channel-tools/privacy/">How the tools use data</a></p>
<h2 id="terms">Terms of use</h2>
<p>These tools are for the owner’s own accounts and channels. Use requires acceptance of the <a href="/channel-tools/privacy/">privacy policy</a>. YouTube features use YouTube API Services. By using those features you agree to be bound by the <a href="https://www.youtube.com/t/terms">YouTube Terms of Service</a>.</p>"""
        notice = f"""<h1>Calendar and Video Tools privacy policy</h1>
<p>Updated 13 December 2026. This notice covers the owner’s <a href="/channel-tools/">desktop tools</a>. The <a href="/privacy/">website privacy policy</a> covers this site.</p>
<h2>What the tools access</h2>
<p>The owner authorizes Google access separately for each use. Calendar tools can read or update events as authorized. Video tools use YouTube API Services to check channel identity, manage uploads, retrieve video details, review analytics and read or reply to comments. The comment assistant uses public comment text, display names, channel and comment identifiers, timestamps, replies and video context.</p>
<h2>Processing and storage</h2>
<p>The desktop tools store authorization credentials locally. Local records include publishing history, logs, review items, comment identifiers and decisions used to avoid repeat replies. Records may contain comment text. Older records can persist until reviewed and removed. Public replies remain on YouTube until removed.</p>
<p>AI services from Anthropic and Google may receive comment text and relevant public video context to draft, fact-check and review responses. These services may use web search. Replies approved by the automated checks can appear publicly. The assistant does not need a viewer’s Google login. The operator does not sell this data or use it for targeted advertising.</p>
<h2>Control and contact</h2>
<p>The owner can <a href="https://myaccount.google.com/permissions">revoke access in Google Account settings</a> and remove stored authorizations and records. Viewers can edit or delete their own comments on YouTube. To request correction or removal of a local record, contact the owner through the <a href="{self.channel_url}">channel</a> with a link to the public thread. Please keep private details out of public comments.</p>
<p>See the <a href="https://www.google.com/policies/privacy">Google Privacy Policy</a> and the <a href="https://developers.google.com/terms/api-services-user-data-policy">Google API Services User Data Policy</a>, including its Limited Use requirements.</p>"""
        for path, title, body in (("/channel-tools/", "Calendar and Video Tools", tools),
                                  ("/channel-tools/privacy/", "Calendar and Video Tools privacy policy", notice)):
            self.write(path, self.page(path, title, title, body, index=False))
        # 404, robots, sitemap, feed
        self.write("/404.html", self.page("/404.html", "Page not found", "Page not found.",
                                          f'<h1>Page not found</h1><p><a href="{self.url("/")}">Go to the latest episodes</a>.</p>', index=False))
        self.sitemap = [(u, m) for u, m in self.sitemap if not u.endswith("/404.html")]
        (self.out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {self.abs('/sitemap.xml')}\n", encoding="utf-8")
        sm = "".join(f"<url><loc>{E(u)}</loc><lastmod>{m}</lastmod></url>" for u, m in self.sitemap)
        (self.out / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>', encoding="utf-8")
        (self.out / "sitemap.txt").write_text(
            "".join(f"{url}\n" for url, _ in self.sitemap), encoding="utf-8", newline="\n"
        )
        items = "".join(
            f"<item><title>{E(e['title'])}</title><link>{self.abs(e['path'])}</link><guid isPermaLink=\"false\">yt:{e['id']}</guid>"
            f"<pubDate>{dt.datetime.fromisoformat(e['published'].replace('Z', '+00:00')).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>"
            f"<description>{E((e['summary'] or '')[:600])}</description></item>" for e in self.episodes[:50])
        (self.out / "feed.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{E(name)}</title><link>{self.abs("/")}</link>'
            f"<description>Short explainers of new AI research papers.</description>{items}</channel></rss>", encoding="utf-8")
        (self.out / ".nojekyll").write_text("", encoding="utf-8")
        n_idx = sum(1 for e in self.episodes if e["indexable"])
        print(f"built {len(self.episodes)} episode pages ({n_idx} indexable), {len(self.sitemap)} sitemap urls -> {self.out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "site"))
    ap.add_argument("--config", default=str(HERE / "config.json"))
    ap.add_argument("--data", default=str(HERE / "data"))
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    data = json.loads((Path(a.data) / "episodes.json").read_text(encoding="utf-8"))
    tp = Path(a.data) / "transcripts.json"
    transcripts = json.loads(tp.read_text(encoding="utf-8")) if tp.exists() else {}
    Site(cfg, data, transcripts, Path(a.out), Path(a.data) / "infographics").build()


if __name__ == "__main__":
    main()
