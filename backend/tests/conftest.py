import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import db  # noqa: E402
from app.modules import 边缓栈, 补传幂等键  # noqa: E402


@pytest.fixture()
def 隔离库(request):
    名 = request.module.__name__.replace("test_", "data-")
    目录 = ROOT / 名
    目录.mkdir(parents=True, exist_ok=True)
    库 = 目录 / "边缓.db"
    if 库.exists():
        库.unlink()
    原路径, 原目录 = db.库路径, db.数据目录
    db.库路径, db.数据目录 = 库, 目录
    try:
        yield 库
    finally:
        db.库路径, db.数据目录 = 原路径, 原目录
        if 库.exists():
            库.unlink()
