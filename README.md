# Folder Sync

One-way folder synchronization: the **replica** folder becomes an exact copy of the
**source** folder. New and changed files are copied, and anything in the replica that is
not in the source is deleted. All actions are written to a log file.

## Desktop app (drag & drop)

**Easiest:** double-click **`Folder Sync.app`** in Finder. You can also drag it to the Dock.

On a new computer, double-click `Folder Sync.command` once first. It creates `.venv` and
installs Qt (`PySide6-Essentials`, about 110 MB), then opens the window. If the app is
opened before that setup, it starts the installer for you.

The app runs the code in this folder, so keep `Folder Sync.app` inside the project folder.

Or from a terminal:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python gui.py
```

How to use it:

1. Drag the folder to copy **from** onto **Source**.
2. Drag the folder to copy **to** onto **Replica**. You can also click a box to pick a folder.
3. Set the interval (seconds between syncs), the number of syncs and the log file.
4. Press **Start**. The live log shows in the window. **Stop** halts the sync after the
   current pass.

Before the first sync, the app lists any files in the replica that will be deleted and
asks you to confirm. It remembers your last folders and settings.

## Command line

No extra packages are needed:

```bash
python3 thecode.py <source> <replica> <interval_seconds> <sync_count> <log_file>
# example: sync 5 times, 10 seconds apart
python3 thecode.py ~/Documents/work ~/Backup/work 10 5 ~/Backup/sync.log
```

## Docker

The sync engine runs in a container. The drag & drop window stays a native Mac app,
because a container can't show a Mac window or receive drops from Finder.

On this Mac, Docker is provided by Colima. After a restart, start it once with:

```bash
colima start
```

**With docker compose:** set the folders in `.env`, then run:

```bash
cp .env.example .env          # then edit SOURCE_DIR, REPLICA_DIR, LOG_DIR, INTERVAL, COUNT
docker compose up sync        # run the synchronization (Ctrl+C stops it cleanly)
docker compose run --rm tests # run the tests inside the container
```

**With plain docker:**

```bash
docker build -t folder-sync .
docker run --rm \
  -v ~/Documents/work:/data/source:ro \
  -v ~/Backup/work:/data/replica \
  -v ~/Backup/logs:/data/logs \
  folder-sync /data/source /data/replica 10 5 /data/logs/sync.log
```

Notes:

- The source folder is mounted read-only (`:ro`), so the container can never change it.
- Colima shares only your home folder with containers by default. For folders elsewhere,
  such as external drives under `/Volumes`, add them to `mounts:` in `colima start --edit`.
- Inside the container both folders are always `/data/source` and `/data/replica`, so the
  check that they differ can't see your real paths. Don't mount the same Mac folder as
  both source and replica.

## Tests

```bash
python3 -m unittest test_sync -v
```

## Files

| File | What it is |
|---|---|
| `thecode.py` | Sync engine and command-line interface |
| `gui.py` | Drag & drop desktop window |
| `Folder Sync.app` | macOS app that opens the window |
| `Folder Sync.command` | First-time setup and launcher for macOS |
| `requirements.txt` | Python packages the window needs |
| `test_sync.py` | Tests for the sync logic |
| `Dockerfile` | Container image for the sync engine |
| `docker-compose.yml` | `sync` service and `tests` service |
| `.env.example` | Folder and timing settings for docker compose |
