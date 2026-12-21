"""Append new public episodes from the channel's public RSS feed to the monthly data files (no keys needed).

Runs in GitHub Actions as a fallback when the local sync is offline. Never removes episodes.
Usage: python update_from_rss.py [data]
"""
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import site_data  # noqa: E402

NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}


def fetch_rss(channel_id):
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (site-builder)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def parse_rss(xml_bytes):
    root = ET.fromstring(xml_bytes)
    out = []
    for en in root.findall("a:entry", NS):
        g = en.find("media:group", NS)
        stats = g.find("media:community/media:statistics", NS) if g is not None else None
        out.append({
            "id": en.findtext("yt:videoId", namespaces=NS),
            "title": en.findtext("a:title", namespaces=NS) or "",
            "published": (en.findtext("a:published", namespaces=NS) or "")[:19] + "Z",
            "description": (g.findtext("media:description", namespaces=NS) if g is not None else "") or "",
            "views": int(stats.get("views", 0)) if stats is not None else 0,
        })
    return out


def main(folder):
    if not (folder / site_data.INDEX).is_file():
        raise SystemExit(f"{folder} holds no monthly data files; this runs in the site repository only")
    data, _ = site_data.load(folder)
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    known = {e["id"] for e in data["episodes"]}
    try:
        entries = parse_rss(fetch_rss(cfg["channel_id"]))
    except (OSError, ET.ParseError) as ex:  # urllib errors are OSError; YouTube's feed has short outages
        # This step is only a fallback for the local sync: build from the existing data instead of failing the deploy.
        print(f"::warning::rss: feed unavailable ({type(ex).__name__}: {ex}); building from existing data")
        return
    new = [dict(e, tags=[], duration="", playlists=[], source="rss") for e in entries
           if e["id"] and e["id"] not in known]
    for e in [e for e in new if not site_data.PUBLISHED.fullmatch(e["published"])]:
        print(f"::warning::rss: skipped {e['id']}, no valid publication time")
        new.remove(e)
    if not new:
        print("rss: no new episodes")
        return
    data["episodes"] += new
    for name, content in site_data.split_episodes(data).items():
        (folder / name).write_bytes(content)
    print(f"rss: added {len(new)} episodes")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "data")
