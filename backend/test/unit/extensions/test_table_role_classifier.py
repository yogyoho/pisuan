"""表角色判别器：prompt 模板转义与标题快路径规则。"""

from pisuan.extensions.regulation_library.table_role_classifier import (
    TableRoleClassifier,
    classify_table_role_by_title,
)


def _build_prompt(doc_code: str, unit_no: str, title: str, content: str) -> str:
    classifier = TableRoleClassifier.__new__(TableRoleClassifier)
    return classifier._build_prompt(doc_code, unit_no, title, content)


def test_build_prompt_renders_fields_with_adversarial_braces():
    """标题/内容含花括号时 format 不抛错，四字段正确替换（未转义花括号曾导致全部判别失败）。"""
    prompt = _build_prompt(
        "GB 3838-2002",
        "表4",
        "限值表 {fake_field}",
        "正文 {{literal}} {another}",
    )
    assert "《GB 3838-2002》" in prompt
    assert "（表4）" in prompt
    assert "限值表 {fake_field}" in prompt
    assert "正文 {{literal}} {another}" in prompt


def test_build_prompt_keeps_schema_examples_and_fills_fallbacks():
    """模板内非字段花括号渲染为单花括号字面量；空 unit_no/标题走兜底文案。"""
    prompt = _build_prompt("GB X-2026", "", "", "")
    assert "{因子, 适用条件, 限值(带比较方向 ≤/</≥ 或区间), 单位}" in prompt
    assert "{类别代码, 名称, 含义/定义}" in prompt
    assert "（未编号表）" in prompt
    assert "（无标题）" in prompt
    # 不得残留未渲染的模板字段
    for field in ("{doc_code}", "{unit_no}", "{title}", "{content_excerpt}"):
        assert field not in prompt


def test_classify_table_role_by_title_rules():
    """快路径按规则顺序命中；未知/空标题返回 None 交 LLM 慢路径。"""
    assert classify_table_role_by_title("表1 第一类污染物最高允许排放浓度限值") == "limit"
    assert classify_table_role_by_title("表2 分析方法及检出限") == "method"
    assert classify_table_role_by_title("表3 评价判据") == "criteria"
    assert classify_table_role_by_title("表4 基本参数") == "param"
    assert classify_table_role_by_title("表5 现状分类") == "taxonomy"
    assert classify_table_role_by_title("监测布点位置说明") is None
    assert classify_table_role_by_title("") is None
