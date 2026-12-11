"""工作台读模型：按当前用户聚合报告项目、章节、参数与来源会话。"""

from __future__ import annotations

from sqlalchemy import and_, exists, func, or_, select

from pisuan.infrastructure.postgres.manager import pg_manager
from pisuan.modules.agents.models.sessions import Session
from pisuan.modules.domain_factory.models.domain_factory import (
    DomainFactoryReport,
    DomainFactoryReportChapter,
    DomainFactoryReportPps,
)


def _owned_report_clause(uid: str):
    """匹配当前用户拥有的报告，并兼容 created_by 尚未回填的历史行。"""
    legacy_thread_owner = exists().where(
        Session.thread_id == DomainFactoryReport.thread_id,
        Session.uid == uid,
        Session.status != "deleted",
    )
    return or_(
        DomainFactoryReport.created_by == uid,
        and_(DomainFactoryReport.created_by.is_(None), legacy_thread_owner),
    )


class WorkbenchRepository:
    """工作台项目的只读查询；不创建或推进任何报告事实。"""

    async def count_reports_by_type(self, *, uid: str) -> dict[str, int]:
        """返回当前用户各报告类型的项目数，供左侧应用入口展示真实计数。"""
        async with pg_manager.get_async_session_context() as session:
            rows = (
                await session.execute(
                    select(DomainFactoryReport.report_type_code, func.count(DomainFactoryReport.id))
                    .where(_owned_report_clause(uid))
                    .group_by(DomainFactoryReport.report_type_code)
                )
            ).all()
        return {str(report_type_code or ""): int(count) for report_type_code, count in rows}

    async def list_reports(self, *, uid: str, limit: int) -> list[DomainFactoryReport]:
        """按最近更新时间读取报告根对象，最多返回 limit 条。"""
        async with pg_manager.get_async_session_context() as session:
            rows = (
                (
                    await session.execute(
                        select(DomainFactoryReport)
                        .where(_owned_report_clause(uid))
                        .order_by(DomainFactoryReport.updated_at.desc(), DomainFactoryReport.created_at.desc())
                        .limit(limit)
                    )
                )
                .scalars()
                .all()
            )
        return list(rows)

    async def list_chapters(self, report_ids: list[str]) -> list[DomainFactoryReportChapter]:
        """读取一组报告的章节注册表，按报告与大纲序稳定返回。"""
        if not report_ids:
            return []
        async with pg_manager.get_async_session_context() as session:
            rows = (
                (
                    await session.execute(
                        select(DomainFactoryReportChapter)
                        .where(DomainFactoryReportChapter.report_id.in_(report_ids))
                        .order_by(
                            DomainFactoryReportChapter.report_id,
                            DomainFactoryReportChapter.chapter_order,
                            DomainFactoryReportChapter.id,
                        )
                    )
                )
                .scalars()
                .all()
            )
        return list(rows)

    async def list_pps(self, report_ids: list[str]) -> list[DomainFactoryReportPps]:
        """读取一组报告的 PPS 参数，空 value 由服务层统计为待填参数。"""
        if not report_ids:
            return []
        async with pg_manager.get_async_session_context() as session:
            rows = (
                (
                    await session.execute(
                        select(DomainFactoryReportPps)
                        .where(DomainFactoryReportPps.report_id.in_(report_ids))
                        .order_by(DomainFactoryReportPps.report_id, DomainFactoryReportPps.id)
                    )
                )
                .scalars()
                .all()
            )
        return list(rows)

    async def list_threads(self, *, uid: str, thread_ids: list[str]) -> dict[str, Session]:
        """读取当前用户拥有的来源会话，用于回填 Agent 与可进入对话状态。"""
        ids = [thread_id for thread_id in thread_ids if thread_id]
        if not ids:
            return {}
        async with pg_manager.get_async_session_context() as session:
            rows = (
                (
                    await session.execute(
                        select(Session).where(
                            Session.thread_id.in_(ids),
                            Session.uid == uid,
                            Session.status != "deleted",
                        )
                    )
                )
                .scalars()
                .all()
            )
        return {row.thread_id: row for row in rows}
