from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pisuan.workers.background_job_context import BackgroundJobContext

JobHandler = Callable[["BackgroundJobContext"], Awaitable[object]]
JobSuccessHandler = Callable[[object, object, object], Awaitable[None]]
JobFailureHandler = Callable[[object, object, str], Awaitable[None]]


@dataclass(frozen=True)
class JobDefinition:
    """描述可持久重建的任务 Handler。"""

    job_type: str
    module: str
    function: str
    success_function: str | None = None
    failure_function: str | None = None
    version: int = 1
    requires_knowledge: bool = field(kw_only=True)
    allow_failure_hook_on_version_mismatch: bool = False

    def load_handler(self) -> JobHandler:
        return self._load(self.function, "handler")

    def load_success_handler(self) -> JobSuccessHandler | None:
        return self._load(self.success_function, "success handler") if self.success_function is not None else None

    def load_failure_handler(self) -> JobFailureHandler | None:
        return self._load(self.failure_function, "failure handler") if self.failure_function is not None else None

    def _load(self, function: str, label: str):
        """惰性加载并校验一个注册 Handler。"""
        handler = getattr(import_module(self.module), function)
        if not callable(handler):
            raise TypeError(f"Job {label} is not callable: {self.module}:{function}")
        return handler


def get_job_definition(job_type: str, handler_version: int | None = None) -> JobDefinition:
    """返回当前 shipping JobDefinition，并拒绝未知类型或版本。"""
    definition = JOB_DEFINITIONS.get(job_type)
    if definition is None:
        raise ValueError(f"Unknown job type: {job_type}")
    if handler_version is not None and definition.version != handler_version:
        raise ValueError(f"Unsupported handler version for {job_type}: {handler_version}; expected {definition.version}")
    return definition


JOB_DEFINITIONS = {
    definition.job_type: definition
    for definition in (
        JobDefinition(
            "scheduled_script_check",
            "pisuan.modules.schedules.script_checks",
            "run_script_check_job",
            success_function="finish_schedule_script",
            failure_function="fail_schedule_script",
                requires_knowledge=False,
        ),
        JobDefinition(
            "knowledge_ingest",
            "pisuan.modules.knowledge.services.background_jobs",
            "run_knowledge_ingest",
            version=2,
            failure_function="fail_knowledge_file_job",
            requires_knowledge=True,
        ),
        JobDefinition(
            "knowledge_parse",
            "pisuan.modules.knowledge.services.background_jobs",
            "run_knowledge_parse",
            failure_function="fail_knowledge_file_job",
            requires_knowledge=True,
        ),
        JobDefinition(
            "knowledge_index",
            "pisuan.modules.knowledge.services.background_jobs",
            "run_knowledge_index",
            failure_function="fail_knowledge_file_job",
            requires_knowledge=True,
        ),
        JobDefinition(
            "knowledge_document_reset",
            "pisuan.modules.knowledge.services.document_resets",
            "run_document_reset",
            success_function="finish_document_reset",
            failure_function="fail_document_reset",
            requires_knowledge=True,
        ),
        JobDefinition(
            "knowledge_graph_index",
            "pisuan.modules.knowledge.services.background_jobs",
            "run_knowledge_graph",
            requires_knowledge=True,
        ),
        JobDefinition(
            "dataset_generation",
            "pisuan.modules.knowledge.evaluation.service",
            "run_dataset_generation_job",
            success_function="finish_dataset_generation_job",
            failure_function="fail_dataset_generation_job",
            requires_knowledge=True,
            allow_failure_hook_on_version_mismatch=True,
        ),
        JobDefinition(
            "rag_evaluation",
            "pisuan.modules.knowledge.evaluation.service",
            "run_rag_evaluation_job",
            success_function="finish_rag_evaluation_job",
            failure_function="fail_rag_evaluation_job",
            requires_knowledge=True,
            allow_failure_hook_on_version_mismatch=True,
        ),
    )
}

# [pisuan-custom] 领域知识工厂 / 环评文件库的后台作业类型。与 0.7 线 task_registry.py 的注册逐项对应。
# failure_function 负责在作业失败时把领域任务收敛为失败态；缺了它，ETL 失败后任务会永远停在进行中。
JOB_DEFINITIONS.update(
    {
        definition.job_type: definition
        for definition in (
            JobDefinition(
                "domain_factory",
                "pisuan.modules.domain_factory.services.domain_factory_service",
                "run_domain_factory_etl",
                failure_function="fail_domain_factory_etl",
            requires_knowledge=False,
            ),
            JobDefinition(
                "domain_factory_ingest",
                "pisuan.modules.domain_factory.services.domain_factory_service",
                "run_domain_factory_ingest",
                # 成功钩子读 handler 返回值，把「正常返回但入库失败」改判为 failed（见 jobs.TaskHookOutcome）
                success_function="finish_domain_factory_ingest",
                failure_function="fail_domain_factory_ingest",
            requires_knowledge=False,
            ),
            JobDefinition(
                "domain_factory_reingest",
                "pisuan.modules.domain_factory.services.domain_factory_service",
                "run_domain_factory_reingest",
                failure_function="fail_domain_factory_ingest",
            requires_knowledge=False,
            ),
            JobDefinition("eia_corpus_push", "pisuan.modules.domain_factory.services.eia_corpus_task_service", "run_eia_corpus_push", requires_knowledge=False),
            JobDefinition("eia_corpus_process", "pisuan.modules.domain_factory.services.eia_corpus_task_service", "run_eia_corpus_process", requires_knowledge=False),
            # 法规库（标准规范库加工）。0.7 线的 regulation_enrich / regulation_pdf_direct_extract 另有取消钩子
            # （cancel_*）；上游 0.8 的取消路径复用失败钩子，取消收敛已并入各自的 fail_*（按作业记录上的
            # 取消标记分流，见 enrichment_worker.fail_regulation_enrich）。
            JobDefinition(
                "regulation_enrich",
                "pisuan.modules.domain_factory.regulation_library.enrichment_worker",
                "run_regulation_enrich",
                failure_function="fail_regulation_enrich",
            requires_knowledge=False,
            ),
            JobDefinition(
                "limits_materialize",
                "pisuan.modules.domain_factory.regulation_library.limits_export_service",
                "run_limits_materialize",
                requires_knowledge=False,
            ),
            JobDefinition(
                "regulation_pdf_direct_extract",
                "pisuan.modules.domain_factory.regulation_library.pdf_direct_worker",
                "run_pdf_direct_extract",
                failure_function="fail_pdf_direct_extract",
            requires_knowledge=False,
            ),
        )
    }
)
