"""template-recommender 的候选卡与插槽表单契约。"""

from pathlib import Path


SKILL_PATH = (
    Path(__file__).resolve().parents[4]
    / "package/pisuan/agents/skills/buildin/template-recommender/SKILL.md"
)


def test_template_candidates_stay_on_choice_card():
    """候选正文只进选择卡，不恢复候选文件卡。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "候选正文不落盘、不呈文件卡" in content
    assert "选项 description" in content
    assert "前三行摘要 + 空行 + 详情" in content
    assert "完整模板：" in content
    assert '"present_artifacts"' not in content.split("---", 2)[1]


def test_slot_fill_uses_one_form_card_per_batch():
    """同一批待补插槽必须一次成表，不拆成逐项多轮问答。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "一次 ask_user_question" in content
    assert "单页表单中一次填完" in content
    assert "禁拆成逐项多轮问答" in content


def test_section_drafts_sync_cumulative_report_file():
    """逐节草稿写入后必须同步按章节顺序组织连续全文稿。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "报告全文.md" in content
    assert "连续全文稿" in content
    assert "sections/<节号>.md" in content
    assert "按目标章节顺序重建" in content
    assert "禁把全文稿当作追加日志" in content
    assert "修订后必须同步重建" in content
    assert "只纳入有草稿的 pending/confirmed" in content
    assert "确认 → progress.json 该节置 confirmed 并写盘，按目标章节顺序重建报告全文.md" in content
    assert "开局定位" in content
    assert "校验报告全文.md" in content
    assert "不一致即过期" in content
    assert "pending（待写/已有草稿待确认）" in content
