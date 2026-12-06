# ScoutAnime 0.1 — review-first prototype

Unraid, Docker Compose. Extract into a directory on your server. Run:

```sh
mkdir -p /mnt/user/appdata/scoutanime
chown 99:100 /mnt/user/appdata/scoutanime
printf 'SCOUT_PASSWORD=%s\n' 'REPLACE_WITH_A_LONG_PASSWORD' > .env
chmod 600 .env
docker compose up -d --build
```

Open http://UNRAID-IP:8099 (admin and your password). Use only on trusted LAN or behind HTTPS; basic authentication is not encrypted over HTTP. Do not expose directly to the internet.

Start with read-only media mount. Scan caches SHA256 and ffprobe data by size and modification time. Full initial scan reads every video. Filter duplicates, missing embedded English subtitles, audio default candidates, unknown episode numbers. Jikan lookup sends the selected show name to an external service; verify matching title and rating manually. Suggested buckets: G Kids; PG Family; PG-13 Teen; R-17 Mature; Ecchi separately; explicit adult Adult; unknown Unclassified. Ratings aren't guarantees. Keep children's Plex libraries restricted to reviewed shows.

To enable individual edits, back up first, change `/anime:ro` to `/anime:rw` in compose.yaml and run `docker compose up -d`. English audio flags and (if no English dub) suitable English subtitle flags can be edited in MKV without transcoding. English language must be tagged; track titles are heuristics. Plex account preferences can override flags. Subtitle report only checks embedded tracks. Move form requires manually confirmed show, season and episode. Only simple explicit SxxEyy names are parsed; absolute numbering, movies and multi-episode files need manual review. Existing destinations and probable sidecars block moves. Same-filesystem rename only. No deletion or quarantine action. Rescan after changes. Logs record actions, but rollback is manual; audio edits require backup for reliable rollback. Duplicate candidates are not guaranteed duplicate episodes. Set SCAN_INTERVAL_HOURS to a positive integer to enable recurring scans; no recurring mutations.

This is a prototype, not a complete automated library organizer. Automated metadata matching/classification, duplicate quarantine, batch approvals, sidecar support, Plex episode mapping, CSV export and automatic rollback are not implemented. Local compile and synthetic scan tests only; not tested on Unraid or in Docker. Flask development server is intended only for a trusted local prototype.

## v0.2.0 upgrade
Back up your existing scout.db with the container stopped. Replace app.py in the existing source directory and rebuild with `docker compose up -d --build`. Keep the existing .env and compose.yaml. The media table is unchanged; a jobs table is added automatically. Existing successful scan records are reused.

The dashboard polls scan progress every second. Pause/cancel are cooperative, and ffprobe may take up to 120 seconds to return. Completed scan history persists; interrupted jobs are marked on startup. The library groups files by inferred show and season, not confirmed metadata. Refresh the library to see newly indexed files. Large libraries may make the initial page heavy because collapsed rows are still rendered. Existing single-file actions and Jikan lookup remain; the read-only mount prevents changes until explicitly enabled. Bulk remuxing, first-run wizard, automatic age classification, normalized series/episode schema, lazy loading and a general persistent job queue remain future work.

Validation: `python test_core.py` exercises scanning with simulated ffprobe, database inserts, incremental scanning, job history and Jinja rendering. Docker and real HTTP/authentication testing were unavailable in the build environment.

## GitHub and Unraid distribution

Repository assumes `Janos42us/ScoutAnime` on branch `main`. If using another owner or name, update template URLs and image reference.

1. Upload all files, including hidden `.github` directory, to a public GitHub repository. Do not upload your local `.env` or database.
2. Enable Actions and check the workflow succeeds. Main publishes `develop`; a `v0.2.0` tag publishes `0.2.0` and `latest`.
3. In GitHub Packages settings make the container package public (a public repository does not necessarily make its package public).
4. On Unraid, ensure `/mnt/user/appdata/scoutanime` exists and is writable by UID 99/GID 100. Stop the old Compose container and back up the database before replacing it. Avoid running both on port 8099.
5. For local installation, copy `templates/scoutanime.xml` to `/boot/config/plugins/dockerMan/templates-user/my-scoutanime.xml` on Unraid. In Docker > Add Container select the template, enter a strong password and verify paths. The image must already be published.
6. For Community Applications, validate the template and maintainer profile using the official submission portal before submitting: https://ca.unraid.net/submit . This package has not been accepted or validated by CA.

The PNG icon URL can also be used in the existing container's icon field if editable. Current application uses HTTP Basic authentication, not the planned first-run wizard. Use a trusted LAN or HTTPS reverse proxy; do not expose directly to the internet.

No software license has been selected yet. Choose one before public distribution if you want to grant reuse rights.
