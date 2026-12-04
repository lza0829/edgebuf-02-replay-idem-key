#!/usr/bin/env python3
"""同键冲补对撞：对运行中的边缓服务打并发重放，验证同请求键恒一批云落。

用法：
  python scripts/同键冲补对撞.py [--base http://127.0.0.1:12800] [--threads 8] [--rounds 3]

料袋（脚本目录下）：
  replay_merge_hit/   正常同键对撞：期望一批落、一个合并键、回声同源
  replay_merge_torn/  抽键/半截对撞：期望错码「合并键空」、零第二批落
流水一律按请求键 RPL-K1 过滤；合并键前缀「补并」，禁止手填。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

请求键 = "RPL-K1"
合并前缀 = "补并"
脚本目录 = Path(__file__).resolve().parent
hit袋 = 脚本目录 / "replay_merge_hit"
torn袋 = 脚本目录 / "replay_merge_torn"


def 调用(base: str, method: str, path: str, body: dict | None = None):
    数据 = json.dumps(body or {}).encode("utf-8")
    拼 = urllib.parse.urlsplit(base.rstrip("/") + path)
    安全路径 = urllib.parse.quote(拼.path)
    if 拼.query:
        安全路径 += "?" + urllib.parse.quote(拼.query, safe="=&")
    req = urllib.request.Request(
        urllib.parse.urlunsplit((拼.scheme, 拼.netloc, 安全路径, "", "")),
        data=数据 if method == "POST" else None,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except json.JSONDecodeError:
            return e.code, {"detail": e.reason}


def 备窗(base: str) -> str:
    调用(base, "POST", "/api/清场归零")
    调用(base, "POST", "/api/灌一撮帧", {"条数": 3})
    调用(base, "POST", "/api/钉确认水位", {})
    调用(base, "POST", "/api/灌一撮帧", {"条数": 4})
    _, 开窗 = 调用(base, "POST", "/api/开补传窗", {})
    return 开窗["窗号"]


def 造半截(库路径: Path, 窗号: str) -> int:
    """直连库：在窗内落半数云落行但不建封印、不收窗，模拟半截首打。"""
    c = sqlite3.connect(库路径)
    c.row_factory = sqlite3.Row
    try:
        窗 = c.execute(
            "SELECT * FROM 补传轨 WHERE 窗号=?", (窗号,)
        ).fetchone()
        帧们 = c.execute(
            "SELECT * FROM 入帧簿 WHERE 环号=? AND 态='在环' AND 序>=? AND 序<=? "
            "ORDER BY 序",
            (窗["环号"], 窗["起序"], 窗["止序"]),
        ).fetchall()
        半 = 帧们[: max(1, len(帧们) // 2)]
        import uuid
        ts = "1970-01-01T00:00:00Z"
        for f in 半:
            c.execute(
                "INSERT INTO 云落册(落号,帧号,环号,序,云摘要,落时) "
                "VALUES(?,?,?,?,?,?)",
                ("落-" + uuid.uuid4().hex[:10], f["帧号"], f["环号"],
                 f["序"], f["载荷摘要"], ts),
            )
            c.execute(
                "UPDATE 入帧簿 SET 态='已落' WHERE 帧号=?", (f["帧号"],)
            )
        c.commit()
        return len(半)
    finally:
        c.close()


def 写(袋: Path, 名: str, 内容: dict) -> None:
    袋.mkdir(parents=True, exist_ok=True)
    (袋 / 名).write_text(
        json.dumps(内容, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def 同键冲(base: str, 窗号: str, 线程数: int) -> list[dict]:
    def 一打(_):
        码, 体 = 调用(
            base, "POST", "/api/冲补一截",
            {"请求键": 请求键, "窗号": 窗号},
        )
        return {"码": 码, "体": 体}

    with ThreadPoolExecutor(max_workers=线程数) as ex:
        return list(ex.map(一打, range(线程数)))


def 核_hit(base: str, 回声: list[dict], 轮: int) -> tuple[bool, dict]:
    成功 = [r for r in 回声 if r["码"] == 200]
    合并键 = {r["体"].get("合并键") for r in 成功}
    窗号 = {r["体"].get("窗号") for r in 成功}
    摘要 = {r["体"].get("落号摘要") for r in 成功}
    首 = 成功[0]["体"] if 成功 else {}
    重放同源 = all(
        r["体"].get("窗号") == 首.get("窗号")
        and r["体"].get("落号摘要") == 首.get("落号摘要")
        and r["体"].get("合并键") == 首.get("合并键")
        for r in 成功
    )
    _, 封印 = 调用(base, "GET", f"/api/合并键封印?请求键={请求键}")
    _, 云 = 调用(base, "GET", "/api/列表/云落册")
    云批 = len({行["帧号"] for 行 in 云})
    手填 = any(
        r["体"].get("合并键") and not r["体"]["合并键"].startswith(合并前缀 + "-")
        for r in 成功
    )
    绿 = (
        len(成功) == len(回声)
        and len(合并键) == 1
        and len(窗号) == 1
        and len(摘要) == 1
        and 重放同源
        and len(封印) == 1
        and 云批 == 首.get("落数")
        and not 手填
    )
    报告 = {
        "轮": 轮,
        "请求键": 请求键,
        "并发": len(回声),
        "全200": len(成功) == len(回声),
        "合并键唯一": len(合并键) == 1,
        "窗号唯一": len(窗号) == 1,
        "落摘要唯一": len(摘要) == 1,
        "重放同源": 重放同源,
        "云落帧数": 云批,
        "首打落数": 首.get("落数"),
        "封印行数": len(封印),
        "合并键非手填": not 手填,
        "结论": "绿" if 绿 else "红",
        "回声": 回声,
        "封印": 封印,
    }
    return 绿, 报告


def 核_torn(base: str, 窗号: str, 回声: list[dict], 轮: int) -> tuple[bool, dict]:
    _, 云前 = 调用(base, "GET", "/api/列表/云落册")
    拒 = [r for r in 回声 if r["码"] == 400]
    错码合 = all("合并键空" in r["体"].get("detail", "") for r in 拒)
    _, 云后 = 调用(base, "GET", "/api/列表/云落册")
    _, 封印 = 调用(base, "GET", "/api/合并键封印")
    零二批 = len(云后) == len(云前)
    绿 = len(拒) == len(回声) and 错码合 and 零二批 and not 封印
    报告 = {
        "轮": 轮,
        "请求键": 请求键,
        "并发": len(回声),
        "全400": len(拒) == len(回声),
        "错码合并键空": 错码合,
        "零第二批落": 零二批,
        "无封印重建": not 封印,
        "结论": "绿" if 绿 else "红",
        "回声": 回声,
        "云落前": 云前,
        "云落后": 云后,
    }
    return 绿, 报告


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:12800")
    p.add_argument(
        "--db",
        default=str(Path(__file__).resolve().parents[1] / "backend" / "data" / "边缓.db"),
        help="边缓 SQLite 库路径，用于直连造半截",
    )
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--rounds", type=int, default=3)
    args = p.parse_args()
    库路径 = Path(args.db)

    总绿 = True
    for 轮 in range(1, args.rounds + 1):
        # ---- hit：正常同键对撞 ----
        窗号 = 备窗(args.base)
        回声 = 同键冲(args.base, 窗号, args.threads)
        绿, 报告 = 核_hit(args.base, 回声, 轮)
        写(hit袋, f"轮{轮:02d}.json", 报告)
        print(f"[hit ] 轮{轮} {报告['结论']} 合并键唯一={报告['合并键唯一']} "
              f"云落帧数={报告['云落帧数']} 落数={报告['首打落数']}")
        总绿 &= 绿

        # ---- torn：半截首打（半窗云落、无封印、未收窗），同键对撞禁二批 ----
        窗号2 = 备窗(args.base)
        半落数 = 造半截(库路径, 窗号2)
        回声2 = 同键冲(args.base, 窗号2, args.threads)
        绿2, 报告2 = 核_torn(args.base, 窗号2, 回声2, 轮)
        报告2["半截落数"] = 半落数
        写(torn袋, f"轮{轮:02d}.json", 报告2)
        print(f"[torn] 轮{轮} {报告2['结论']} 全400={报告2['全400']} "
              f"错码合并键空={报告2['错码合并键空']} 零二批={报告2['零第二批落']}")
        总绿 &= 绿2

    print("=" * 48)
    print("总判定:", "全绿" if 总绿 else "有红")
    print(f"料袋: {hit袋}")
    print(f"      {torn袋}")
    return 0 if 总绿 else 1


if __name__ == "__main__":
    sys.exit(main())
