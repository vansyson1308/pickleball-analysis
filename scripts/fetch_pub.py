"""Fetch an explicitly approved D-PUB manifest, without re-encoding, then analyse it (unless --no-analyze).

Usage: python scripts/fetch_pub.py approved.json [--dry-run] [--device auto] [--no-analyze]
Approval must already be recorded in docs/CURRENT.md > Questions. See
docs/DATA_PUB_CANDIDATES.md for the manifest and licence/provenance requirements.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse


def load_manifest(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict) or value.get("approved") is not True:
        raise ValueError("owner approval is required before fetching D-PUB")
    for field in ("approved_by", "approved_on", "approval_reference"):
        if not isinstance(value.get(field), str) or not value[field].strip():
            raise ValueError(f"missing approval provenance: {field}")
    videos = value.get("videos")
    if not isinstance(videos, list) or not videos:
        raise ValueError("approved manifest needs a non-empty videos list")
    seen = set()
    for item in videos:
        if not isinstance(item, dict) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", item.get("id", "")):
            raise ValueError("video id must be a safe directory name")
        if item["id"] in seen:
            raise ValueError(f"duplicate video id: {item['id']}")
        seen.add(item["id"])
        url = urlparse(item.get("url", ""))
        video_id = parse_qs(url.query).get("v", [""])[0]
        if (
            url.scheme != "https"
            or url.netloc not in ("www.youtube.com", "youtube.com")
            or url.path != "/watch"
            or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id)
            or set(parse_qs(url.query)) != {"v"}
        ):
            raise ValueError("use a canonical https://www.youtube.com/watch?v=VIDEO_ID URL")
        if not isinstance(item.get("licence"), str) or not item["licence"].strip():
            raise ValueError("each video needs its actual licence/permission note")
    return value


def commands(item: dict, directory: Path, device: str) -> tuple[list[str], list[str]]:
    download = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--ignore-config",
        "--no-playlist",
        "--no-overwrites",
        "--write-info-json",
        "--merge-output-format",
        "mp4",
        "--format",
        "bestvideo[height>=1080][height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height>=1080][height<=1080][ext=mp4]",
        "--output",
        str(directory / "source.%(ext)s"),
        "--",
        item["url"],
    ]
    analyze = [
        sys.executable,
        "-m",
        "pickleball_analysis.cli",
        "analyze",
        str(directory / "source.mp4"),
        "--out",
        str(directory / "run"),
        "--device",
        device,
    ]
    return download, analyze


def fetch(manifest: dict, root: Path, *, dry_run: bool, device: str, analyze_after: bool = True) -> None:
    pub = (root / "pub").resolve()
    for item in manifest["videos"]:
        directory = (pub / item["id"]).resolve()
        if directory.parent != pub:
            raise ValueError("destination must remain directly inside PBA_OWN_DIR/pub")
        download, analyze = commands(item, directory, device)
        if dry_run:
            print(json.dumps({"id": item["id"], "download": download, "analyze": analyze if analyze_after else None}))
            continue
        provenance = {**item, **{k: manifest[k] for k in ("approved_by", "approved_on", "approval_reference")}}
        licence = directory / "LICENCE.txt"
        if directory.exists():
            if not licence.is_file() or json.loads(licence.read_text(encoding="utf-8")) != provenance:
                raise ValueError(f"existing directory has different or missing provenance: {directory}")
        directory.mkdir(parents=True, exist_ok=True)
        licence.write_text(json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        try:
            subprocess.run(download, check=True)
        except subprocess.CalledProcessError as exc:
            raise ValueError(
                f"{item['id']}: exactly 1080p MP4 is required; format unavailable or download failed. "
                "No lower-resolution or 4K fallback is allowed. See downloader error above."
            ) from exc
        if not (directory / "source.mp4").is_file():
            raise OSError(f"downloader did not produce {directory / 'source.mp4'}")
        import cv2

        video = cv2.VideoCapture(str(directory / "source.mp4"))
        height = int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))
        video.release()
        if height != 1080:
            raise ValueError(f"{item['id']}: source is {height}p, expected exactly 1080p; analysis refused")
        if analyze_after:
            subprocess.run(analyze, check=True)
        else:  # M8 round 1 (D43): the download only; its size, for the owner's disk
            print(f"{item['id']}: {(directory / 'source.mp4').stat().st_size / 1e6:.1f} MB, not analysed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="print commands; no network or files written")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--no-analyze", action="store_true", help="download only; never run `pba analyze`")
    args = parser.parse_args(argv)
    try:
        manifest = load_manifest(args.manifest)  # Validate approval before touching destinations/network.
        root = os.environ.get("PBA_OWN_DIR")
        if not root:
            raise ValueError("set PBA_OWN_DIR to the footage directory")
        fetch(manifest, Path(root), dry_run=args.dry_run, device=args.device, analyze_after=not args.no_analyze)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"fetch_pub: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
