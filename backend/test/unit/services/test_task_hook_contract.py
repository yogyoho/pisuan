"""TaskHookOutcome 合同的轻量单元校验。"""

import pytest

from pisuan.services.task_registry import TaskHookOutcome


def test_hook_outcome_accepts_only_durable_task_terminal_statuses():
    for status in ("success", "failed", "cancelled"):
        assert TaskHookOutcome(status=status, message="terminal").status == status


@pytest.mark.parametrize("status", ["conflict", "pending", "running", "unknown"])
def test_hook_outcome_rejects_non_durable_task_status(status):
    with pytest.raises(ValueError, match="TaskHookOutcome.status 必须是"):
        TaskHookOutcome(status=status, message="invalid")
