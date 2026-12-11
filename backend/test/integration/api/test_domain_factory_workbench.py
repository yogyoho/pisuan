"""通过真实 HTTP 与 PostgreSQL 验证工作台报告项目的用户隔离与聚合事实。"""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker

from pisuan.modules.agents.models.sessions import Session
from pisuan.modules.domain_factory.models.domain_factory import (
    DomainFactoryReport,
    DomainFactoryReportChapter,
    DomainFactoryReportPps,
)
from pisuan.modules.workspace.models import Project
from pisuan.shared.datetime import utc_now

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.integration,
    pytest.mark.self_managed_resources,
]


async def _insert_report(
    db: async_sessionmaker,
    *,
    report_id: str,
    title: str,
    created_by: str | None,
    thread_id: str | None,
) -> None:
    async with db() as session:
        session.add(
            DomainFactoryReport(
                id=report_id,
                title=title,
                domain_code="general",
                report_type_code="eia_report",
                kb_id="kb_pytest",
                thread_id=thread_id,
                status="writing",
                created_by=created_by,
            )
        )
        await session.commit()


async def test_workbench_projects_are_owned_and_aggregated(
    test_client,
    standard_user: dict,
    postgres_sessions: async_sessionmaker,
) -> None:
    """只有当前用户的报告可见，并返回真实章节/参数待办与来源 Agent。"""
    user = standard_user["user"]
    uid = str(user["uid"])
    suffix = uuid.uuid4().hex[:10]
    project_id = f"proj_pytest_{suffix}"
    thread_id = f"thread_pytest_{suffix}"
    owned_report_id = f"rpt_pytest_owned_{suffix}"
    legacy_report_id = f"rpt_pytest_legacy_{suffix}"
    foreign_report_id = f"rpt_pytest_foreign_{suffix}"
    orphan_legacy_report_id = f"rpt_pytest_orphan_{suffix}"

    try:
        async with postgres_sessions() as db:
            db.add(
                Project(
                    id=project_id,
                    uid=uid,
                    name="pytest workbench project",
                    selection_status="selectable",
                    workdir_path=f"projects/{project_id}",
                    directory_mode="managed",
                    status="active",
                )
            )
            db.add(
                Session(
                    thread_id=thread_id,
                    tree_root_thread_id=thread_id,
                    uid=uid,
                    agent_id="coal-eia-writer",
                    title="pytest workbench thread",
                    status="active",
                    project_id=project_id,
                )
            )
            await db.commit()

        await _insert_report(
            postgres_sessions,
            report_id=owned_report_id,
            title="当前用户报告",
            created_by=uid,
            thread_id=thread_id,
        )
        await _insert_report(
            postgres_sessions,
            report_id=legacy_report_id,
            title="历史报告",
            created_by=None,
            thread_id=thread_id,
        )
        await _insert_report(
            postgres_sessions,
            report_id=foreign_report_id,
            title="其他用户报告",
            created_by=f"other-{suffix}",
            thread_id=None,
        )
        await _insert_report(
            postgres_sessions,
            report_id=orphan_legacy_report_id,
            title="无会话历史报告",
            created_by=None,
            thread_id=f"missing-thread-{suffix}",
        )

        chapter_time = utc_now()
        async with postgres_sessions() as db:
            db.add_all(
                [
                    DomainFactoryReportChapter(
                        report_id=owned_report_id,
                        canonical_chapter_key="review",
                        chapter_order=1,
                        title="待审阅章节",
                        status="review",
                        content_md="正文",
                        updated_at=chapter_time - timedelta(minutes=3),
                    ),
                    DomainFactoryReportChapter(
                        report_id=owned_report_id,
                        canonical_chapter_key="data",
                        chapter_order=2,
                        title="待补数据章节",
                        status="pending_data",
                        content_md="正文",
                        updated_at=chapter_time - timedelta(minutes=2),
                    ),
                    DomainFactoryReportChapter(
                        report_id=owned_report_id,
                        canonical_chapter_key="done",
                        chapter_order=3,
                        title="已完成章节",
                        status="done",
                        content_md="正文",
                        summary="已完成章节摘要",
                        updated_at=chapter_time - timedelta(minutes=1),
                    ),
                    DomainFactoryReportPps(
                        report_id=owned_report_id,
                        entity_key="empty_param",
                        name="待填参数",
                        value="",
                    ),
                    DomainFactoryReportPps(
                        report_id=owned_report_id,
                        entity_key="filled_param",
                        name="已填参数",
                        value="42",
                    ),
                ]
            )
            await db.commit()

        response = await test_client.get(
            "/api/domain-factory/workbench/projects?limit=20",
            headers=standard_user["headers"],
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        projects = {project["id"]: project for project in payload["projects"]}

        assert owned_report_id in projects
        assert legacy_report_id in projects
        assert foreign_report_id not in projects
        assert orphan_legacy_report_id not in projects
        assert payload["total"] == 2

        owned = projects[owned_report_id]
        assert owned["review_count"] == 1
        assert owned["pending_data_count"] == 1
        assert owned["pending_param_count"] == 1
        assert owned["chapter_count"] == 3
        assert owned["review_chapters"][0]["title"] == "待审阅章节"
        assert owned["pending_data_chapters"][0]["title"] == "待补数据章节"
        assert owned["pending_params"][0]["name"] == "待填参数"
        assert owned["recent_chapter"]["summary"] == "已完成章节摘要"
        assert owned["agent_id"] == "coal-eia-writer"
        assert owned["thread_available"] is True

        legacy = projects[legacy_report_id]
        assert legacy["thread_id"] == thread_id
        assert legacy["agent_id"] == "coal-eia-writer"

        application_codes = [application["code"] for application in payload["applications"]]
        assert len(application_codes) == len(set(application_codes))
        assert "eia_report" in application_codes
    finally:
        report_ids = [owned_report_id, legacy_report_id, foreign_report_id, orphan_legacy_report_id]
        async with postgres_sessions() as db:
            await db.execute(delete(DomainFactoryReportPps).where(DomainFactoryReportPps.report_id.in_(report_ids)))
            await db.execute(delete(DomainFactoryReportChapter).where(DomainFactoryReportChapter.report_id.in_(report_ids)))
            await db.execute(delete(DomainFactoryReport).where(DomainFactoryReport.id.in_(report_ids)))
            await db.execute(delete(Session).where(Session.thread_id == thread_id))
            await db.execute(delete(Project).where(Project.id == project_id))
            await db.commit()
