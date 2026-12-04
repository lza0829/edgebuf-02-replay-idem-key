"""补传幂等键：同请求键同开窗只汇成一批云落，合并键轨侧封印。

不变量：
- 请求键全局唯一：同键永远只对应一条封印、一个窗号、一批云落。
- 合并键服务端生成（前缀「补并」），禁止手填。
- 首打先插半写印再写云落册，崩溃/抽键后重放一律拒第二批，错码含「合并键空」。
- 重放回声与首打同窗号、同落号摘要，不新落一行。
"""
from __future__ import annotations

import sqlite3
import time

from app.modules import 边缓栈

合并键前缀 = "补并"
表名 = "合并键封印"


class 幂等异常(边缓栈.边缓异常):
    pass


def 初始化(c) -> None:
    c.executescript(
        f"""
CREATE TABLE IF NOT EXISTS {表名} (
  合并键 TEXT PRIMARY KEY,
  请求键 TEXT NOT NULL DEFAULT '',
  窗号 TEXT NOT NULL,
  环号 TEXT NOT NULL,
  落号摘要 TEXT NOT NULL DEFAULT '',
  落号集 TEXT NOT NULL DEFAULT '',
  态 TEXT NOT NULL DEFAULT '半写',
  封时 TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS  idx_封印_请求键
ON {表名}(请求键) WHERE 请求键 <> '';
"""
    )


def _印行(c, 请求键: str):
    return c.execute(
        f"SELECT * FROM {表名} WHERE 请求键=?", (请求键,)
    ).fetchone()


def 封印查(c, 请求键: str | None = None) -> list[dict]:
    初始化(c)
    if 请求键:
        rows = c.execute(
            f"SELECT * FROM {表名} WHERE 请求键=? ORDER BY 封时", (请求键,)
        ).fetchall()
    else:
        rows = c.execute(f"SELECT * FROM {表名} ORDER BY 封时").fetchall()
    return [dict(r) for r in rows]


def 印计数(c) -> dict:
    """缓情屏徽与缓核对同源计数。"""
    初始化(c)
    封印 = c.execute(
        f"SELECT COUNT(*) FROM {表名} WHERE 态='封印'"
    ).fetchone()[0]
    半写 = c.execute(
        f"SELECT COUNT(*) FROM {表名} WHERE 态='半写'"
    ).fetchone()[0]
    return {"合并键数": 封印, "半写键数": 半写}


def _回声(印: dict) -> dict:
    return {
        "请求键": 印["请求键"],
        "合并键": 印["合并键"],
        "窗号": 印["窗号"],
        "落号摘要": 印["落号摘要"],
        "落号集": 印["落号集"].split("|") if 印["落号集"] else [],
        "落数": len(印["落号集"].split("|")) if 印["落号集"] else 0,
        "重放": True,
        "情览": None,
    }


