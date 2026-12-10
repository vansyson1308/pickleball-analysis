"""Tests for WP6 (AC-8.6): private link with >=128-bit token, single-job scoping, Vietnamese 403 on wrong/expired
token, "Tôi đã tải xong" immediate deletion, expiry window deletion, and privacy-safe app.log line."""

from __future__ import annotations

import http.client
import json
import threading
import time
from pathlib import Path

from pickleball_analysis.app.links import LINK_FILE, reap_expired
from pickleball_analysis.app.server import make_app
from pickleball_analysis.config import load_config


def _make_finished_job(lib: Path, name: str, player_name: str = "Nguyễn Văn A") -> Path:
    d = lib / name
    (d / "run" / "fonts").mkdir(parents=True)
    (d / "source.mp4").write_bytes(b"video-data")
    (d / "package.zip").write_bytes(b"zip-data")
    (d / "status.json").write_text(json.dumps({"state": "done", "progress": 1.0}), encoding="utf-8")
    (d / "run" / "names.json").write_text(json.dumps({"A1": player_name}, ensure_ascii=False), encoding="utf-8")
    (d / "run" / "report.html").write_text(f"<!doctype html><html lang='vi'><h1>{name}</h1></html>", encoding="utf-8")
    (d / "run" / "report.pdf").write_bytes(b"%PDF-1.4")
    (d / "run" / "game_state.json").write_text('{"schema":"pba.game_state","version":1}', encoding="utf-8")
    (d / "run" / "fonts" / "test.woff2").write_bytes(b"wOF2")
    return d


def _req(port: int, method: str, path: str, headers: dict | None = None) -> tuple[int, dict, bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path, headers=headers or {})
        resp = conn.getresponse()
        return resp.status, dict(resp.getheaders()), resp.read()
    finally:
        conn.close()


def test_private_link_scope_403_done_delete_and_log(tmp_path):
    assert load_config().app.link_hours == 72
    lib = tmp_path / "lib"
    lib.mkdir()
    j1 = _make_finished_job(lib, "2026-12-11_match1", player_name="Trần Minh Quân")
    j2 = _make_finished_job(lib, "2026-12-11_match2", player_name="Lê Thị Hoa")

    srv, _ = make_app(lib, port=0, token="owner-secret", link_hours=72)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        # Owner sees both matches with private links and window expiry
        code, _, body = _req(port, "GET", "/api/matches", {"X-PBA-Token": "owner-secret"})
        assert code == 200
        rows = {r["id"]: r for r in json.loads(body)["matches"]}
        assert rows["2026-12-11_match1"]["share_link"] and rows["2026-12-11_match1"]["expires"]
        tok1 = rows["2026-12-11_match1"]["share_link"].strip("/").split("/")[-1]
        assert len(tok1) >= 24  # >= 128 bits of entropy (192 bits urlsafe base64)

        # Student landing page (no owner cookie/token, no accounts)
        code, hdrs, body = _req(port, "GET", f"/s/{tok1}/")
        assert code == 200 and "text/html" in hdrs["Content-Type"]
        html = body.decode("utf-8")
        assert "Tôi đã tải xong" in html and f"/s/{tok1}/report.html" in html and f"/s/{tok1}/report.pdf" in html
        assert f"/s/{tok1}/package.zip" in html

        # Student can read report, PDF, game_state, source, fonts, package of job 1
        for rel, want in (
            ("report.html", b"2026-12-11_match1"),
            ("report.pdf", b"%PDF-1.4"),
            ("game_state.json", b"pba.game_state"),
            ("source.mp4", b"video-data"),
            ("package.zip", b"zip-data"),
            ("fonts/test.woff2", b"wOF2"),
        ):
            c, _, b = _req(port, "GET", f"/s/{tok1}/{rel}")
            assert c == 200 and want in b, (rel, c)

        # Student CANNOT escape to job 2, private config files, or owner API
        for bad in (
            f"/s/{tok1}/../2026-12-11_match2/run/report.html",
            f"/s/{tok1}/share_link.json",
            f"/s/{tok1}/names.json",
            "/s/wrong-token-0123456789abcdef/",
            "/api/matches",
            "/files/2026-12-11_match2/run/report.html",
        ):
            c, _, b = _req(port, "GET", bad)
            assert c == 403, (bad, c)
            assert tok1.encode() not in b

        # Wrong token gets Vietnamese HTML 403 page without leaking token
        c, hdrs, b = _req(port, "GET", "/s/wrong-token-0123456789abcdef/")
        assert c == 403 and "text/html" in hdrs["Content-Type"]
        assert "hết hạn" in b.decode("utf-8").lower() and "wrong-token" not in b.decode("utf-8")

        # Clicking "Tôi đã tải xong" deletes entire job 1 folder and logs 1 privacy-safe line
        c, _, b = _req(port, "POST", f"/s/{tok1}/done")
        assert c == 200 and "Đã xoá" in b.decode("utf-8")
        assert not j1.exists() and j2.exists()

        # Re-using deleted token now gets Vietnamese 403
        c, _, _ = _req(port, "GET", f"/s/{tok1}/")
        assert c == 403

        # Expiry window deletion for job 2
        link2 = json.loads((j2 / LINK_FILE).read_text(encoding="utf-8"))
        tok2 = link2["token"]
        link2["expires_ts"] = time.time() - 5.0
        (j2 / LINK_FILE).write_text(json.dumps(link2), encoding="utf-8")
        c, _, b = _req(port, "GET", f"/s/{tok2}/")
        assert c == 403 and "hết hạn" in b.decode("utf-8").lower()
        assert not j2.exists()

        # Verify app.log contains one line per deletion with job id + reason, NO player names, NO tokens
        log_text = (lib / "app.log").read_text(encoding="utf-8")
        assert "delete job=2026-12-11_match1 reason=downloaded" in log_text
        assert "delete job=2026-12-11_match2 reason=expired" in log_text
        assert "Trần Minh Quân" not in log_text and "Lê Thị Hoa" not in log_text
        assert tok1 not in log_text and tok2 not in log_text
    finally:
        srv.shutdown()
        srv.server_close()


def test_corrupt_link_record_defaults_to_delete(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    j = _make_finished_job(lib, "2026-12-11_corrupt")
    (j / LINK_FILE).write_text("{corrupt", encoding="utf-8")
    removed = reap_expired(lib)
    assert removed == ["2026-12-11_corrupt"] and not j.exists()
