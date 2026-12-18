"""Safe SQLite online backup, retention pruning, off-host copy and restore CLI."""

import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import storage

BACKUP_PREFIX = "onersene-"
BACKUP_SUFFIX = ".db"
DEFAULT_KEEP_DAYS = 14
DEFAULT_KEEP_MIN = 7


def default_backup_dir():
    configured = os.environ.get("ONERSENE_BACKUP_DIR", "").strip()
    return Path(configured) if configured else storage.database_path().parent / "backups"


def default_remote_dir():
    configured = os.environ.get("ONERSENE_BACKUP_REMOTE_DIR", "").strip()
    return Path(configured) if configured else None


def verify_sqlite(path):
    """Run SQLite PRAGMA integrity_check on a database file."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Veritabanı dosyası bulunamadı: {path}")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        rows = conn.execute("PRAGMA integrity_check").fetchall()
        if rows != [("ok",)]:
            details = "; ".join(row[0] for row in rows)
            raise RuntimeError(f"Bütünlük kontrolü başarısız: {details}")
        return True
    finally:
        conn.close()


def create_backup(
    db_path=None,
    backup_dir=None,
    remote_dir=None,
    keep_days=None,
    keep_min=DEFAULT_KEEP_MIN,
    now=None,
):
    """Create a consistent SQLite backup using the online backup API."""
    source_path = Path(db_path) if db_path else storage.database_path()
    if not source_path.is_file():
        raise FileNotFoundError(f"Kaynak veritabanı bulunamadı: {source_path}")

    target_dir = Path(backup_dir) if backup_dir else default_backup_dir()
    target_dir.mkdir(parents=True, exist_ok=True)

    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = target_dir / f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}"
    counter = 1
    while backup_path.exists():
        backup_path = target_dir / f"{BACKUP_PREFIX}{stamp}-{counter}{BACKUP_SUFFIX}"
        counter += 1

    tmp_path = backup_path.with_suffix(".db.tmp")
    src = sqlite3.connect(source_path, timeout=10)
    dst = sqlite3.connect(tmp_path)
    try:
        src.backup(dst)
    except Exception:
        dst.close()
        tmp_path.unlink(missing_ok=True)
        raise
    finally:
        src.close()
    dst.close()

    try:
        verify_sqlite(tmp_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    tmp_path.replace(backup_path)

    remote_copy = None
    effective_remote = Path(remote_dir) if remote_dir is not None else default_remote_dir()
    if effective_remote:
        effective_remote.mkdir(parents=True, exist_ok=True)
        remote_copy = effective_remote / backup_path.name
        shutil.copy2(backup_path, remote_copy)

    if keep_days is None:
        try:
            keep_days = int(os.environ.get("ONERSENE_BACKUP_KEEP_DAYS", str(DEFAULT_KEEP_DAYS)))
        except ValueError:
            keep_days = DEFAULT_KEEP_DAYS
    pruned = prune_backups(target_dir, keep_days=keep_days, keep_min=keep_min, now=now)
    return {"backup": backup_path, "remote": remote_copy, "pruned": pruned}


def list_backups(backup_dir=None):
    target_dir = Path(backup_dir) if backup_dir else default_backup_dir()
    if not target_dir.is_dir():
        return []
    files = [
        p for p in target_dir.iterdir()
        if p.is_file() and p.name.startswith(BACKUP_PREFIX) and p.name.endswith(BACKUP_SUFFIX)
    ]
    return sorted(files, key=lambda p: (p.stat().st_mtime, p.name), reverse=True)


def prune_backups(backup_dir, keep_days=DEFAULT_KEEP_DAYS, keep_min=DEFAULT_KEEP_MIN, now=None):
    """Remove backups older than keep_days while always keeping at least keep_min latest copies."""
    if keep_days <= 0:
        return []
    cutoff = (now or datetime.now(timezone.utc)).timestamp() - keep_days * 86400
    backups = list_backups(backup_dir)
    removed = []
    for index, path in enumerate(backups):
        if index < keep_min:
            continue
        if path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)
            removed.append(path)
    return removed


def restore_backup(backup_file, db_path=None, safety_dir=None):
    """Verify a backup and restore it safely over the target SQLite database."""
    backup_path = Path(backup_file)
    verify_sqlite(backup_path)

    target_path = Path(db_path) if db_path else storage.database_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    safety_copy = None
    if target_path.is_file():
        snap_dir = Path(safety_dir) if safety_dir else default_backup_dir()
        snap_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safety_copy = snap_dir / f"pre-restore-{stamp}{BACKUP_SUFFIX}"
        src = sqlite3.connect(target_path, timeout=10)
        dst = sqlite3.connect(safety_copy)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    # Remove stale WAL/SHM sidecar files before replacing the main DB file.
    for suffix in ("-wal", "-shm"):
        Path(str(target_path) + suffix).unlink(missing_ok=True)

    tmp_restore = target_path.with_suffix(".restore.tmp")
    shutil.copy2(backup_path, tmp_restore)
    tmp_restore.replace(target_path)
    verify_sqlite(target_path)
    return {"restored": target_path, "safetyBackup": safety_copy}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Önersene SQLite yedekleme ve geri yükleme aracı")
    sub = parser.add_subparsers(dest="command", required=True)

    p_backup = sub.add_parser("backup", help="Güvenli çevrimiçi yedek al")
    p_backup.add_argument("--db", help="Kaynak SQLite dosyası")
    p_backup.add_argument("--dir", help="Yedek klasörü")
    p_backup.add_argument("--remote-dir", help="Sunucu dışı yedek kopyalama klasörü")
    p_backup.add_argument("--keep-days", type=int, help="Eski yedek saklama süresi (gün)")
    p_backup.add_argument("--keep-min", type=int, default=DEFAULT_KEEP_MIN, help="En az korunacak yedek sayısı")

    p_restore = sub.add_parser("restore", help="Doğrulanmış bir yedekten geri yükle")
    p_restore.add_argument("backup_file", help="Geri yüklenecek yedek dosyası")
    p_restore.add_argument("--db", help="Hedef SQLite dosyası")

    p_verify = sub.add_parser("verify", help="Yedek dosyasının bütünlüğünü kontrol et")
    p_verify.add_argument("backup_file", help="Doğrulanacak dosya")

    p_list = sub.add_parser("list", help="Mevcut yedekleri listele")
    p_list.add_argument("--dir", help="Yedek klasörü")

    args = parser.parse_args(argv)
    if args.command == "backup":
        result = create_backup(
            db_path=args.db,
            backup_dir=args.dir,
            remote_dir=args.remote_dir,
            keep_days=args.keep_days,
            keep_min=args.keep_min,
        )
        print(f"Yedek alındı: {result['backup']}")
        if result["remote"]:
            print(f"Uzak kopya: {result['remote']}")
        if result["pruned"]:
            print(f"Silinen eski yedek sayısı: {len(result['pruned'])}")
        return 0
    if args.command == "restore":
        result = restore_backup(args.backup_file, db_path=args.db)
        print(f"Geri yüklendi: {result['restored']}")
        if result["safetyBackup"]:
            print(f"Geri yükleme öncesi emniyet yedeği: {result['safetyBackup']}")
        return 0
    if args.command == "verify":
        verify_sqlite(args.backup_file)
        print(f"Bütünlük doğrulandı: {args.backup_file}")
        return 0
    if args.command == "list":
        for item in list_backups(args.dir):
            print(item)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
