## 0.4.2 — navigation and scoped bulk operations

- Dedicated show pages, library/scanner/jobs/settings navigation and modal form feedback.
- Scoped show/season/checked-file previews and execution for rescans, integrity, English default flags and Plex folder normalization.
- Signed expiring plans, destination and sidecar conflict checks, stale-record verification, and RO/RW enforcement.
- Retain database schema and container settings.
- Current limitations: serialized jobs, no rollback or cross-filesystem moves, existing metadata connectivity issue, no credential wizard.

## 0.4.1 — category and season management

- Category-first library, configurable folder names, series and issues views.
- Category scan controls; preserve current category in move forms.
- Season 00 specials, numeric ordering, logical episode labels and assignment selection improvements.
- Reject conflicting manual episode assignments; support underscore-separated anime filenames.
- No metadata provider change or database migration required.

# Changelog

## 0.3.0 — access controls and distribution fixes
- Correct repository, registry, image and icon references to afritsch89/scoutanime.
- Persistent application RO/RW toggle, default RO, authenticated confirmation and audit history.
- Reject media mutations in RO mode or on unwritable mounts; no Docker socket required.
- Default writable media mount permits GUI switching. Existing Docker RO mounts remain protected.
- Existing scan database is preserved. Bulk processing and metadata persistence remain planned.

## 0.2.0 — repository distribution package
- Preserves the v0.2.0 scanner and database.
- Adds icon artwork, Unraid installation template and GitHub container build workflow.
- First-run wizard and bulk modifications remain future work.

## 0.4.0 — development preview
- Cyberpunk UI with logo and favicon; per-file audio languages and default flags.
- Root-contained targeted scans and force refresh, persistent season assignments, expanded filename parsing.
- Jikan result selection, cached ratings and source-derived advisory hints, conservative classification suggestions.
- Quick, sampled and full decoding integrity checks with persistent results and optional VAAPI/CUDA with CPU retry.
- Individual move path preview; same-filesystem no-overwrite move.
- Default Unraid image tag latest; optional local AMD/Intel and NVIDIA template variants.
