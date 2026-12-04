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
    assert "模板原文 + 插槽 + 来源 + 空行 + 详情" in content
    assert "模板原文：" in content
    assert "候选记录的 `text_pattern`" in content
    assert "不得改写成「结构：A → B → C」" in content
    assert "用户看不到模板原文就无法比较候选" in content
    assert "模板候选的 option `value` 填模板 ID（`TPL_PARA_*`）" in content
    assert "首行一般 80–120 字" in content
    assert "首个占位更靠后时保留到该占位" in content
    assert "无文本占位但有槽时只写 `插槽：N 项`" in content
    assert "槽名放到详情" in content
    assert "`{{插槽}}`/`{{待填}}`/`{{字段}}`/`{{占位}}`、`{{填写内容}}`/`{{填入}}`/`{{补充内容}}`/`{{待补充}}` 等明确元占位" in content
    assert "真实 `{{字段}}` 占位" not in content
    assert "完整模板：" in content
    assert '"present_artifacts"' not in content.split("---", 2)[1]


def test_parent_group_card_contract_requires_body_and_option_excerpts():
    """父节分组卡正文与选项都要给候选原文短摘，不能只列结构或模板类型。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "正文只列当前页 3 组的候选短摘" in content
    assert "前 2–3 份候选各列一行「原文：" in content
    assert "该候选 text_pattern 的脱敏短摘" in content
    assert "保留真实字段占位，不写元占位" in content
    assert "不得只写结构摘要或模板类型" in content


def test_slot_fill_uses_one_form_card_per_batch():
    """同一批待补插槽必须一次成表，不拆成逐项多轮问答。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "一次 ask_user_question" in content
    assert "单页表单中一次填完" in content
    assert "禁拆成逐项多轮问答" in content


def test_parent_section_aggregates_sample_templates_by_subsection():
    """父节（3.1）先聚合子树样例模板，按子节分组并保留各自 section_key。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "chapter_no=〈目标章号〉" in content
    assert "include_descendants=True" in content
    assert "一律记为父节子树范围" in content
    assert "同号在一棵树是叶子、另一棵树是父节时不会漏" in content
    assert "按 `chapter_no + chapter_title` 去重分组" in content
    assert "不同 `section_key` 的模板不得合并" in content
    assert "当前节身份使用档案已确定的 `section_key`" in content
    assert "父节范围不预建全部样例叶子节的 sections 条目" in content
    assert "不把父节当叶子节写" in content
    assert "中间章节的直属模板不进入候选" in content
    assert "_source=aggregation_scope" in content
    assert "必须在进度播报中说明" in content
    assert "只传 `chapter_no` 而不带 `include_descendants` 只查该章号节点自身" in content


def test_parent_scope_persists_groups_and_resumes_active():
    """父节范围写 target_scope，重启后按组状态恢复而不重建。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert '"target_scope"' in content
    assert '"groups"' in content
    assert '"active_section_key"' in content
    assert "active（已选模板，草稿待确认）" in content
    assert "`active_section_key` 命中某条 active 条目 → 恢复它" in content
    assert "指向已 confirmed/skipped 条目（或找不到该条目）→ 视为失效，清空该字段" in content
    assert "没有该字段又有多个 active → 列 active 组" in content
    assert "换到不同 `chapter_no` 的组时旧 active 保留" in content
    assert "条目 `draft` 指向该文件" in content
    assert "`draft` 为空、未指向该文件或文件不存在 → 回卡3" in content
    assert "active 组找不到对应 section 条目 → 回卡2" in content
    assert "按 `chapter_no` 数字顺序" in content
    assert "`target_scope.groups` 只决定推荐顺序" in content
    assert "全部 confirmed/skipped 且没有 active 组" in content
    assert "按 `section_key + template_id` 精确重取唯一一份" in content
    assert "`section_key + template_id`" in content
    assert "`chapter_no + chapter_title`" in content
    assert "组字段名用 `title`" in content
    assert "同 `chapter_no + title` 的 pending 条目" in content


def test_parent_scope_mutual_exclusion_and_switch_rules():
    """同章号组互斥，换父节与旧档案补建限定在本轮父节子树内。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "同 `chapter_no` 的组互斥" in content
    assert "同章号已被〈节名〉占用" in content
    assert "同章号但 `title` 不同的聚合组仍写入 `target_scope.groups`" in content
    assert "同章号同标题" in content
    assert "有 `template_id` 或草稿的 pending" in content
    assert "先删除旧 `sections/<旧 section_key>.md` 并把条目 `draft` 置空" in content
    assert "只收 `chapter_no` 等于 P 或以 `P.` 开头的 sections" in content
    assert "换父节：" in content
    assert "用 P 重建 `target_scope.groups`" in content
    assert "每页 3 组 + 看其余 + 先停" in content


def test_tool_result_offload_and_invalid_args_are_handled_before_cards():
    """工具结果外置或参数错误时不能把预览/错误当候选。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "`[Tool result saved]`" in content
    assert "read_file 读全量再分组" in content
    assert '`_source: "invalid_args"`' in content
    assert "不是模板候选，不得进入卡2" in content


def test_section_drafts_use_section_key_not_chapter_no():
    """同章号不同 section_key 必须写不同草稿，不能按节号覆盖。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "sections/<section_key>.md" in content
    assert "sections/<节号>.md" not in content
    assert "文件名只用 `section_key`" in content
    assert "不同 `section_key` 即使章号相同也各写各的" in content


def test_section_drafts_sync_cumulative_report_file():
    """逐节草稿写入后必须同步按章节顺序组织连续全文稿。"""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "报告全文.md" in content
    assert "连续全文稿" in content
    assert "sections/<section_key>.md" in content
    assert "按 `chapter_no` 数字顺序重建" in content
    assert "禁把全文稿当作追加日志" in content
    assert "修订后必须同步重建" in content
    assert "纳入所有有草稿的 pending/confirmed" in content
    assert (
        "父节范围对应组置 confirmed、同章号其他 pending/active 组及其 section 条目置 skipped"
        in content
    )
    assert "按 `chapter_no` 数字顺序重建报告全文.md" in content
    assert "开局定位" in content
    assert "校验报告全文.md" in content
    assert "不一致即过期" in content
    assert "pending（待写/已有草稿待确认）" in content
