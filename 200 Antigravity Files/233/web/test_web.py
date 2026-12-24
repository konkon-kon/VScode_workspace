"""Colocated end-to-end HTTP API tests for web.server."""

from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

from web.server import DEFAULT_DB_PATH, create_server, resolve_db_path


def _request_json(url: str, method: str = "GET", payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def test_full_api_lifecycle_crud_group_rename_renew_and_ics_export(tmp_path: Path) -> None:
    server = create_server(db_path=tmp_path / "test_233.db", host="127.0.0.1", port=0)
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        # 1. Fetch seeded state
        status, state = _request_json(f"{base}/api/state")
        assert status == 200
        assert len(state["groups"]) == 3
        assert len(state["items"]) > 10

        # 2. Rename an Annual Doc Group and persist year filter
        status, grp_resp = _request_json(
            f"{base}/api/groups/grp-2",
            method="PUT",
            payload={"name": "Municipality Office", "visible": True, "activeYears": [2027, 2028]},
        )
        assert status == 200
        assert grp_resp["group"]["name"] == "Municipality Office"

        # 3. Create a new contract item
        status, created = _request_json(
            f"{base}/api/items",
            method="POST",
            payload={
                "title": "Tractor Lease",
                "category": "contract",
                "start": "2026-04-01",
                "end": "2028-03-31",
                "noticeDays": 60,
                "progress": 25,
                "recurrence": "Every 2 Years (Auto-roll)",
                "milestones": [{"date": "2028-01-31", "label": "60d Notice"}],
                "checklist": [{"text": "Inspect equipment", "done": True}],
                "paperless": {"docType": "Rental Contract", "tags": ["233-sync", "cat:contract"]},
            },
        )
        assert status == 201
        item_id = created["item"]["id"]

        # 4. Update notice window (simulates Gantt drag)
        updated_payload = dict(created["item"])
        updated_payload["noticeDays"] = 45
        status, updated = _request_json(f"{base}/api/items/{item_id}", method="PUT", payload=updated_payload)
        assert status == 200
        assert updated["item"]["noticeDays"] == 45

        # 5. Mark Renewed & Auto-Roll forward 2 years
        status, renewed = _request_json(
            f"{base}/api/items/{item_id}/renew",
            method="POST",
            payload={"paperlessDocId": 999, "note": "Extended lease"},
        )
        assert status == 200
        assert renewed["item"]["end"] == "2030-03-31"
        assert renewed["item"]["paperless"]["docId"] == 999
        assert renewed["history"]["previousEndDate"] == "2028-03-31"

        # 6. Export .ics calendar and JSON backup + static assets
        with urllib.request.urlopen(f"{base}/api/export/ics?item_id={item_id}", timeout=5) as resp:
            ics = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "BEGIN:VCALENDAR" in ics
            assert "Tractor Lease" in ics

        with urllib.request.urlopen(f"{base}/api/backup/json", timeout=5) as resp:
            backup = json.loads(resp.read().decode("utf-8"))
            assert resp.status == 200
            assert len(backup["groups"]) == 3

        for asset_path, expected in [
            ("/", "Visual Schedule & Recurring Event Manager"),
            ("/static/styles.css", "--chart-6"),
            ("/static/app.js", "loadStateFromServer"),
        ]:
            with urllib.request.urlopen(f"{base}{asset_path}", timeout=5) as resp:
                body = resp.read().decode("utf-8")
                assert resp.status == 200
                assert expected in body

        # 7. Configure custom Obsidian vault path and read prioritized project tasks
        fake_vault = tmp_path / "ObsidianVault"
        fake_vault.mkdir()
        (fake_vault / "211_D   Active_Tasks.md").write_text(
            "> [!bug]+ [ ] 2026-12-20 | Fix parser crash (AI)\n"
            "> [!todo]+ [ ] 2026-12-21 | Finalize COA codes (Human)\n",
            encoding="utf-8",
        )
        status, settings_resp = _request_json(
            f"{base}/api/settings",
            method="PUT",
            payload={"obsidianVaultPath": str(fake_vault)},
        )
        assert status == 200
        assert settings_resp["vaultExists"] is True
        assert settings_resp["vaultSource"] == "custom"
        assert settings_resp["dbPath"] == str(tmp_path / "test_233.db")
        assert settings_resp["dataDir"] == str(tmp_path)

        status, obs_resp = _request_json(f"{base}/api/obsidian/tasks?project_id=211_D")
        assert status == 200
        assert obs_resp["vaultExists"] is True
        assert [t["priority"] for t in obs_resp["tasks"]] == ["P0", "P1"]
        assert obs_resp["tasks"][0]["title"] == "Fix parser crash"

        # 7b. Add years beyond 2030 via Settings API and change 5-year display window start
        status, yrs_resp = _request_json(
            f"{base}/api/settings/years",
            method="POST",
            payload={"count": 2},
        )
        assert status == 201
        assert yrs_resp["addedYears"] == [2031, 2032]
        assert 2031 in yrs_resp["planYears"]
        assert yrs_resp["createdItemsCount"] >= 8

        status, settings_win = _request_json(
            f"{base}/api/settings",
            method="PUT",
            payload={"displayStartYear": 2027},
        )
        assert status == 200
        assert settings_win["displayStartYear"] == 2027

        # 7c. Rename an annual series item with applyToSeries=True and verify all years update
        series_2027 = next(i for i in yrs_resp["items"] if i["id"] == "g1-farm-plan-2027")
        series_payload = dict(series_2027)
        series_payload["title"] = "営農計画書 (2027)"
        series_payload["applyToSeries"] = True
        status, renamed_series = _request_json(
            f"{base}/api/items/g1-farm-plan-2027",
            method="PUT",
            payload=series_payload,
        )
        assert status == 200
        assert renamed_series["item"]["seriesTitle"] == "営農計画書"
        assert len(renamed_series["items"]) == 7

        # 8. Delete item and verify JSON restore brings it back
        status, deleted = _request_json(f"{base}/api/items/{item_id}", method="DELETE")
        assert status == 200
        assert deleted["deleted"] is True

        status, restored = _request_json(
            f"{base}/api/backup/restore",
            method="POST",
            payload=backup,
        )
        assert status == 200
        assert restored["restored"] is True
        assert any(i["id"] == item_id for i in restored["items"])
    finally:
        server.shutdown()
        server.server_close()


def test_resolve_db_path_priority_order(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    dotenv_dir = tmp_path / "dotenv_data"
    env_dir = tmp_path / "env_data"
    cli_dir = tmp_path / "cli_data"
    explicit_db = tmp_path / "custom.db"

    monkeypatch.delenv("APP_DATA_DIR", raising=False)

    # 1. Default fallback (dev mode)
    path, source = resolve_db_path(env_file=env_file)
    assert path == DEFAULT_DB_PATH.resolve()
    assert source == "default (dev)"

    # 2. .env APP_DATA_DIR
    env_file.write_text(f'# comment\nAPP_DATA_DIR="{dotenv_dir}"\n', encoding="utf-8")
    path, source = resolve_db_path(env_file=env_file)
    assert path == (dotenv_dir / "schedule.db").resolve()
    assert source == ".env APP_DATA_DIR"

    # 3. OS env var APP_DATA_DIR overrides .env
    monkeypatch.setenv("APP_DATA_DIR", str(env_dir))
    path, source = resolve_db_path(env_file=env_file)
    assert path == (env_dir / "schedule.db").resolve()
    assert source == "env APP_DATA_DIR"

    # 4. --data-dir overrides APP_DATA_DIR
    path, source = resolve_db_path(cli_data_dir=cli_dir, env_file=env_file)
    assert path == (cli_dir / "schedule.db").resolve()
    assert source == "cli --data-dir"

    # 5. --db overrides --data-dir
    path, source = resolve_db_path(cli_db=explicit_db, cli_data_dir=cli_dir, env_file=env_file)
    assert path == explicit_db.resolve()
    assert source == "cli --db"
