"""半截幂等禁二批：首打半截落了半窗未记账 / 合并键半写未提交，重放一律禁二批。"""
import sys

import pytest
from fastapi.testclient import TestClient

from app import db  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.边缓栈 import 新号, 现在  # noqa: E402

K1 = "RPL-K1"
K3 = "RPL-K3"


@pytest.fixture()
def client(隔离库):
    with TestClient(app) as c:
        c.post("/api/清场归零")
        yield c


def _开窗(client, 条数=2):
    client.post("/api/灌一撮帧", json={"条数": 条数})
    client.post("/api/钉确认水位", json={})
    client.post("/api/灌一撮帧", json={"条数": 条数})
    r = client.post("/api/开补传窗", json={})
    assert r.status_code == 200
    return r.json()["窗号"]


def test_半截首打已落半窗重放禁第二批(client):
    窗号 = _开窗(client, 2)
    c = db.连接()
    try:
        窗 = c.execute(
            "SELECT * FROM 补传轨 WHERE 窗号=?", (窗号,)
        ).fetchone()
        帧们 = c.execute(
            "SELECT * FROM 入帧簿 WHERE 环号=? AND 态='在环' AND 序>=? AND 序<=? "
            "ORDER BY 序",
            (窗["环号"], 窗["起序"], 窗["止序"]),
        ).fetchall()
        assert len(帧们) >= 2
        半 = 帧们[: len(帧们) // 2]
        ts = 现在()
        for f in 半:
            c.execute(
                "INSERT INTO 云落册(落号,帧号,环号,序,云摘要,落时) "
                "VALUES(?,?,?,?,?,?)",
                (新号("落"), f["帧号"], f["环号"], f["序"], f["载荷摘要"], ts),
            )
            c.execute(
                "UPDATE 入帧簿 SET 态='已落' WHERE 帧号=?", (f["帧号"],)
            )
        c.commit()
        半落数 = len(半)
    finally:
        c.close()

    r = client.post("/api/冲补一截", json={"请求键": K1, "窗号": 窗号})
    assert r.status_code == 400
    assert "合并键空" in r.json()["detail"]
    云 = client.get("/api/列表/云落册").json()
    assert len(云) == 半落数
    帧号 = [x["帧号"] for x in 云]
    assert len(帧号) == len(set(帧号))
    # 邻键也不许把残窗当新活干
    r2 = client.post("/api/冲补一截", json={"请求键": K3, "窗号": 窗号})
    assert r2.status_code == 400
    assert "合并键空" in r2.json()["detail"]
    assert len(client.get("/api/列表/云落册").json()) == 半落数


def test_半写印未提交拉起禁第二批(client):
    窗号 = _开窗(client, 2)
    c = db.连接()
    try:
        c.execute(
            "INSERT INTO 合并键封印(合并键,请求键,窗号,环号,落号摘要,落号集,态,封时) "
            "VALUES(?,?,?,?,?,?,?,?)",
            ("补并-tornhalf", K1, 窗号, "环-节甲", "", "", "半写", 现在()),
        )
        c.commit()
    finally:
        c.close()

    r = client.post("/api/冲补一截", json={"请求键": K1, "窗号": 窗号})
    assert r.status_code == 400
    assert "合并键空" in r.json()["detail"]
    印 = client.get("/api/合并键封印", params={"请求键": K1}).json()
    assert 印[0]["态"] == "半写"
    assert client.get("/api/列表/云落册").json() == []
    k = client.get("/api/缓核对").json()
    assert k["幂等核对"] == "未过"
    assert k["半写键"] == 1


def test_半截窗收后异键开窗可新落(client):
    # 半截发生在窗一，窗一已收；窗二干净，异键新开允许新窗新落
    窗号 = _开窗(client, 2)
    c = db.连接()
    try:
        窗 = c.execute(
            "SELECT * FROM 补传轨 WHERE 窗号=?", (窗号,)
        ).fetchone()
        f = c.execute(
            "SELECT * FROM 入帧簿 WHERE 环号=? AND 态='在环' AND 序>=? AND 序<=? "
            "ORDER BY 序 LIMIT 1",
            (窗["环号"], 窗["起序"], 窗["止序"]),
        ).fetchone()
        c.execute(
            "INSERT INTO 云落册(落号,帧号,环号,序,云摘要,落时) "
            "VALUES(?,?,?,?,?,?)",
            (新号("落"), f["帧号"], f["环号"], f["序"], f["载荷摘要"], 现在()),
        )
        c.execute("UPDATE 入帧簿 SET 态='已落' WHERE 帧号=?", (f["帧号"],))
        c.execute("UPDATE 补传轨 SET 态='收' WHERE 窗号=?", (窗号,))
        c.commit()
    finally:
        c.close()
    # 同键重放旧窗红
    r = client.post("/api/冲补一截", json={"请求键": K1, "窗号": 窗号})
    assert r.status_code == 400
    assert "合并键空" in r.json()["detail"]

    # 新窗 + 异键：先把水位钉过孤落序，新窗只罩新帧，允许新窗新落
    client.post("/api/钉确认水位", json={})
    client.post("/api/灌一撮帧", json={"条数": 3})
    rw = client.post("/api/开补传窗", json={})
    assert rw.status_code == 200
    新窗 = rw.json()["窗号"]
    r2 = client.post("/api/冲补一截", json={"请求键": K3})
    assert r2.status_code == 200
    body = r2.json()
    assert body["窗号"] == 新窗
    assert body["窗号"] != 窗号
    assert body["合并键"].startswith("补并-")
