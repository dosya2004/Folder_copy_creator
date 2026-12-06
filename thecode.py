"""
One-way folder synchronization: makes the replica an exact copy of the source.

Usage:
    python sync.py <source> <replica> <interval_seconds> <sync_count> <log_file>
"""

import argparse
import hashlib
import logging
import shutil
import sys
import time
from pathlib import Path

CHUNK_SIZE = 64 * 1024
logger = logging.getLogger("sync")


def setup_logging(log_file: Path) -> None:
    """Log to both the console and the log file."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("%(asctime)s %(levelname)s: %(message)s")

    file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
    file_handler.setFormatter(formatter)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    logger.setLevel(logging.INFO)
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)


def file_md5(path: Path) -> str:
    """Return the MD5 hex digest of a file, read in chunks."""
    md5 = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            md5.update(chunk)
    return md5.hexdigest()


def files_are_equal(source_file: Path, replica_file: Path) -> bool:
    """Compare sizes first (cheap), then MD5 of the content."""
    if source_file.stat().st_size != replica_file.stat().st_size:
        return False
    return file_md5(source_file) == file_md5(replica_file)


def is_real_dir(path: Path) -> bool:
    """True for a directory, False for a symlink pointing to one."""
    return path.is_dir() and not path.is_symlink()


def remove_path(path: Path, relative: Path) -> None:
    """Delete a file, symlink or whole directory tree from the replica."""
    if is_real_dir(path):
        shutil.rmtree(path)
        logger.info(f"Removed directory: {relative}")
    else:
        path.unlink()
        logger.info(f"Removed file: {relative}")


def remove_extra_items(source: Path, replica: Path) -> None:
    """Remove everything in the replica that is missing in the source
    or has a different type there (file vs directory)."""
    # Collect the list first: never delete while rglob is still walking.
    for item in list(replica.rglob("*")):
        if not item.exists() and not item.is_symlink():
            continue  # already removed together with its parent directory
        relative = item.relative_to(replica)
        source_item = source / relative

        same_type = source_item.exists() and is_real_dir(source_item) == is_real_dir(item)
        if not same_type:
            try:
                remove_path(item, relative)
            except OSError as e:
                logger.error(f"Cannot remove {relative}: {e}")


def copy_new_and_changed(source: Path, replica: Path) -> None:
    """Create missing directories and copy new or changed files."""
    for source_item in source.rglob("*"):
        relative = source_item.relative_to(source)
        replica_item = replica / relative

        try:
            if is_real_dir(source_item):
                if not replica_item.exists():
                    replica_item.mkdir(parents=True)
                    logger.info(f"Created directory: {relative}")
            elif not replica_item.exists():
                shutil.copy2(source_item, replica_item)
                logger.info(f"Created file: {relative}")
            elif not files_are_equal(source_item, replica_item):
                shutil.copy2(source_item, replica_item)
                logger.info(f"Updated file: {relative}")
        except OSError as e:
            logger.error(f"Cannot copy {relative}: {e}")


def synchronize(source: Path, replica: Path) -> None:
    """Run one full synchronization pass."""
    if not source.is_dir():
        raise FileNotFoundError(f"Source folder is not available: {source}")
    replica.mkdir(parents=True, exist_ok=True)
    remove_extra_items(source, replica)
    copy_new_and_changed(source, replica)


def run(source: Path, replica: Path, interval: int, count: int) -> None:
    """Synchronize `count` times, waiting `interval` seconds between starts."""
    for number in range(1, count + 1):
        started = time.monotonic()
        logger.info(f"Synchronization #{number} of {count} started")
        try:
            synchronize(source, replica)
            logger.info(f"Synchronization #{number} finished")
        except OSError as e:
            # One failed pass should not stop the remaining ones.
            logger.error(f"Synchronization #{number} failed: {e}")

        if number < count:
            elapsed = time.monotonic() - started
            time.sleep(max(0.0, interval - elapsed))

    logger.info(f"All {count} synchronizations done")


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def non_negative_int(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 or greater")
    return number


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="One-way synchronization of a source folder to a replica folder."
    )
    parser.add_argument("source", type=Path, help="path to the source folder")
    parser.add_argument("replica", type=Path, help="path to the replica folder")
    parser.add_argument("interval", type=non_negative_int,
                        help="seconds between synchronizations")
    parser.add_argument("count", type=positive_int,
                        help="number of synchronizations to perform")
    parser.add_argument("log_file", type=Path, help="path to the log file")
    return parser.parse_args()


def validate_paths(source: Path, replica: Path) -> str | None:
    """Return an error message, or None if the paths are fine."""
    if not source.is_dir():
        return f"Source folder does not exist: {source}"
    src, rep = source.resolve(), replica.resolve()
    if src == rep:
        return "Source and replica must be different folders"
    if src in rep.parents or rep in src.parents:
        return "Source and replica must not be inside each other"
    if replica.exists() and not replica.is_dir():
        return f"Replica path exists and is not a folder: {replica}"
    return None


def main() -> int:
    args = parse_args()

    error = validate_paths(args.source, args.replica)
    if error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    try:
        setup_logging(args.log_file)
    except OSError as e:
        print(f"Error: cannot open log file {args.log_file}: {e}", file=sys.stderr)
        return 1

    logger.info(f"Source: {args.source.resolve()}")
    logger.info(f"Replica: {args.replica.resolve()}")
    logger.info(f"Interval: {args.interval} s, synchronizations: {args.count}")

    try:
        run(args.source, args.replica, args.interval, args.count)
    except KeyboardInterrupt:
        logger.info("Stopped by user")
    return 0


if __name__ == "__main__":
    sys.exit(main())