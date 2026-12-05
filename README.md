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

For new research-paper episodes, the local sync adds a paper brief below the video using the selected production narration and the existing paper summary. `web_briefs_since` sets the start timestamp for collecting new briefs. A verified source folder must match the public video ID. Pages fall back to the existing summary when a brief is unavailable. Saved briefs survive a later sync when the production folder is unavailable.

## Scheduled sync and verification

The Dell's `ARR site sync` Windows task calls [sync_local.py](sync_local.py) every two hours. The sync imports public videos and adds transcripts before publishing through [publish.py](publish.py). [collect_transcripts.py](collect_transcripts.py) reads canonical AI Pulse runs under `AIResearchRoundup/twitter_pulse/runs`, matching timed narration to the public video ID through upload receipts. For a missing Pulse transcript, check the receipt and `audio/audio_timing_manifest.json` in the matching run. Keep ambiguous or unverified narration out of the site.

Compare `sync.log` with `job_health.json` in the local promotion state directory. A `site-sync` status of `skipped` preserves the last real success. When diagnosing an overlap, verify the running task or OS-held lock. The `sync.lock` file can remain after the lock has been released. Verify the resulting deployment and the affected episode page when checking a fix.

### YouTube episode links

The owner authorized [episode_description_links.py](episode_description_links.py) to append one episode URL to videos published on or after December 4, 2026 at 12:28:21 Oslo (11:28:21 UTC). Keep older videos outside the update. Before writing, the sync verifies the live canonical page and matching video embed, then checks the video's identity, channel, visibility and current metadata. The write preserves the existing description and other metadata and requires readback.

Check `episode-links` health and `episode_description_links.json` separately from site-sync success. A page still deploying can wait for a later sync. If a write remains `attempting` or its readback is unconfirmed, inspect the current YouTube description and compare it with the intended append before any retry. Keep the receipt until the outcome is reconciled. `EPISODE_LINKS_STOP` pauses description writes in the same state directory.

## Sitemap diagnostics

The builder writes `/sitemap.xml` with `lastmod` and `/sitemap.txt` with one absolute URL per line from the same eligible URL list. Keep both formats deployed and submitted in the existing URL-prefix property. The `robots.txt` file advertises the XML URL.

Read the processing status, last read and discovered URLs for each entry in the Sitemaps report. Use URL Inspection's live test on each sitemap URL to check fetchability. Inspect individual pages to check actual indexing.

If an entry says “Couldn't fetch” and its live test succeeds, check the submitted URL, response format, host, robots access and Search Console host availability. Check that the two files list the same URLs. Keep the existing submission while those checks pass. Correct a confirmed issue within the authorized scope, then resubmit only when the correction warrants it.

Complete any requested diagnostics or consultations that can use current evidence. Carry out a requested recheck at its scheduled time and record the processing result. Close a one-time recheck after recording its outcome, even if the report is unchanged.
