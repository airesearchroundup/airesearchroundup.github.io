# AI Research Roundup – episode archive site

Static site for https://airesearchroundup.github.io: one page per YouTube episode (summary, paper links,
narration transcript), topic hubs, monthly archive, RSS feed and sitemap. Built with plain Python (stdlib only).

- `data/episodes.json` – public episodes and playlists (source of truth).
- `data/transcripts.json` – narration text per video ID.
- `build_site.py` – renders the site into `_site/`.
- `update_from_rss.py` – adds new public episodes from the channel RSS feed (runs in GitHub Actions).
- `.github/workflows/build.yml` – builds and deploys to GitHub Pages on push and every 2 hours.

An episode is eligible for indexing and included in the sitemap when it has a transcript and
either meets the fixed `index_since` date in `config.json` or falls within the configured
`index_top_n` by views. Other episode pages use `noindex,follow`. Search Console reports
actual indexing separately.

Presenter Alex is an AI-generated voice and avatar.

## Sitemap diagnostics

Read the current Sitemaps report for the existing URL-prefix property. Capture the processing status, last read and discovered URLs. Use URL Inspection's live test on the sitemap URL to check fetchability. Inspect individual pages to check actual indexing.

If the report says “Couldn't fetch” and the live test succeeds, check the submitted URL, live XML structure and host, robots access and Search Console host availability. Keep the existing submission while those checks pass. Correct a confirmed issue within the authorized scope, then resubmit only when the correction warrants it.

Complete any requested diagnostics or consultations that can use current evidence. If a recheck was requested, keep it for the later processing result.
