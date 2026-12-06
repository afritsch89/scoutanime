<p align="center">
  <img src="assets/icon.png" alt="ScoutAnime logo" width="128">
</p>

# ScoutAnime

**Scan. Classify. Organize.**

ScoutAnime is a self-hosted anime library management tool for Docker, Unraid and Plex users. It scans existing media libraries, identifies potential duplicates, audits audio and subtitle tracks, and helps prepare media for Plex-compatible organization.

> **Development preview (v0.5.0):** ScoutAnime starts with read-only access to your media. Reviewed bulk operations are available for indexed shows, seasons and selected episodes. Automatic classification, physical audio track reordering and general file-operation rollback remain pending. Season-folder rename rollback is available.

## Features

- Dedicated show pages, category navigation and modal notifications.
- Scoped bulk rescans, integrity checks, English MKV default flags and Plex-compatible moves with signed, expiring previews.

- Real-time scan progress, file counts, scan speed and estimated time remaining.
- Expandable library browser grouped by inferred show, season and episode.
- SHA-256 exact-file duplicate detection and potential duplicate episode identification.
- English audio and embedded subtitle audits.
- Manual metadata lookup through Jikan (MyAnimeList).
- Individual MKV default-track flag changes and manually confirmed Plex-compatible file moves when write access is enabled.
- Incremental scanning, scheduled scans, persistent SQLite database and scan history.
- Pause, resume and cancel scan controls.

## Installation with Docker

### Docker Compose (recommended)

Docker Engine and the Docker Compose plugin are required. The published container targets Linux AMD64 (x86-64).

Create a working directory and a persistent configuration directory:

```bash
mkdir -p scoutanime/config
cd scoutanime
sudo chown 99:100 config
```

Create a file named `compose.yaml`:

```yaml
services:
  scoutanime:
    image: ghcr.io/afritsch89/scoutanime:latest
    container_name: scoutanime
    ports:
      - "8099:8099"
    user: "99:100"
    environment:
      SCOUT_USER: admin
      SCOUT_PASSWORD: ${SCOUT_PASSWORD:-}
      SCAN_INTERVAL_HOURS: "0"
    volumes:
      - /path/to/anime:/anime:rw
      - ./config:/config:rw
    restart: unless-stopped
```

Replace `/path/to/anime` with the absolute path to your anime library. The configured user (UID 99, GID 100) must be able to read your media and write to the configuration directory. Adjust the user and directory permissions if necessary.

Administrator credentials are created in the WebUI. A legacy `SCOUT_PASSWORD` environment variable is optional for initial bootstrap only.

Start the container:

```bash
docker compose up -d
```

Open `http://YOUR-SERVER-IP:8099`. If no account exists, the first-run setup page appears. Retrieve the one-time setup code with `docker logs scoutanime`, enter it, create an administrator account and choose the mounted library directory.

The registry image must be published and publicly accessible. If it is not available, use the source-build instructions below.

### Build from source

```bash
git clone https://github.com/afritsch89/scoutanime.git
cd ScoutAnime
docker build -t scoutanime:local .
```

Use the Compose configuration above, replacing the `image` value with `scoutanime:local`. Create the configuration directory as described above, then start the container with `docker compose up -d`.

## Installation on Unraid

### Install using the Docker template

ScoutAnime includes an Unraid Docker template. Community Applications listing approval is pending; the template can be installed manually without a listing.

1. Ensure Docker is enabled in **Settings → Docker**.
2. Open the Unraid terminal and download the template:

   ```bash
   mkdir -p /boot/config/plugins/dockerMan/templates-user
   curl -fL https://raw.githubusercontent.com/afritsch89/scoutanime/main/templates/scoutanime.xml -o /boot/config/plugins/dockerMan/templates-user/my-scoutanime.xml
   mkdir -p /mnt/user/appdata/scoutanime
   chown 99:100 /mnt/user/appdata/scoutanime
   ```

