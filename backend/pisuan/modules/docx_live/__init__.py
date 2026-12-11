"""docx 在线编辑扩展（[pisuan-custom] 定制，与现有 harness 松耦合）。

本包不修改任何既有模块，只依赖：
- pisuan.infrastructure.runtime_settings.get_user_data_dir（共享卷定位）
- python-docx / lxml（已在依赖中）

对外能力：
- SessionService：以段落索引为寻址单位改写 docx，每次操作产出增量事件
- store.SessionStore：append-only 事件日志，供 SSE 增量拉取
- tools：给 agent 用的可选工具，默认不进任何白名单
"""

from pisuan.modules.docx_live.ops import DocxDocument, DocxOpError
from pisuan.modules.docx_live.service import DocxLiveConflictError, SessionService
from pisuan.modules.docx_live.store import DocxLiveError, SessionStore

__all__ = [
    "DocxDocument",
    "DocxLiveConflictError",
    "DocxLiveError",
    "DocxOpError",
    "SessionService",
    "SessionStore",
]
