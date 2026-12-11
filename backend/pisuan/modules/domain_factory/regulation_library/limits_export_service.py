"""已核验限值行物化到写作技能 references/limits/<doc_code>.json。

消费端（coal-eia-writer）规则 5 只信任在册限值；直连发布与专家权威行落库后经本
服务物化为每标准一份「可断言限值集」（含 expert 权威行与人工核验过的行，排除丢弃
与未核验行），git 链路与运行时传播沿用 refs 仓既有机制（commit_refs_export）。

文件名使用 norm_code 归一 doc_code（无空格/斜杠，文件系统安全）；JSON 内保留原始
书写格式。同一 doc_code 重复导出幂等（内容一致时 refs 仓跳过 commit）。
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text

from pisuan.infrastructure.observability.logging import logger
from pisuan.infrastructure.postgres.manager import pg_manager
from pisuan.modules.domain_factory.services.eia_limit_extract_core import norm_code
from pisuan.modules.domain_factory.services.eia_refs_git import commit_refs_export
from pisuan.modules.extensions.skills.builtin import BUILTIN_SKILLS_DIR

# 与 eia_data_service._SKILL_ROOT 同一技能根：上游 0.8 的内置 Skill 统一放在 BUILTIN_SKILLS_DIR 下。
# 0.7 线按 parents[2] / "agents" / "skills" / "buildin" 推算，依赖旧目录层级，文件搬到新位置后不再成立。
_SKILL_ROOT = BUILTIN_SKILLS_DIR / "coal-eia-writer"
LIMITS_DIR = _SKILL_ROOT / "references" / "limits"

# 可断言行 = 已人工核验（born-verified expert 或治理发布）且未被丢弃
ASSERTABLE_LIMITS_SQL = """
    SELECT id, doc_code, doc_name, unit_no, pollutant, metric, limit_value,
           unit, condition, category, period, source, review_state, verified_by
      FROM standard_indicators
     WHERE doc_code = :doc_code
       AND verified_at IS NOT NULL
       AND COALESCE(review_state, 'active') <> 'discarded'
     ORDER BY pollutant, metric, limit_value, unit_no
"""


async def export_assertable_limits(doc_code: str, operator: str) -> dict[str, Any]:
    """把某 doc_code 的可断言限值行物化为 references/limits/<doc_code>.json 并入 refs 仓。"""
    async with pg_manager.get_async_session_context() as session:
        rows = (await session.execute(text(ASSERTABLE_LIMITS_SQL), {"doc_code": doc_code})).mappings().all()

    rows_out: list[dict[str, Any]] = []
    sources: set[str] = set()
    doc_name = ""
    for row in rows:
        r = dict(row)
        sources.add(str(r.get("source") or ""))
        if not doc_name and r.get("doc_name"):
            doc_name = str(r["doc_name"])
        limit_value = r.get("limit_value")
        rows_out.append(
            {
                "unit_no": str(r.get("unit_no") or ""),
                "pollutant": str(r.get("pollutant") or ""),
                "metric": str(r.get("metric") or ""),
                "limit_value": float(limit_value) if limit_value is not None else None,
                "unit": str(r.get("unit") or ""),
                "condition": str(r.get("condition") or ""),
                "category": str(r.get("category") or ""),
                "period": str(r.get("period") or ""),
                "source": str(r.get("source") or ""),
                "review_state": str(r.get("review_state") or ""),
                "verified_by": str(r.get("verified_by") or ""),
            }
        )
    rows_out.sort(key=lambda r: (r["pollutant"], r["metric"], r["limit_value"] or 0, r["unit_no"]))

    doc = {
        "doc_code": doc_code,
        "doc_name": doc_name,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "sources": sorted(s for s in sources if s),
        "rows": rows_out,
    }

    return await asyncio.to_thread(_materialize_sync, doc_code, doc, operator, len(rows_out))


def _materialize_sync(doc_code: str, doc: dict, operator: str, row_count: int) -> dict:
    """同步尾段:写文件 + refs 仓 commit/push + 全技能树传播(耗时 ~48s)。

    由 export_assertable_limits 以 asyncio.to_thread 执行,避免阻塞 worker
    事件循环导致同 worker 其他任务租约心跳停摆;ARQ 并发执行多个物化时
    (不限同 doc_code)可能遇到 refs 仓 index.lock 竞态,由 try_export 兜底
    为 error 结果、重试自愈。
    """
    target = LIMITS_DIR / f"{norm_code(doc_code)}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    sha = commit_refs_export([target], f"export: limits {doc_code} {row_count} rows（by {operator}）")
    logger.info(f"[limits-export] {doc_code} 物化 {row_count} 行 → {target.name}（commit={sha}）")

    return {
        "doc_code": doc_code,
        "path": "references/limits/" + target.name,
        "rows": row_count,
        "commit": sha,
    }


async def run_limits_materialize(context) -> dict[str, Any]:
    """ARQ 任务:后台物化某 doc_code 的可断言限值行(refs commit/push/传播)。

    由指标核验/批量核验在事务提交后入队,不阻塞核验请求;导出幂等,
    失败可由下一次核验或人工重试自愈。
    """
    payload = context.payload or {}
    doc_code = str(payload.get("doc_code") or "")
    operator = str(payload.get("operator") or "system")
    if not doc_code:
        raise ValueError("缺少 doc_code")
    return await try_export_assertable_limits(doc_code, operator)


async def try_export_assertable_limits(doc_code: str, operator: str) -> dict[str, Any]:
    """尽力而为的物化触发：审核事务已提交，物化失败仅告警并返回错误信息，不影响审核结果。"""
    try:
        return await export_assertable_limits(doc_code, operator)
    except Exception as exc:
        logger.warning(f"[limits-export] {doc_code} 物化失败（不影响审核落库）: {exc}")
        return {"doc_code": doc_code, "error": str(exc)}
