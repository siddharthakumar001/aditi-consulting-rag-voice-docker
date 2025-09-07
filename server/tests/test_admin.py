import base64
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

ADMIN_USER = "ASIPL2485"
ADMIN_PASS = "JaiMataDi@12"


def basic_auth_header(username: str, password: str) -> dict:
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def test_admin_docs_unauthorized():
    resp = client.get("/api/admin/docs")
    assert resp.status_code == 401


def test_admin_docs_authorized(monkeypatch):
    # Patch the list_documents function imported in main to avoid DB dependency
    monkeypatch.setattr("app.main.list_documents", lambda: {"documents": []})
    resp = client.get("/api/admin/docs", headers=basic_auth_header(ADMIN_USER, ADMIN_PASS))
    assert resp.status_code == 200
    assert resp.json() == {"documents": []}


def test_admin_upload_authorized(monkeypatch, tmp_path):
    # Patch ingest_paths to avoid heavy processing and filesystem writes
    monkeypatch.setattr("app.main.ingest_paths", lambda paths: {"ok": True, "indexed": len(paths)})

    data = {
        'files': ('test.txt', b'hello world', 'text/plain')
    }
    resp = client.post("/api/admin/upload", files=[('files', ('test.txt', b'hello world', 'text/plain'))], headers=basic_auth_header(ADMIN_USER, ADMIN_PASS))
    assert resp.status_code == 200
    json = resp.json()
    assert json.get('ok') is True
