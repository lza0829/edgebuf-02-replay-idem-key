"""抽键再放：首打成功后抽掉合并键封印，同键再放必须红（错码合并键空），不冒第二批落。"""
import sys

import pytest
from fastapi.testclient import TestClient

from app import db  # noqa: E402
from app.main import app  # noqa: E402

K1 = "RPL-K1"


@pytest.fixture()
def client(隔离库):
    with TestClient(app) as c:
        c.post("/api/清场归零")
        c.post("/api/灌一撮帧", json={"条数": 3})
        c.post("/api/钉确认水位", json={})
        c.post("/api/灌一撮帧", json={"条数": 3})
        c.post("/api/开补传窗", json={})
        yield c


def test_抽掉合并键再放红(client):
    r = client.post("/api/冲补一截", json={"请求键": K1})
    assert r.status_code == 200
    首 = r.json()
    assert 首["合并键"].startswith("补并-")
    云前 = client.get("/api/列表/云落册").json()
    assert len(云前) == 首["落数"]

    # 抽键：把轨侧封印删掉，云落册仍在
    c = db.连接()
    try:
        c.execute("DELETE FROM 合并键封印 WHERE 请求键=?", (K1,))
        c.commit()
    finally:
        c.close()
    assert client.get("/api/合并键封印", params={"请求键": K1}).json() == []

    r2 = client.post("/api/冲补一截", json={"请求键": K1})
    assert r2.status_code == 400
    assert "合并键空" in r2.json()["detail"]

    # 没冒第二批落，也没偷偷补建封印
    云后 = client.get("/api/列表/云落册").json()
    assert len(云后) == len(云前)
    assert client.get("/api/合并键封印").json() == []

    # 缓核对红：无印云落可观测
    k = client.get("/api/缓核对").json()
    assert k["幂等核对"] == "未过"
    assert k["无印云落"] == len(云前)


def test_抽键后重开新窗同键仍红(client):
    r = client.post("/api/冲补一截", json={"请求键": K1})
    assert r.status_code == 200
    窗号 = r.json()["窗号"]
    c = db.连接()
    try:
        c.execute("DELETE FROM 合并键封印 WHERE 请求键=?", (K1,))
        c.commit()
    finally:
        c.close()
    # 显式带着已收的旧窗号再放，错码仍是合并键空而非窗已收
    r2 = client.post(
        "/api/冲补一截", json={"请求键": K1, "窗号": 窗号}
    )
    assert r2.status_code == 400
    assert "合并键空" in r2.json()["detail"]


def test_抽键红后清场同键再绿(client):
    r = client.post("/api/冲补一截", json={"请求键": K1})
    assert r.status_code == 200
    c = db.连接()
    try:
        c.execute("DELETE FROM 合并键封印 WHERE 请求键=?", (K1,))
        c.commit()
    finally:
        c.close()
    r2 = client.post("/api/冲补一截", json={"请求键": K1})
    assert r2.status_code == 400

    # 清场后同键新窗重开：恒一绿
    client.post("/api/清场归零")
    client.post("/api/灌一撮帧", json={"条数": 2})
    client.post("/api/钉确认水位", json={})
    client.post("/api/灌一撮帧", json={"条数": 4})
    client.post("/api/开补传窗", json={})
    g = client.post("/api/冲补一截", json={"请求键": K1})
    assert g.status_code == 200
    body = g.json()
    assert body["重放"] is False
    assert body["合并键"].startswith("补并-")
    g2 = client.post("/api/冲补一截", json={"请求键": K1})
    assert g2.status_code == 200
    回声 = g2.json()
    assert 回声["重放"] is True
    assert 回声["窗号"] == body["窗号"]
    assert 回声["落号摘要"] == body["落号摘要"]
    k = client.get("/api/缓核对").json()
    assert k["幂等核对"] == "通过"
