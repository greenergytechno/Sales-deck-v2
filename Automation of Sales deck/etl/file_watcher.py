"""
file_watcher.py
---------------
Watches one or more folders for new / updated Excel files
and automatically triggers the ETL engine.

Run:  python file_watcher.py [--config etl_config.yaml]
"""

from __future__ import annotations
import argparse
import hashlib
import logging
import os
import sys
import time
from pathlib import Path

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent, FileModifiedEvent

from etl_engine import ETLEngine, load_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("etl_watcher.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("file_watcher")

SUPPORTED_EXTENSIONS = {".xlsx", ".xls"}
SETTLE_SECONDS = 3       # wait N seconds after a change before processing (avoids partial writes)
DEBOUNCE_SECONDS = 10    # ignore repeated events for the same file within this window


class ExcelHandler(FileSystemEventHandler):
    """Handles file system events and triggers ETL."""

    def __init__(self, engine: ETLEngine, file_patterns: list[str]):
        super().__init__()
        self.engine = engine
        self.file_patterns = [p.lstrip("*.").lower() for p in file_patterns]
        self._last_processed: dict[str, float] = {}   # path → timestamp
        self._last_hash: dict[str, str] = {}          # path → MD5 hash

    def on_created(self, event):
        if not event.is_directory:
            self._handle(event.src_path, "CREATED")

    def on_modified(self, event):
        if not event.is_directory:
            self._handle(event.src_path, "MODIFIED")

    def on_moved(self, event):
        # File renamed / moved into the watched folder
        if not event.is_directory:
            self._handle(event.dest_path, "MOVED")

    def _handle(self, path: str, event_type: str) -> None:
        p = Path(path)

        # Check extension
        if p.suffix.lower() not in SUPPORTED_EXTENSIONS:
            return

        # Temp/lock files produced by Excel while open
        if p.name.startswith("~$"):
            return

        # Debounce: skip if recently processed
        now = time.time()
        last = self._last_processed.get(path, 0)
        if now - last < DEBOUNCE_SECONDS:
            logger.debug("Debounced %s event for %s", event_type, path)
            return

        # Wait for write to settle
        time.sleep(SETTLE_SECONDS)

        # Check if file actually changed (by MD5) to avoid spurious triggers
        try:
            new_hash = _md5(path)
        except OSError:
            return

        if self._last_hash.get(path) == new_hash:
            logger.debug("File hash unchanged for %s — skipping", path)
            return

        self._last_hash[path] = new_hash
        self._last_processed[path] = time.time()

        logger.info(">>> Detected %s: %s — starting ETL", event_type, path)
        try:
            result = self.engine.run(path)
            logger.info("<<< ETL complete for %s: %s", p.name, result)
        except Exception as e:
            logger.error("ETL FAILED for %s: %s", path, e)


def _md5(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Watch multiple folders
# ---------------------------------------------------------------------------

def start_watching(config: dict, engine: ETLEngine) -> None:
    fw_cfg = config.get("file_watcher", {})
    watch_paths: list[str] = fw_cfg.get("watch_paths", ["."])
    file_patterns: list[str] = fw_cfg.get("file_patterns", ["*.xlsx"])
    recursive: bool = fw_cfg.get("recursive", False)

    handler = ExcelHandler(engine, file_patterns)
    observer = Observer()

    for folder in watch_paths:
        folder = str(Path(folder).expanduser().resolve())
        if not os.path.isdir(folder):
            logger.warning("Watch path does not exist — skipping: %s", folder)
            continue
        observer.schedule(handler, path=folder, recursive=recursive)
        logger.info("Watching folder: %s  (recursive=%s)", folder, recursive)

    observer.start()
    logger.info("File watcher running. Press Ctrl+C to stop.")

    try:
        while observer.is_alive():
            observer.join(timeout=1)
    except KeyboardInterrupt:
        logger.info("Stopping watcher...")
        observer.stop()
    observer.join()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Excel ETL File Watcher")
    parser.add_argument("--config", default="etl_config.yaml", help="Path to etl_config.yaml")
    parser.add_argument(
        "--run-once",
        metavar="FILE",
        help="Process a single file immediately (no watching). Useful for backfill.",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    engine = ETLEngine(config)

    if args.run_once:
        logger.info("One-shot mode: processing %s", args.run_once)
        result = engine.run(args.run_once)
        logger.info("Result: %s", result)
    else:
        start_watching(config, engine)


if __name__ == "__main__":
    main()
