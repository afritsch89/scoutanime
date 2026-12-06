# ScoutAnime v0.5.0 — Offline Cleanup & Issue Management

Development preview focused on offline library normalization, actionable issue management, and safer background processing.

## New features

- Clickable dashboard counters, including nonstandard filenames and season folders.
- Dedicated, paginated issue inventories with reviewed bulk actions for scans, integrity checks, English track defaults, and in-place filename normalization.
- Compact show pages with expandable episode details, season selection, and contextual bulk controls.
- Settings section navigation and locally bundled HTML templates.
- Initial Cleanup tool with multilingual season directory recognition and a canonical lowercase `season 00`, `season 01`, `season 02` naming standard.
- Directory rename previews and conflict protection. Folder contents, including external subtitles and artwork, remain together.
- Durable folder rename journal, conservative rollback and explicit interrupted-rename database reconciliation.
- Persistent serial queue for confirmed bulk operations, with cancellation and plan revalidation before dispatch.
- Automatic database snapshot before schema version 5 migration and additional SQLite indexes.

## Safety and compatibility

- Safe Mode continues to block media writes while allowing previews.
- Folder collisions and ambiguous nested candidates are blocked; no automatic merging or deletion.
- Queued jobs survive restarts. Interrupted running jobs are flagged for review rather than replayed.
- Existing settings, accounts and media records are retained. Run an incremental scan to benefit from improved parsing.
- No Unraid template changes are required for existing installations.
- Database purge and factory reset also clear queue and folder operation history, while leaving media untouched.

## Known limitations

- Single-worker bulk queue; standalone scans and cleanup still use the global lock.
- Folder rename rollback only; general individual-file rollback, cross-filesystem moves, quarantine, automatic folder merging and GUI backup restoration remain pending.
- Individual filename normalization still blocks possible sidecar files and requires hard-link support.
- Folder normalization requires Linux no-replace rename support; Unraid filesystem behavior must be validated on the actual server.
- Metadata provider replacement and physical audio track reordering remain deferred.
- Local Python/core, SQLite, FFmpeg and rendered JavaScript tests passed. Full Flask HTTP, Docker runtime, browser interaction and physical GPU testing were not executed locally. CI includes runtime tests before publication.

## Update

```bash
docker pull ghcr.io/afritsch89/scoutanime:0.5.0
```

On Unraid, update the existing ScoutAnime container after the corresponding GitHub Actions build succeeds. Back up appdata and use Safe Mode to preview cleanup before approving any physical changes.

**Scan. Classify. Organize.**
