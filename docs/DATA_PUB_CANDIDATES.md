# D-PUB - three approved v1 reference clips

Updated 2026-11-11 after DECISIONS D16-D18. The downloaded `pirates-women`, `pirates-orlando-men` and `pirates-daytona`
are the real-footage referee for v1; QC/owner provide D-PUB-GT. Women remains the reported hard case. No further downloads approved.
The sources were published at up to 3840x2160 and downloaded at exactly 1920x1080. Durations below are source duration, not active play.
Actual footage inspection supersedes the original thumbnail-based placement descriptions: the three approved clips are low corner
views (about 1.7-2.0 m), with captions, edits and crops. The women's far-left corner is outside the frame. All require manual calibration.
Other candidates remain unverified and unapproved. Runtime is reported by stage, not a v1 gate (D18).

| ID | Public video | Duration | Available resolution | Visible placement / development value | Licence |
|---|---|---:|---|---|---|
| pirates-daytona | [Seniors vs Youngsters — men's doubles 4.5](https://www.youtube.com/watch?v=vTDFmZ6VOJw) | 15:32 | 3840×2160 | [Frame](https://i.ytimg.com/vi/vTDFmZ6VOJw/maxresdefault.jpg): outdoor low corner view; whole court, spectators beside fence | Standard licence; no CC/permission found |
| pirates-orlando-men | [What 4.5+ Men's Doubles Looks Like in Orlando](https://www.youtube.com/watch?v=sObgiwTUx58) | 16:14 | 3840×2160 | [Frame](https://i.ytimg.com/vi/sObgiwTUx58/maxresdefault.jpg): indoor low corner view; dark walls, near player can cover a corner | Standard licence; no CC/permission found |
| pirates-senior-outdoor | [4.5+ Senior Men's Doubles](https://www.youtube.com/watch?v=be1V2VHIKM0) | 18:21 | 3840×2160 | [Frame](https://i.ytimg.com/vi/be1V2VHIKM0/maxresdefault.jpg): outdoor baseline, right offset, elevated slightly above heads; shadows and adjacent-court people | Standard licence; no CC/permission found |
| pirates-senior-indoor | [4.5 Senior Men's Doubles in Orlando](https://www.youtube.com/watch?v=GTJz4drz1d8) | 18:17 | 3840×2160 | [Frame](https://i.ytimg.com/vi/GTJz4drz1d8/maxresdefault.jpg): indoor baseline, right offset; full green/blue court and wall scoreboard | Standard licence; no CC/permission found |
| pirates-women | [Intense 4.5+ Women's Doubles](https://www.youtube.com/watch?v=ipCL2y3YhXM) | 15:08 | 3840×2160 | [Frame](https://i.ytimg.com/vi/ipCL2y3YhXM/maxresdefault.jpg): indoor low corner view; far-left corner outside frame, neighbouring courts and similar outfits | Standard licence; no CC/permission found |
| pirates-mixed | [What 4.5+ Mixed Doubles Looks Like in Orlando](https://www.youtube.com/watch?v=ZezJ20BkxTQ) | 26:49 | 3840×2160 | [Frame](https://i.ytimg.com/vi/ZezJ20BkxTQ/maxresdefault.jpg): indoor baseline, left offset; whole court, adjacent people and dark background | Standard licence; no CC/permission found |

The metadata reports no licence field; **standard licence is the conservative classification, not a grant of reuse rights**.
No Creative Commons candidate meeting the duration/angle criteria was verified. Owner options are to approve specific IDs for internal
development with the appropriate permission, request permission from the publisher first, or supply a CC/permission-backed alternative.
No messages have been sent to publishers. The list deliberately excludes the sideline-only Midwest Showcase and Bad Pickleball
Pickletopia final, and the PPA multi-camera broadcast results. Score graphics in the selected videos are a possible detector confound;
do not use them as ground truth.

## Fetch only the approved IDs recorded in CURRENT › Questions

Install the optional downloader with `pip install -e .[pub]`; FFmpeg must be on PATH to merge video/audio streams.
Create an untracked manifest **only after** the owner approves its exact IDs. Example schema (deliberately unapproved):

```json
{
  "approved": false,
  "approved_by": "",
  "approved_on": "",
  "approval_reference": "",
  "videos": [
    {
      "id": "pirates-daytona",
      "url": "https://www.youtube.com/watch?v=vTDFmZ6VOJw",
      "licence": "Standard licence; permission/owner decision reference must be recorded here"
    }
  ]
}
```

`approval_reference` points to the owner decision recorded in CURRENT (or its archived hand-back). Do not set `approved` on the
owner's behalf. Once approved, `python scripts/fetch_pub.py approved.json --dry-run` prints commands without network or file writes;
omit `--dry-run` to fetch. `PBA_OWN_DIR` must be set. Each item produces `pub/<id>/source.mp4`, `source.info.json`, `LICENCE.txt`
(source URL, licence note and approval provenance), and `pub/<id>/run/` from `pba analyze`.
The script uses [yt-dlp's format selection](https://github.com/yt-dlp/yt-dlp#format-selection) for the best MP4 video at exactly 1080p
plus M4A audio, or a combined MP4 at exactly 1080p. Both branches enforce `height>=1080` and `height<=1080`; unavailable formats
fail clearly, with no 720p or 2160p fallback. Merging uses stream copy, never re-encoding. It also checks the saved file's height before
analysis, including resumed downloads. Missing approval, path traversal, playlists and destination provenance mismatches are rejected.
