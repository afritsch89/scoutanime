<p align="center">
  <img src="assets/icon.png" alt="ScoutAnime logo" width="128">
</p>

# ScoutAnime

**Scan. Classify. Organize.**

ScoutAnime is a self-hosted anime library management tool for Docker, Unraid and Plex users. It scans existing media libraries, identifies potential duplicates, audits audio and subtitle tracks, and helps prepare media for Plex-compatible organization.

> \*\*Development preview (v0.2.0):\*\* ScoutAnime starts with read-only access to your media. Automated bulk processing, classification and audio track reordering are not yet available.

## Features

* Real-time scan progress, file counts, scan speed and estimated time remaining.
* Expandable library browser grouped by inferred show, season and episode.
* SHA-256 exact-file duplicate detection and potential duplicate episode identification.
* English audio and embedded subtitle audits.
* Manual metadata lookup through Jikan (MyAnimeList).
* Individual MKV default-track flag changes and manually confirmed Plex-compatible file moves when write access is enabled.
* Incremental scanning, scheduled scans, persistent SQLite database and scan history.
* Pause, resume and cancel scan controls.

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
    image: ghcr.io/afritsch89/scoutanime:0.2.0
    container\_name: scoutanime
    ports:
      - "8099:8099"
    user: "99:100"
    environment:
      SCOUT\_USER: admin
      SCOUT\_PASSWORD: ${SCOUT\_PASSWORD:?Set SCOUT\_PASSWORD in .env}
      SCAN\_INTERVAL\_HOURS: "0"
    volumes:
      - /path/to/anime:/anime:ro
      - ./config:/config:rw
    restart: unless-stopped
```

Replace `/path/to/anime` with the absolute path to your anime library. The configured user (UID 99, GID 100) must be able to read your media and write to the configuration directory. Adjust the user and directory permissions if necessary.

Create a `.env` file containing a strong, unique password:

```dotenv
SCOUT\_PASSWORD=replace-with-a-strong-password
```

Start the container:

```bash
chmod 600 .env
docker compose up -d
```

Open `http://YOUR-SERVER-IP:8099` and sign in with `admin` and the password you configured.

The registry image must be published and publicly accessible. If it is not available, use the source-build instructions below.

### Build from source

```bash
git clone https://github.com/Janos42us/ScoutAnime.git
cd ScoutAnime
docker build -t scoutanime:local .
```

Use the Compose configuration above, replacing the `image` value with `scoutanime:local`. Create the configuration directory and `.env` file as described above, then start the container with `docker compose up -d`.

## Installation on Unraid

### Install using the Docker template

ScoutAnime includes an Unraid Docker template. Community Applications listing approval is pending; the template can be installed manually without a listing.

1. Ensure Docker is enabled in **Settings → Docker**.
2. Open the Unraid terminal and download the template:

```bash
   mkdir -p /boot/config/plugins/dockerMan/templates-user
   curl -fL https://raw.githubusercontent.com/afritsch89/scoutanime/main/templates/scoutanime.xml \\
     -o /boot/config/plugins/dockerMan/templates-user/my-scoutanime.xml
   mkdir -p /mnt/user/appdata/scoutanime
   chown 99:100 /mnt/user/appdata/scoutanime
   ```

3. Open **Docker → Add Container** and select the ScoutAnime user template.
4. Configure the following settings:

|Setting|Default|Description|
|-|-|-|
|Repository|`ghcr.io/janos42us/scoutanime:0.2.0`|Published container image|
|WebUI port|`8099`|Host port|
|Appdata|`/mnt/user/appdata/scoutanime`|Persistent configuration and database|
|Anime library|`/mnt/user/media\_share/anime`|Change to your actual media share|
|Administrator username|`admin`|WebUI login|
|Administrator password|None|Required; choose a strong password|
|Scan interval|`0`|Hours between scans; zero disables scheduling|

5. Click **Apply** to download and start the container.
6. Open the ScoutAnime container menu and select **WebUI**, or navigate to `http://YOUR-UNRAID-IP:8099`.

The template requires the published image to be available. If it is not available, the source-build method can be used on an Unraid host with the necessary Docker tooling. Do not run two instances on the same port or against the same database.

## Configuration

|Container setting|Default|Purpose|
|-|-|-|
|`/anime`|—|Media library mount (read-only recommended)|
|`/config`|—|Persistent database and application data|
|`SCOUT\_USER`|`admin`|Login username|
|`SCOUT\_PASSWORD`|Required|Login password|
|`SCAN\_INTERVAL\_HOURS`|`0`|Recurring scans; positive integer hours|
|`8099/tcp`|—|Web interface|

ScoutAnime uses HTTP Basic authentication. Run it on a trusted local network or behind an HTTPS reverse proxy. Do not expose it directly to the internet. A browser-based first-run setup wizard is planned but not yet implemented.

## Getting started

1. Start a library scan from the WebUI. The initial scan reads every supported video file to calculate hashes and inspect tracks; it can take considerable time on large libraries.
2. Monitor progress on the dashboard. Scans continue while the browser is closed.
3. Expand shows and seasons to inspect individual media files. Refresh the library view to see newly indexed files.
4. Review duplicate candidates, audio and subtitle issues, and unrecognized episode numbers.
5. Search for metadata as needed. Jikan lookups send the selected show name to an external service; verify the returned match and rating manually.

Subsequent scans reuse successful records for files whose size and modification time have not changed. Pause and cancellation are cooperative; an active media probe may take up to 120 seconds to return.

## File modifications and safety

The default installation mounts media read-only. To enable supported individual edits, back up your media and change the `/anime` mount to read/write (`:rw` in Compose, or the corresponding Unraid path access mode). Recreate the container to apply the change.

* MKV audio and subtitle default flags can be changed without re-encoding. This does not physically reorder tracks. Language tags and track titles must be accurate; Plex playback preferences may override default flags.
* File moves require manually confirmed show, season and episode information. Existing destinations and probable sidecar files block moves. Moves are limited to same-filesystem renames.
* Duplicate candidates require review. ScoutAnime does not automatically delete or quarantine files.
* Changes are logged, but rollback is manual. Back up media before enabling writes and rescan after changes.

## Current limitations and roadmap

The library currently groups files using inferred names and simple `SxxEyy` episode patterns. Absolute episode numbering, movies, multi-episode files and confirmed Plex episode mapping require manual review. Subtitle auditing checks embedded tracks only. Large libraries may have slow initial page rendering.

Planned features include automated metadata matching, configurable age classification (Kids, Family, Teen, Mature, Ecchi, Adult and Unclassified), bulk operations, physical audio track reordering without re-encoding, automatic Plex organization, duplicate quarantine, rollback and first-run setup. Age ratings are not guarantees of suitability; manually review children's libraries.

## Updates and backup

Stop the container before backing up the persistent configuration directory, including `scout.db`. For Docker Compose, update the image tag to the desired release and run:

```bash
docker compose pull
docker compose up -d
```

For Unraid, update the repository tag in the container settings when a new version is released, then apply the changes. Preserve the `/config` mount and credentials. The v0.2.0 database is compatible with existing v0.1.1 scan records.

## Support

Report bugs and request features through [GitHub Issues](https://github.com/Janos42us/ScoutAnime/issues). Include the application version, installation method and relevant logs, with credentials and sensitive paths removed.

```bash
docker logs --tail 100 scoutanime
```

This is an early development release. Core synthetic scan tests have passed, but full Docker runtime and Unraid installation testing have not been completed. No software license has been selected yet.

