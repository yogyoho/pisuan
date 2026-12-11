"""报告工作台用例：把用户拥有的报告项目投影为可观察的首页上下文。"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from pisuan.modules.domain_factory.models.domain_factory import (
    DomainFactoryReport,
    DomainFactoryReportChapter,
    DomainFactoryReportPps,
)
from pisuan.modules.domain_factory.repositories.domain_factory_repository import DomainFactoryRepository
from pisuan.modules.domain_factory.repositories.workbench_repository import WorkbenchRepository
from pisuan.shared.datetime import utc_isoformat

MAX_PROJECT_LIMIT = 200
MAX_PROJECT_ITEMS = 5


def _latest_time(*values: datetime | None) -> datetime | None:
    """返回一组可空时间中的最新值；没有值时保持为空。"""
    candidates = [value for value in values if value is not None]
    return max(candidates) if candidates else None


def _chapter_payload(chapter: DomainFactoryReportChapter) -> dict[str, Any]:
    """只暴露工作台需要的章节字段，避免把正文带进首页响应。"""
    return {
        "canonical_chapter_key": chapter.canonical_chapter_key,
        "title": chapter.title or chapter.canonical_chapter_key,
        "status": chapter.status,
        "summary": chapter.summary or "",
        "updated_at": utc_isoformat(chapter.updated_at),
    }


def _param_payload(param: DomainFactoryReportPps) -> dict[str, Any]:
    """返回待填参数的名称与键，不暴露来源文档的长文本。"""
    return {
        "entity_key": param.entity_key,
        "name": param.name or param.entity_key,
    }


class WorkbenchService:
    """读取报告项目并聚合章节、参数与来源会话事实。"""

    def __init__(self):
        self.repo = WorkbenchRepository()
        self.domain_repo = DomainFactoryRepository()

    async def list_projects(self, *, uid: str, limit: int = 100) -> dict[str, Any]:
        """返回当前用户的报告项目、可用写作应用和项目待办摘要。"""
        bounded_limit = max(1, min(limit, MAX_PROJECT_LIMIT))
        type_counts, reports, report_types = await asyncio.gather(
            self.repo.count_reports_by_type(uid=uid),
            self.repo.list_reports(uid=uid, limit=bounded_limit),
            self.domain_repo.list_report_types(),
        )
        report_ids = [report.id for report in reports]
        chapters, pps_rows, threads = await asyncio.gather(
            self.repo.list_chapters(report_ids),
            self.repo.list_pps(report_ids),
            self.repo.list_threads(
                uid=uid,
                thread_ids=[report.thread_id for report in reports if report.thread_id],
            ),
        )
        chapters_by_report = self._group_chapters(chapters)
        pps_by_report = self._group_pps(pps_rows)
        # 存量 report_types 存在重复 code，按首次出现收敛，项目名与应用入口保持一致。
        type_by_code: dict[str, dict[str, Any]] = {}
        for report_type in report_types:
            code = str(report_type.get("code") or "")
            if code and code not in type_by_code:
                type_by_code[code] = report_type

        projects = [
            self._project_payload(
                report,
                chapters=chapters_by_report.get(report.id, []),
                pps_rows=pps_by_report.get(report.id, []),
                thread=threads.get(report.thread_id or ""),
                report_type=type_by_code.get(str(report.report_type_code or "")),
            )
            for report in reports
        ]
        projects.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        applications = self._applications_payload(report_types, type_counts)

        return {
            "projects": projects,
            "applications": applications,
            "total": sum(type_counts.values()),
            "limit": bounded_limit,
        }

    @staticmethod
    def _group_chapters(chapters: list[DomainFactoryReportChapter]) -> dict[str, list[DomainFactoryReportChapter]]:
        grouped: dict[str, list[DomainFactoryReportChapter]] = {}
        for chapter in chapters:
            grouped.setdefault(chapter.report_id, []).append(chapter)
        return grouped

    @staticmethod
    def _group_pps(pps_rows: list[DomainFactoryReportPps]) -> dict[str, list[DomainFactoryReportPps]]:
        grouped: dict[str, list[DomainFactoryReportPps]] = {}
        for param in pps_rows:
            grouped.setdefault(param.report_id, []).append(param)
        return grouped

    @staticmethod
    def _applications_payload(report_types: list[dict[str, Any]], type_counts: dict[str, int]) -> list[dict[str, Any]]:
        """合并启用中的报告类型与用户实际项目计数，保留零项目入口。"""
        applications: list[dict[str, Any]] = []
        known_codes: set[str] = set()
        for report_type in report_types:
            code = str(report_type.get("code") or "")
            if not code or code in known_codes:
                continue
            known_codes.add(code)
            applications.append(
                {
                    "code": code,
                    "name": report_type.get("name") or code,
                    "description": report_type.get("description") or "",
                    "project_count": type_counts.get(code, 0),
                    "sort_order": report_type.get("sort_order") or 0,
                }
            )
        for code, count in type_counts.items():
            if not code or code in known_codes:
                continue
            applications.append(
                {
                    "code": code,
                    "name": code,
                    "description": "",
                    "project_count": count,
                    "sort_order": 9999,
                }
            )
        applications.sort(key=lambda item: (item["sort_order"], item["name"]))
        return applications

    @staticmethod
    def _project_payload(
        report: DomainFactoryReport,
        *,
        chapters: list[DomainFactoryReportChapter],
        pps_rows: list[DomainFactoryReportPps],
        thread,
        report_type: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """把一个报告根对象投影为项目列表与右侧上下文需要的字段。"""
        review_chapters = [chapter for chapter in chapters if chapter.status == "review"]
        pending_data_chapters = [chapter for chapter in chapters if chapter.status == "pending_data"]
        pending_params = [param for param in pps_rows if not (param.value or "").strip()]
        recent_chapter = max(
            chapters,
            key=lambda chapter: (
                chapter.updated_at or chapter.created_at or datetime.min.replace(tzinfo=UTC),
                chapter.chapter_order or 0,
                chapter.id or 0,
            ),
            default=None,
        )
        latest_activity = _latest_time(
            report.updated_at,
            recent_chapter.updated_at if recent_chapter else None,
            max((param.updated_at for param in pps_rows if param.updated_at), default=None),
        )
        thread_id = report.thread_id or ""
        report_type_code = str(report.report_type_code or "")
        return {
            "id": report.id,
            "title": report.title,
            "report_type_code": report_type_code,
            "report_type_name": (report_type or {}).get("name") or report_type_code or "未分类",
            "domain_code": report.domain_code,
            "status": report.status,
            "kb_id": report.kb_id,
            "thread_id": thread_id,
            "thread_available": bool(thread and thread.status != "deleted"),
            "thread_title": thread.title if thread else "",
            "agent_id": thread.agent_id if thread else "",
            "created_at": utc_isoformat(report.created_at),
            "updated_at": utc_isoformat(latest_activity or report.updated_at),
            "chapter_count": len(chapters),
            "review_count": len(review_chapters),
            "pending_data_count": len(pending_data_chapters),
            "pending_param_count": len(pending_params),
            "recent_chapter": _chapter_payload(recent_chapter) if recent_chapter else None,
            "review_chapters": [_chapter_payload(chapter) for chapter in review_chapters[:MAX_PROJECT_ITEMS]],
            "pending_data_chapters": [_chapter_payload(chapter) for chapter in pending_data_chapters[:MAX_PROJECT_ITEMS]],
            "pending_params": [_param_payload(param) for param in pending_params[:MAX_PROJECT_ITEMS]],
        }


def get_workbench_service() -> WorkbenchService:
    """返回工作台用例服务。"""
    return WorkbenchService()