3. Open **Docker → Add Container** and select the ScoutAnime user template.
4. Configure the following settings:

   | Setting | Default | Description |
   | --- | --- | --- |
   | Repository | `ghcr.io/afritsch89/scoutanime:latest` | Published container image |
   | WebUI port | `8099` | Host port |
   | Appdata | `/mnt/user/appdata/scoutanime` | Persistent configuration and database |
   | Anime library | `/mnt/user/media_share/anime` | Change to your actual media share |
   | Administrator username | `admin` | WebUI login |
   | Administrator password | None | Optional legacy bootstrap; leave blank for WebUI setup |
   | Scan interval | `0` | Hours between scans; zero disables scheduling |

5. Click **Apply** to download and start the container.
6. Open the ScoutAnime container menu and select **WebUI**, or navigate to `http://YOUR-UNRAID-IP:8099`. Open the container logs to obtain the first-run setup code if prompted.

The template requires the published image to be available. If it is not available, the source-build method can be used on an Unraid host with the necessary Docker tooling. Do not run two instances on the same port or against the same database.

## Configuration

| Container setting | Default | Purpose |
| --- | --- | --- |
| `/anime` | — | Media library mount (read/write for GUI switching; use read-only for Docker enforcement) |
| `/config` | — | Persistent database and application data |
| `SCOUT_USER` | `admin` | Login username |
| `SCOUT_PASSWORD` | Empty | Optional legacy bootstrap password; ignored after account setup |
| `SCAN_INTERVAL_HOURS` | `0` | Recurring scans; positive integer hours |
| `8099/tcp` | — | Web interface |

ScoutAnime uses HTTP Basic authentication. Run it on a trusted local network or behind an HTTPS reverse proxy. Do not expose it directly to the internet. First-run setup requires a one-time code printed in the container logs. Credentials are stored as salted password hashes in the persistent database.

## Getting started

1. Start a library scan from the WebUI. The initial scan reads every supported video file to calculate hashes and inspect tracks; it can take considerable time on large libraries.
2. Monitor progress on the dashboard. Scans continue while the browser is closed.
3. Expand shows and seasons to inspect individual media files. Refresh the library view to see newly indexed files.
4. Review duplicate candidates, audio and subtitle issues, and unrecognized episode numbers.
5. Search for metadata as needed. Jikan lookups send the selected show name to an external service; verify the returned match and rating manually.

Subsequent scans reuse successful records for files whose size and modification time have not changed. Pause and cancellation are cooperative; an active media probe may take up to 120 seconds to return.

## File modifications and safety

The default installation mounts media read/write but ScoutAnime starts with Safe Mode enabled on fresh installs. Safe Mode ON prevents writes to media files and directories; disable it only after reviewing proposed changes and backing up media. A Docker read-only mount cannot be overridden in the WebUI. Existing installations using `:ro` must change the mount to `:rw` and recreate the container once. Safe Mode is application-level protection, not an OS-level security boundary.

- MKV audio and subtitle default flags can be changed without re-encoding. This does not physically reorder tracks. Language tags and track titles must be accurate; Plex playback preferences may override default flags.
- File moves require manually confirmed show, season and episode information. Existing destinations and probable sidecar files block moves. Moves are limited to same-filesystem renames.
- Duplicate candidates require review. ScoutAnime does not automatically delete or quarantine files.
- Changes are logged, but rollback is manual. Back up media before enabling writes and rescan after changes.

## Current limitations and roadmap

The library currently groups files using inferred names and simple `SxxEyy` episode patterns. Absolute episode numbering, movies, multi-episode files and confirmed Plex episode mapping require manual review. Subtitle auditing checks embedded tracks only. Large libraries may have slow initial page rendering.

Planned features include automated metadata matching, configurable age classification (Kids, Family, Teen, Mature, Ecchi, Adult and Unclassified), bulk operations, physical audio track reordering without re-encoding, automatic Plex organization, duplicate quarantine, rollback. Age ratings are not guarantees of suitability; manually review children's libraries.

## Updates and backup

Stop the container before backing up the persistent configuration directory, including `scout.db`. For Docker Compose, update the image tag to the desired release and run:

```bash
docker compose pull
docker compose up -d
```

For Unraid, update the repository tag in the container settings when a new version is released, then apply the changes. Preserve the `/config` mount and credentials. The v0.4.0 database is compatible with existing v0.1.1 scan records.

## Support

