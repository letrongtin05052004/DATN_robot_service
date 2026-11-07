"""Relabel the most recent samples atomically while preserving rollback data."""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("session", type=Path)
    parser.add_argument("source")
    parser.add_argument("target")
    parser.add_argument("count", type=int)
    args = parser.parse_args()

    metadata = args.session / "metadata.jsonl"
    rows = [json.loads(line) for line in metadata.read_text(encoding="utf-8").splitlines()]
    source_indices = [index for index, row in enumerate(rows) if row["label"] == args.source]
    if len(source_indices) < args.count:
        raise SystemExit(f"Only {len(source_indices)} {args.source} samples; cannot move {args.count}")

    selected = source_indices[-args.count:]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = metadata.with_name(f"metadata.before_relabel_{stamp}.jsonl")
    shutil.copy2(metadata, backup)
    target_dir = args.session / args.target
    target_dir.mkdir(exist_ok=True)
    manifest = []

    for sequence, index in enumerate(selected, start=1):
        row = rows[index]
        old_relative = Path(row["image"])
        old_path = args.session / old_relative
        suffix = old_path.suffix.lower()
        new_name = f"{args.target}_relabel_{stamp}_{sequence:05d}{suffix}"
        new_relative = Path(args.target) / new_name
        new_path = args.session / new_relative
        if not old_path.exists():
            raise SystemExit(f"Missing source image: {old_path}")
        if new_path.exists():
            raise SystemExit(f"Target already exists: {new_path}")
        shutil.move(str(old_path), str(new_path))
        manifest.append({"old": old_relative.as_posix(), "new": new_relative.as_posix()})
        row["label"] = args.target
        row["image"] = new_relative.as_posix()
        row["relabelled_from"] = args.source
        row["relabelled_at"] = datetime.now().isoformat(timespec="seconds")

    temporary = metadata.with_suffix(".jsonl.tmp")
    temporary.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    temporary.replace(metadata)
    manifest_path = args.session / f"relabel_manifest_{stamp}.json"
    manifest_path.write_text(
        json.dumps(
            {
                "source": args.source,
                "target": args.target,
                "count": args.count,
                "metadata_backup": backup.name,
                "files": manifest,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps({"moved": args.count, "backup": str(backup), "manifest": str(manifest_path)}))


if __name__ == "__main__":
    main()
