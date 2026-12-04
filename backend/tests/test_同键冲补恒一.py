"""同键冲补恒一：RPL-K1 连打两次只汇成一批云落，合并键可核、回声同源。"""
from pathlib import Path
import sys
import threading

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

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


def _冲(client, 键):
    return client.post("/api/冲补一截", json={"请求键": 键})


def test_同键两打只一批落(client):
    r1 = _冲(client, K1)
    assert r1.status_code == 200, r1.text
    首 = r1.json()
    落数首 = 首["落数"]
    assert 落数首 >= 1
    assert 首["合并键"].startswith("补并-")
    assert 首["重放"] is False

    r2 = _冲(client, K1)
    assert r2.status_code == 200, r2.text
    再 = r2.json()
    assert 再["重放"] is True
    # 同键重放：窗号与落摘要必须跟首打一样，且不新落
    assert 再["窗号"] == 首["窗号"]
    assert 再["落号摘要"] == 首["落号摘要"]
    assert 再["落号集"] == 首["落号集"]
    assert 再["合并键"] == 首["合并键"]

    云 = client.get("/api/列表/云落册").json()
    assert len(云) == 落数首
    印 = client.get("/api/合并键封印", params={"请求键": K1}).json()
    assert len(印) == 1
    assert 印[0]["态"] == "封印"
    assert 印[0]["落号摘要"] == 首["落号摘要"]


def test_同键双线程只一批落(client):
    结果 = []

    def 打():
        with TestClient(app) as c:
            结果.append(_冲(c, K1).json())

    t = threading.Thread(target=打)
    t.start()
    结果.append(_冲(client, K1).json())
    t.join()

    assert len(结果) == 2
    合并键 = {r["合并键"] for r in 结果}
    窗号 = {r["窗号"] for r in 结果}
    摘要 = {r["落号摘要"] for r in 结果}
    assert len(合并键) == 1
    assert len(窗号) == 1
    assert len(摘要) == 1
    云 = client.get("/api/列表/云落册").json()
    assert len(云) == 结果[0]["落数"]
    帧号 = [r["帧号"] for r in 云]
    assert len(帧号) == len(set(帧号))


def test_邻键合并键禁串(client):
    r1 = _冲(client, K1)
    assert r1.status_code == 200
    首 = r1.json()
    r2 = _冲(client, "RPL-K2")
    # 同窗已落，无印邻键重放禁二批，错码带合并键空
    assert r2.status_code == 400
    assert "合并键空" in r2.json()["detail"]
    云 = client.get("/api/列表/云落册").json()
    assert len(云) == 首["落数"]


def test_连点同键不得冒充异键(client):
    r = _冲(client, K1)
    assert r.status_code == 200
    首 = r.json()
    for _ in range(3):
        rr = _冲(client, K1)
        assert rr.status_code == 200
        同 = rr.json()
        assert 同["合并键"] == 首["合并键"]
        assert 同["窗号"] == 首["窗号"]
        assert 同["落号摘要"] == 首["落号摘要"]
    印 = client.get("/api/合并键封印").json()
    assert [x["请求键"] for x in 印] == [K1]


def test_异键新开允许新窗新落(client):
    r1 = _冲(client, K1)
    assert r1.status_code == 200
    首 = r1.json()
    client.post("/api/钉确认水位", json={})
    client.post("/api/灌一撮帧", json={"条数": 3})
    rw = client.post("/api/开补传窗", json={})
    assert rw.status_code == 200
    新窗 = rw.json()["窗号"]
    r2 = _冲(client, "RPL-K2")
    assert r2.status_code == 200
    次 = r2.json()
    assert 次["窗号"] != 首["窗号"]
    assert 次["窗号"] == 新窗
    assert 次["合并键"] != 首["合并键"]
    assert 次["重放"] is False
    k = client.get("/api/缓核对").json()
    assert k["幂等核对"] == "通过"
    assert k["同窗多印"] == 0
