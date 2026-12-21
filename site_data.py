"""The published site data: one small file per month, so a new episode changes one small file, not the whole archive.

Layout in the site repository:
  data/episodes/index.json      channel details and playlists
  data/episodes/YYYY-MM.json    episodes published that month (UTC), newest first
  data/transcripts/YYYY-MM.json transcripts of those episodes, by video ID
The local archive keeps the same data in two single files, episodes.json and transcripts.json.
The same data always gives the same bytes, so an unchanged month is never uploaded again.
"""
import json
import re
from pathlib import Path

INDEX = "episodes/index.json"
PUBLISHED = re.compile(r"([0-9]{4}-(?:0[1-9]|1[0-2]))-[0-9]{2}T[0-9]{2}(?::[0-9]{2}){2}Z")


def dump(value):
    return (json.dumps(value, ensure_ascii=False, indent=0, sort_keys=True) + "\n").encode("utf-8")


def newest_first(episodes):
    return sorted(episodes, key=lambda e: (e["published"], e["id"]), reverse=True)


def month(episode):
    """The file name comes from this date, so a malformed one stops here."""
    m = PUBLISHED.fullmatch(episode["published"])
    if not m:
        raise ValueError(f"episode {episode['id']} has no valid publication time: {episode['published']!r}")
    return m[1]


def split_episodes(data):
    """{path below data/: bytes}"""
    months = {}
    for e in newest_first(data["episodes"]):
        months.setdefault(month(e), []).append(e)
    out = {INDEX: dump({k: v for k, v in data.items() if k != "episodes"})}
    return out | {f"episodes/{m}.json": dump(episodes) for m, episodes in months.items()}


def split_transcripts(data, transcripts):
    """Transcripts follow their episode; one without a public episode is left out."""
    months = {}
    for e in data["episodes"]:
        if e["id"] in transcripts:
            months.setdefault(month(e), {})[e["id"]] = transcripts[e["id"]]
    return {f"transcripts/{m}.json": dump(texts) for m, texts in months.items()}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_single(folder):
    """(episode data, transcripts) from the two single files."""
    transcripts = Path(folder) / "transcripts.json"
    return read(Path(folder) / "episodes.json"), read(transcripts) if transcripts.is_file() else {}


def load(folder):
    """The same from the monthly files, or from the single files when there is no index."""
    folder = Path(folder)
    if not (folder / INDEX).is_file():
        return load_single(folder)
    data = read(folder / INDEX)
    months = "[0-9][0-9][0-9][0-9]-[0-9][0-9].json"
    data["episodes"] = newest_first(e for f in (folder / "episodes").glob(months) for e in read(f))
    transcripts = {}
    for f in sorted((folder / "transcripts").glob(months)):
        transcripts.update(read(f))
    return data, transcripts
