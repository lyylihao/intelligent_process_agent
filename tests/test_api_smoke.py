import importlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "smoke.db"
    monkeypatch.setenv("PLATFORM_DB_URL", f"sqlite:///{db_path.as_posix()}")

    import backend.db.database as database
    import backend.db.repo as repo
    import backend.main as main

    importlib.reload(database)
    importlib.reload(repo)
    importlib.reload(main)

    with TestClient(main.app) as c:
        yield c


def test_api_smoke_flow(client):
    bom_path = Path(__file__).resolve().parents[1] / "data" / "sample_design_bom.json"
    process_path = Path(__file__).resolve().parents[1] / "data" / "sample_process_input.json"

    design_bom = json.loads(bom_path.read_text(encoding="utf-8"))
    process_spec = json.loads(process_path.read_text(encoding="utf-8"))

    session_resp = client.post("/api/session", json={})
    assert session_resp.status_code == 200
    session_id = session_resp.json()["session_id"]

    pbom_gen = client.post(
        "/api/pbom/generate",
        json={"session_id": session_id, "design_bom_json": design_bom, "product_index": 0},
    )
    assert pbom_gen.status_code == 200
    pbom_v1 = pbom_gen.json()
    assert pbom_v1["version"] == 1

    pbom_rev = client.post(
        "/api/pbom/revise",
        json={"session_id": session_id, "instruction": "把包装纸箱归到包装段"},
    )
    assert pbom_rev.status_code == 200
    pbom_v2 = pbom_rev.json()
    assert pbom_v2["version"] == 2

    route_from_pbom = client.post(
        "/api/route/generate",
        json={"session_id": session_id},
    )
    assert route_from_pbom.status_code == 200
    route_v1 = route_from_pbom.json()
    assert route_v1["version"] == 1

    route_rev = client.post(
        "/api/route/revise",
        json={"session_id": session_id, "instruction": "增加一道去毛刺"},
    )
    assert route_rev.status_code == 200
    route_v2 = route_rev.json()
    assert route_v2["version"] == 2

    route_gen_spec = client.post(
        "/api/route/generate",
        json={"session_id": session_id, "spec_json": process_spec, "product_index": 1},
    )
    assert route_gen_spec.status_code == 200
    assert route_gen_spec.json()["version"] == 3

    pbom_versions = client.get(f"/api/pbom/versions?session_id={session_id}")
    assert pbom_versions.status_code == 200
    assert pbom_versions.json()["versions"] == [1, 2]

    route_versions = client.get(f"/api/route/versions?session_id={session_id}")
    assert route_versions.status_code == 200
    assert route_versions.json()["versions"] == [1, 2, 3]

    latest_pbom = client.get(f"/api/pbom/latest?session_id={session_id}")
    assert latest_pbom.status_code == 200

    latest_route = client.get(f"/api/route/latest?session_id={session_id}")
    assert latest_route.status_code == 200
