# AI Research Roundup – episode archive site

Static site for https://airesearchroundup.github.io: one page per YouTube episode (summary, paper links,
narration transcript), topic hubs, monthly archive, RSS feed and two sitemap formats. Built with plain Python (stdlib only).

- `data/episodes.json` – public episodes and playlists (source of truth).
- `data/transcripts.json` – narration text per video ID.
- `build_site.py` – renders the site into `_site/`.
- `update_from_rss.py` – adds new public episodes from the channel RSS feed (runs in GitHub Actions).
- `.github/workflows/build.yml` – builds and deploys to GitHub Pages on push and every 2 hours.

An episode is eligible for indexing and included in both sitemaps when it has a transcript and
either meets the fixed `index_since` date in `config.json` or falls within the configured
`index_top_n` by views. Other episode pages use `noindex,follow`. Search Console reports
actual indexing separately.

Presenter Alex is an AI-generated voice and avatar.

## Sitemap diagnostics

The builder writes `/sitemap.xml` with `lastmod` and `/sitemap.txt` with one absolute URL per line from the same eligible URL list. Keep both formats deployed and submitted in the existing URL-prefix property. The `robots.txt` file advertises the XML URL.

Read the processing status, last read and discovered URLs for each entry in the Sitemaps report. Use URL Inspection's live test on each sitemap URL to check fetchability. Inspect individual pages to check actual indexing.

If an entry says “Couldn't fetch” and its live test succeeds, check the submitted URL, response format, host, robots access and Search Console host availability. Check that the two files list the same URLs. Keep the existing submission while those checks pass. Correct a confirmed issue within the authorized scope, then resubmit only when the correction warrants it.

Complete any requested diagnostics or consultations that can use current evidence. Carry out a requested recheck at its scheduled time and record the processing result. Close a one-time recheck after recording its outcome, even if the report is unchanged.