Report bugs and request features through [GitHub Issues](https://github.com/afritsch89/scoutanime/issues). Include the application version, installation method and relevant logs, with credentials and sensitive paths removed.

```bash
docker logs --tail 100 scoutanime
```

This is an early development release. Core synthetic scan tests have passed, but full Docker runtime and Unraid installation testing have not been completed. No software license has been selected yet.

## v0.4.0: targeted scans, metadata and integrity

Use **Full library scan** for a full inventory or browse to a directory/file and use **Scan selected target**. Enable Force rescan to refresh unchanged files. Existing database records outside the selected scope are preserved. Private/system directories prefixed with `.` or `_` are skipped during recursive discovery. Metadata search is performed per show; select the correct Jikan result and save it. Ratings and available provider reasons are shown inline; unreported advisory categories remain unknown. Season assignment supports manually selected files numbered in displayed order; explicit season/episode filename patterns are parsed automatically. Absolute numbering still needs manual mapping. Season assignments are logical until a user approves an individual move. The move form previews the proposed Plex name. It refuses collisions and sidecar files, and uses a same-filesystem hard link followed by unlink; cross-filesystem moves are not supported.

Integrity checks operate on indexed files in the selected scope: quick checks read container/stream information, standard checks decode three short samples, and deep checks decode all audio and video streams. Results are cached with file size and modification timestamp. A pass is not proof of completeness or Plex client compatibility. A failed decode is a diagnostic, not proof that a download is corrupt. Pause/cancel takes effect between files, not inside an active FFmpeg decode.

### Optional hardware decoding (Unraid)

CPU-only installation is the default. GPU configuration is optional; select the backend in the integrity form. GPU decoding is experimental and falls back to CPU on a reported hardware decode error. For strict integrity checking use CPU.

- AMD / Intel: add `--device=/dev/dri:/dev/dri` in Unraid Extra Parameters, keeping `--user=99:100`. Add `--group-add=<numeric render GID>` (and video GID if needed) using the group IDs of the host device nodes, e.g. `stat -c '%g %n' /dev/dri/renderD*`. Select AMD or Intel and the applicable render device in the GUI. The image installs Mesa and Intel VAAPI drivers.
- NVIDIA: install the appropriate Unraid NVIDIA driver/plugin and add `--runtime=nvidia` in Extra Parameters. Set `NVIDIA_VISIBLE_DEVICES` to the GPU UUID (or `all`) and `NVIDIA_DRIVER_CAPABILITIES=video,compute,utility`. Select NVIDIA in the GUI. Host runtime must provide compatible NVIDIA libraries.
- Optional local XML examples are in `examples/`, separate from the default CA template. Do not install the GPU variants alongside the main container on the same port/config directory. No privileged mode is required.

GPU paths, driver compatibility and actual acceleration have not been validated on hardware. Bulk audio remux/reordering, metadata-based automatic season mapping, advanced naming templates, complete parental advisory data, first-run wizard, and rollback remain planned. Existing individual MKV default flag and move actions still require RW.

## v0.4.1: category and season management

The default library view groups existing top-level category folders into shows, seasons and episodes. Configure category names in the WebUI; this does not move files. Category scan buttons scan the corresponding directory recursively. Series and Issues views are also available. Existing category is the default for individual move proposals. Season 00 is displayed as Specials. The assignment picker hides fully assigned episodes unless explicitly requested, supports selecting visible files and shift-click ranges, and rejects conflicting episode numbers. Logical assignments work in RO mode. Existing SQLite data is retained. Metadata provider changes and general bulk file operations are deferred.

## v0.4.2: navigation and scoped operations

Open Library, choose a show, then select Entire show, a season (including Season 00), or checked episodes under Bulk operations. Select an operation and preview it. In RO mode the preview is available but applying media changes requires RW. Existing destinations, unknown episode numbers and possible sidecars block moves; resolve these before creating a new preview. The preview expires after 15 minutes.

Bulk rescans inspect indexed files only. Use Scanner to discover newly added files in a directory. Bulk moves use hard links and therefore require compatible source/destination filesystems; cross-filesystem copying is not implemented. Stop downloaders or other media-writing services before applying changes. Back up media and the persistent `/config` directory. Jobs are serialized, and cancellation takes effect between files (or during hashing). Interrupted jobs are not automatically resumed. Audio changes set default flags only, not physical track order. No automatic rollback or deletion is included. Metadata provider connectivity remains unresolved.

## v0.4.3: configuration and stability

- Safe Mode replaces RO/RW terminology while preserving the underlying access guard. Existing access settings are retained; database resets enable Safe Mode.
- A unified scanner supports full, directory and file targets, library scans, verification of indexed files, and scan followed by verification.
- Administrator credentials persist across restarts; an existing nonempty environment password is migrated on first startup. If credentials were lost before upgrading, a one-time setup code is printed to the logs. Keep logs private.
- Settings supports account changes, selection of a library subdirectory within the mounted root, hardware diagnostics, SQLite backup/download/check/optimization, library purge and factory reset. Directory changes require an empty index; other Docker mounts must still be configured at container level.
- Backups are generated daily when idle, retaining seven server-side snapshots; download a copy to retain it independently. Backup files contain sensitive account hashes and metadata.
- Purge clears indexed library data, assignments, metadata, health results and job/audit history but preserves the account and settings. Factory reset also removes account and settings and creates a fresh setup code. Both require the administrator password and typed confirmation; neither deletes or modifies media. Previously saved backups remain available.
- To restore a downloaded SQLite backup manually, stop the container, copy the current config to a secure backup location, replace `/config/scout.db` with the saved database, remove any stale `scout.db-wal` and `scout.db-shm` sidecars from the stopped instance, ensure ownership is correct, then start the container. In-GUI restore is deferred.
- GPU diagnostics list device visibility and available driver capabilities, not verified decode throughput. The AMD/Intel example template exposes the device as an explicit field; existing Extra Parameters mappings continue to work.
- GitHub Actions includes real Flask HTTP tests and a Docker smoke test before publication.

Metadata provider changes, persistent job queues, cross-filesystem moves, rollback, physical track reordering, additional destination/quarantine mounts and comprehensive GPU decode tests remain pending.


## v0.5.0: offline cleanup and issue management

- Dashboard counters open issue-specific, paginated file inventories. Select matching files and preview rescans, integrity checks, English default changes or in-place filename normalization.
- Show pages use compact episode rows with expandable inspection and season selection. Settings has section navigation. All web templates are bundled locally.
- Initial cleanup detects existing season directories under indexed shows, including common French, German, Spanish, Italian, Russian, Japanese and other naming patterns. Canonical names are **lowercase** `season 00`, `season 01`, `season 02`, etc. Filename episode identifiers remain uppercase `S01E01`.
- Preview and explicitly select folder renames. Safe Mode must be OFF to apply. Folder renames preserve all contents, including subtitles and artwork. Existing or overlapping destinations are blocked; no automatic merging or deletion.
- Folder operations have a durable intent journal, conservative reversal and explicit database reconciliation for interrupted renames. Reversal refuses changed folder trees. Linux `renameat2` with no-replace support is required; unsupported filesystems fail rather than overwrite.
- Confirmed bulk plans are stored in SQLite and dispatched by one worker. Queued jobs survive restart; running jobs are marked interrupted, not blindly replayed. Plans are revalidated before dispatch, including Safe Mode and source/destination checks. Cancel queued jobs in Jobs.
- A pre-upgrade database snapshot is made before schema version 5 is initialized. Existing database and settings are preserved. Purge/reset clears the queue and folder journal as well as the library index; media stays untouched.

### Limitations

This is a development release. The queue currently covers confirmed bulk operations; standalone scans and folder cleanup still use the global lock. Cross-filesystem moves, automatic folder merging, general file-operation rollback, quarantine, in-GUI backup restore, full concurrent scheduling, external subtitle renaming and metadata replacement are not included. In-place episode renaming still blocks possible sidecars and uses the existing hard-link-based move engine. Folder cleanup only finds directories represented by indexed media. Rescan after upgrading to take advantage of improved parsing. Actual Unraid FUSE rename compatibility and browser/Docker runtime are not verified locally; CI includes HTTP and Docker smoke tests.
