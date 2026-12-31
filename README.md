# AI Research Roundup – episode archive site

Static site for https://airesearchroundup.github.io: one page per YouTube episode (summary, paper links,
narration transcript), topic hubs, monthly archive, RSS feed and two sitemap formats. Built with plain Python (stdlib only).

- `data/episodes/YYYY-MM.json` – public episodes by month of publication; `index.json` holds the channel details and playlists.
- `data/transcripts/YYYY-MM.json` – narration text per video ID, in the month of its episode.
- `site_data.py` – reads and writes these files. The same data always gives the same bytes, so an update changes only the months it touches.
- `build_site.py` – renders the site into `_site/`.
- `update_from_rss.py` – adds new public episodes from the channel RSS feed (runs in GitHub Actions).
- `.github/workflows/build.yml` – builds and deploys to GitHub Pages on push and every 2 hours.

An episode is eligible for indexing and included in both sitemaps when it has a transcript and
either meets the fixed `index_since` date in `config.json` or falls within the configured
`index_top_n` by views. Other episode pages use `noindex,follow`. Search Console reports
actual indexing separately.

The `/archive/` page and page 1 of each topic hub link every indexable episode directly as plain text links
(added December 9, 2026), so crawlers reach them without the `noindex` month and pagination pages.
The builder also copies `assets/favicon.ico` to `/favicon.ico`.

Presenter Alex is an AI-generated voice and avatar.

## Paper briefs

Starting December 5, 2026 (Oslo time), the local sync adds a paper brief below the video for eligible Emergent Mind, Hugging Face and PDF research-paper episodes. It uses the selected production narration and saved source material without a separate model call. Episodes with an animated opening (since December 28, 2026) use the two sentences in `infographic_narration_details.json` instead, because their spoken opening tells its own story. `web_briefs_since` sets the publication cutoff. The source folder must match the public video ID, and the production receipt must match the paper. The page uses the standard summary if the brief is unavailable or its paper identity fails validation. Saved briefs survive a later sync when the production folder is unavailable.

## Scheduled sync and verification

The Dell's `ARR site sync` Windows task calls [sync_local.py](sync_local.py) every two hours. The sync imports public videos and adds transcripts before publishing through [publish.py](publish.py). [collect_transcripts.py](collect_transcripts.py) reads canonical AI Pulse runs under `AIResearchRoundup/twitter_pulse/runs`, matching timed narration to the public video ID through upload receipts. News videos (lab blogs) are read from `AIResearchRoundup/lab_blog_watch/runs/<site>/<post>/`: `upload_receipt.json` must be verified with the same video ID, channel and title, and `timing.json` and `script.json` must hold the same beats and be older than the upload. The minimum is 100 words. A paper folder with the exact video ID or a Pulse run always wins over a news run. `news_held` in the log counts public news videos whose run failed a check. For a missing Pulse transcript, check the receipt and `audio/audio_timing_manifest.json` in the matching run. Keep ambiguous or unverified narration out of the site.

The incremental sync also drops recent episodes whose videos YouTube no longer returns (deleted), covering the window of the uploads page; if more than five are missing at once it removes none and logs a warning.

Compare `sync.log` with `job_health.json` in the local promotion state directory. A `site-sync` status of `skipped` preserves the last real success. When diagnosing an overlap, verify the running task or OS-held lock. The `sync.lock` file can remain after the lock has been released. Verify the resulting deployment and the affected episode page when checking a fix.

The publisher includes this README in the public payload. The local archive is kept as two single files, and the publisher splits it by month (since December 21, 2026) so the repository grows slowly. It deletes a monthly file only when nothing in it is left to publish, keeps a new month that so far holds only RSS additions, and refuses to delete more than four at once. Keep machine-local paths, personal identifiers and credentials out of allowlisted files. If the payload scan blocks a sync, use its file and reason to remove the flagged entry, then verify the next successful publish and Pages deployment. Keep the payload scan enabled.

### YouTube episode links

The scheduled sync uses [episode_description_links.py](episode_description_links.py) to append one episode URL to videos published on or after December 4, 2026 at 12:28:21 Oslo (11:28:21 UTC). Before writing, the sync verifies the live canonical page and matching video embed, then checks the video's identity, channel, visibility and current metadata. The write preserves the existing description and other metadata and requires readback.

Check `episode-links` health and `episode_description_links.json` separately from site-sync success. A page still deploying can wait for a later sync. If a write remains `attempting` or its readback is unconfirmed, inspect the current YouTube description and compare it with the intended append before any retry. Keep the receipt until the outcome is reconciled. `EPISODE_LINKS_STOP` pauses description writes in the same state directory.

## Sitemap diagnostics

The builder writes `/sitemap.xml` with `lastmod` and `/sitemap.txt` with one absolute URL per line from the same eligible URL list. Keep both formats deployed and submitted in the existing URL-prefix property. The `robots.txt` file advertises the XML URL.

Read the processing status, last read and discovered URLs for each entry in the Sitemaps report. Use URL Inspection's live test on each sitemap URL to check fetchability. Inspect individual pages to check actual indexing.

If an entry says “Couldn't fetch” and its live test succeeds, check the submitted URL, response format, host, robots access and Search Console host availability. Check that the two files list the same URLs. If the property already has authorized read access through the Search Console API, check `isPending`, `lastDownloaded` and `errors` for each sitemap. When the last processing state is unclear, record it as unresolved. Keep existing submissions while delivery checks pass. Correct a confirmed issue within the authorized scope, then resubmit only when the correction warrants it. [Search Console Sitemap resource](https://developers.google.com/webmaster-tools/v1/sitemaps).

Complete any requested diagnostics or consultations that can use current evidence. Carry out a requested recheck at its scheduled time and record the processing result. Close a one-time recheck after recording its outcome, even if the report is unchanged.