def _事务(c, 窗号: str, 环号: str, 请求键: str) -> dict:
    # 禁在此调初始化：executescript 会隐式提交，冲垮 BEGIN IMMEDIATE
    印 = _印行(c, 请求键)
    if 印 is not None:
        if 印["态"] == "半写":
            # 合并键半写未提交：拉起禁第二批
            raise 幂等异常("合并键空:半写禁二批")
        # 事务内不取情览（其 DDL 会隐式提交），提交后由外层补
        return _回声(dict(印))

    if 窗号:
        窗 = c.execute(
            "SELECT * FROM 补传轨 WHERE 窗号=?", (窗号,)
        ).fetchone()
    else:
        # 优先本环开窗；无开窗时回退最近一扇（含已收），
        # 让无印重放先撞孤落，错码落在合并键空
        窗 = c.execute(
            "SELECT * FROM 补传轨 WHERE 环号=? AND 态='开' "
            "ORDER BY 开时 DESC LIMIT 1",
            (环号,),
        ).fetchone()
        if 窗 is None:
            窗 = c.execute(
                "SELECT * FROM 补传轨 WHERE 环号=? "
                "ORDER BY 开时 DESC LIMIT 1",
                (环号,),
            ).fetchone()
    if not 窗:
        raise 边缓栈.边缓异常("无开窗")
    # 无印却已在本窗范围落过云：半截首打/抽键后重放，禁第二批。
    # 窗已收时也要先判这条，错码必须落在「合并键空」而不是「窗已收」。
    孤落 = c.execute(
        "SELECT COUNT(*) FROM 云落册 WHERE 环号=? AND 序>=? AND 序<=?",
        (窗["环号"], 窗["起序"], 窗["止序"]),
    ).fetchone()[0]
    if 孤落:
        raise 幂等异常("合并键空:重放禁二批")
    if 窗["态"] != "开":
        raise 边缓栈.边缓异常("窗已收")

    帧们 = c.execute(
        "SELECT * FROM 入帧簿 WHERE 环号=? AND 态='在环' AND 序>=? AND 序<=? "
        "ORDER BY 序",
        (窗["环号"], 窗["起序"], 窗["止序"]),
    ).fetchall()

    ts = 边缓栈.现在()
    合并键 = 边缓栈.新号(合并键前缀)
    # 先落半写印：此后任何重放都不许再开第二批
    c.execute(
        f"INSERT INTO {表名}(合并键,请求键,窗号,环号,落号摘要,落号集,态,封时) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (合并键, 请求键, 窗["窗号"], 窗["环号"], "", "", "半写", ts),
    )

    落号集: list[str] = []
    for f in 帧们:
        已 = c.execute(
            "SELECT 1 FROM 云落册 WHERE 帧号=?", (f["帧号"],)
        ).fetchone()
        if 已:
            continue
        落号 = 边缓栈.新号("落")
        c.execute(
            "INSERT INTO 云落册(落号,帧号,环号,序,云摘要,落时) "
            "VALUES(?,?,?,?,?,?)",
            (落号, f["帧号"], f["环号"], f["序"], f["载荷摘要"], ts),
        )
        c.execute(
            "UPDATE 入帧簿 SET 态='已落' WHERE 帧号=?", (f["帧号"],)
        )
        落号集.append(落号)

    if 落号集:
        最大 = max(f["序"] for f in 帧们) if 帧们 else 窗["止序"]
        c.execute(
            "UPDATE 水位钉 SET 已确认序=?, 钉时=? WHERE 环号=?",
            (最大, ts, 窗["环号"]),
        )
        已用 = c.execute(
            "SELECT COUNT(*) FROM 入帧簿 WHERE 环号=? AND 态='在环'",
            (窗["环号"],),
        ).fetchone()[0]
        c.execute(
            "UPDATE 缓环仓 SET 已用=? WHERE 环号=?", (已用, 窗["环号"])
        )

    落号文 = "|".join(落号集)
    摘要 = 边缓栈.摘要(落号文)
    c.execute(
        f"UPDATE {表名} SET 落号摘要=?, 落号集=?, 态='封印', 封时=? "
        "WHERE 合并键=?",
        (摘要, 落号文, ts, 合并键),
    )
    c.execute("UPDATE 补传轨 SET 态='收' WHERE 窗号=?", (窗["窗号"],))
    return {
        "请求键": 请求键,
        "合并键": 合并键,
        "窗号": 窗["窗号"],
        "落号摘要": 摘要,
        "落号集": 落号集,
        "落数": len(落号集),
        "重放": False,
        "情览": None,
    }


def 冲补幂等(c, 窗号: str = "", 环号: str = "环-节甲", 请求键: str = "") -> dict:
    if not 请求键:
        return 边缓栈.冲补一截(c, 窗号, 环号)
    初始化(c)
    # 切 autocommit：让显式 BEGIN IMMEDIATE 真正持有写锁，
    # 同键双线程在此串行，后进者必见已提交封印而走重放回声
    原隔离 = c.isolation_level
    c.isolation_level = None
    末错: Exception | None = None
    try:
        for 次 in range(8):
            try:
                c.execute("BEGIN IMMEDIATE")
                出 = _事务(c, 窗号, 环号, 请求键)
                c.commit()
                出["情览"] = 边缓栈.情览(c)
                return 出
            except (sqlite3.OperationalError, sqlite3.IntegrityError) as e:
                # 锁竞争或双发撞唯一约束：回滚后重查，已提交则走回声
                c.rollback()
                末错 = e
                time.sleep(0.02 * (次 + 1))
        raise 幂等异常(f"合并键冲补抢锁失败:{末错}")
    finally:
        c.isolation_level = 原隔离
