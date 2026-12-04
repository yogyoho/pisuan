"""docx_live 路由的独立端到端验证（不启动完整后端）。

完整后端依赖 Linux 专有模块（fcntl / os.O_DIRECTORY），Windows 无法整体导入，
因此这里只挂载 docx_live 路由 + 一个假鉴权依赖，验证 HTTP 与 SSE 行为。
"""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "package"))
sys.path.insert(0, str(ROOT))

for name, value in [("O_DIRECTORY", 0o200000), ("O_NOFOLLOW", 0o400000)]:
    if not hasattr(os, name):
        setattr(os, name, value)
stub = types.ModuleType("fcntl")
stub.flock = lambda *a, **k: None
stub.LOCK_EX, stub.LOCK_SH, stub.LOCK_UN, stub.LOCK_NB = 2, 1, 8, 4
sys.modules.setdefault("fcntl", stub)

import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from pisuan.extensions.docx_live.router import docx_live  # noqa: E402
import server.utils.auth_middleware as auth  # noqa: E402


class _FakeUser:
    uid = "test-user"


async def _fake_user():
    return _FakeUser()


app = FastAPI()
app.dependency_overrides[auth.get_required_user] = _fake_user
app.include_router(docx_live, prefix="/api")

from docx_live_demo_page import register as _register_demo  # noqa: E402

_register_demo(app)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "candidates":
        print("ok")
    uvicorn.run(app, host="127.0.0.1", port=5099, log_level="warning")
