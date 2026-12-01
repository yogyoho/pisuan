from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from importlib import import_module
from typing import TYPE_CHECKING
from typing import Literal

if TYPE_CHECKING:
    from pisuan.services.task_service import TaskContext

@dataclass(frozen=True)
class TaskHookOutcome:
    """hook 返回的 Task 对齐终态；message 表达 Task 可观察结果。"""

    status: Literal["success", "failed", "cancelled"]
    message: str

    def __post_init__(self):
        if self.status not in {"success", "failed", "cancelled"}:
            raise ValueError(
                "TaskHookOutcome.status 必须是 success/failed/cancelled: "
                f"got {self.status!r}"
            )


TaskHandler = Callable[["TaskContext"], Awaitable[object]]
TaskSuccessHandler = Callable[[object, object, object], Awaitable[TaskHookOutcome | None]]
TaskFailureHandler = Callable[[object, object, str], Awaitable[TaskHookOutcome | None]]
TaskCancelHandler = Callable[[object, object], Awaitable[TaskHookOutcome | None]]


@dataclass(frozen=True)
class TaskDefinition:
    """描述可持久重建的任务 Handler。"""

    task_type: str
    module: str
    function: str
    success_function: str | None = None
    failure_function: str | None = None
    cancel_function: str | None = None
    version: int = 1

    def load_handler(self) -> TaskHandler:
        return self._load(self.function, "handler")

    def load_success_handler(self) -> TaskSuccessHandler | None:
        return self._load(self.success_function, "success handler") if self.success_function is not None else None

    def load_failure_handler(self) -> TaskFailureHandler | None:
        return self._load(self.failure_function, "failure handler") if self.failure_function is not None else None

    def load_cancel_handler(self) -> TaskCancelHandler | None:
        return self._load(self.cancel_function, "cancel handler") if self.cancel_function is not None else None

    def _load(self, function: str, label: str):
        """惰性加载并校验一个注册 Handler。"""
        handler = getattr(import_module(self.module), function)
        if not callable(handler):
            raise TypeError(f"Task {label} is not callable: {self.module}:{function}")
        return handler


_TASK_DEFINITIONS = {
    definition.task_type: definition
    for definition in (
        TaskDefinition(
            "knowledge_ingest",
            "pisuan.services.knowledge_task_service",
            "run_knowledge_ingest",
            failure_function="fail_knowledge_file_task",
        ),
        TaskDefinition(
            "knowledge_parse",
            "pisuan.services.knowledge_task_service",
            "run_knowledge_parse",
            failure_function="fail_knowledge_file_task",
        ),
        TaskDefinition(
            "knowledge_index",
            "pisuan.services.knowledge_task_service",
            "run_knowledge_index",
            failure_function="fail_knowledge_file_task",
        ),
        TaskDefinition(
            "knowledge_graph_index",
            "pisuan.services.knowledge_task_service",
            "run_knowledge_graph",
        ),
        TaskDefinition(
            "knowledge_virtual_folder_migration",
            "pisuan.services.knowledge_task_service",
            "run_virtual_folder_migration",
        ),
        TaskDefinition(
            "dataset_generation",
            "pisuan.knowledge.eval.service",
            "run_dataset_generation_task",
            success_function="finish_dataset_generation_task",
            failure_function="fail_dataset_generation_task",
        ),
        TaskDefinition(
            "rag_evaluation",
            "pisuan.knowledge.eval.service",
            "run_rag_evaluation_task",
            success_function="finish_rag_evaluation_task",
            failure_function="fail_rag_evaluation_task",
        ),
        # [pisuan-custom] 知识工厂（领域数据源）任务类型：pisuan 领域扩展，上游无此类型；
        # Handler 为模块级函数，由 worker 进程按注册表惰性导入。
        TaskDefinition(
            "domain_factory",
            "pisuan.services.domain_factory_service",
            "run_domain_factory_etl",
            failure_function="fail_domain_factory_etl",
        ),
        TaskDefinition(
            "domain_factory_ingest",
            "pisuan.services.domain_factory_service",
            "run_domain_factory_ingest",
            success_function="finish_domain_factory_ingest",
            failure_function="fail_domain_factory_ingest",
        ),
        TaskDefinition(
            "domain_factory_reingest",
            "pisuan.services.domain_factory_service",
            "run_domain_factory_reingest",
            success_function="finish_domain_factory_ingest",
            failure_function="fail_domain_factory_ingest",
        ),
        # [pisuan-custom] 环评文件库 P2 任务：canonical md 推 KB / 语料加工（pisuan 领域扩展）
        TaskDefinition(
            "eia_corpus_push",
            "pisuan.services.eia_corpus_task_service",
            "run_eia_corpus_push",
        ),
        TaskDefinition(
            "eia_corpus_process",
            "pisuan.services.eia_corpus_task_service",
            "run_eia_corpus_process",
        ),
        TaskDefinition(
            "regulation_enrich",
            "pisuan.extensions.regulation_library.enrichment_worker",
            "run_regulation_enrich",
            failure_function="fail_regulation_enrich",
            cancel_function="cancel_regulation_enrich",
        ),
        TaskDefinition(
            "limits_materialize",
            "pisuan.extensions.regulation_library.limits_export_service",
            "run_limits_materialize",
        ),
        TaskDefinition(
            "regulation_pdf_direct_extract",
            "pisuan.extensions.regulation_library.pdf_direct_worker",
            "run_pdf_direct_extract",
            failure_function="fail_pdf_direct_extract",
            cancel_function="cancel_pdf_direct_extract",
        ),
    )
}


def get_task_definition(task_type: str, handler_version: int = 1) -> TaskDefinition:
    """返回当前 shipping TaskDefinition，并拒绝未知类型或版本。"""
    definition = _TASK_DEFINITIONS.get(task_type)
    if definition is None:
        raise ValueError(f"Unknown task type: {task_type}")
    if definition.version != handler_version:
        raise ValueError(
            f"Unsupported handler version for {task_type}: {handler_version}; expected {definition.version}"
        )
    return definition


def get_failure_task_definition(task_type: str, handler_version: int) -> TaskDefinition:
    """只为迁移生成的 legacy v0 复用当前 failure hook。"""
    if handler_version == 0:
        return get_task_definition(task_type)
    return get_task_definition(task_type, handler_version)
