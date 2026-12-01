from pisuan.services.domain_factory_region import attribution_scope_key, normalize_attribution


def test_normalize_attribution_trims_and_collapses_blank_to_none():
    """空白归属按未归属处理，避免同一语义产生多个身份。"""
    assert normalize_attribution(" hengcheng ", " regional ", " project-a ") == (
        "hengcheng",
        "regional",
        "project-a",
    )
    assert normalize_attribution("", "   ", None) == (None, None, None)


def test_attribution_scope_key_is_empty_without_any_attribution():
    """无归属时返回空串，兼容存量共享节点。"""
    assert attribution_scope_key("kb-1", None, "", "   ") == ""


def test_attribution_scope_key_includes_knowledge_base_when_attributed():
    """同一区域写入不同知识库也必须得到不同身份。"""
    attr_a = attribution_scope_key("kb-a", "hengcheng", "regional", "")
    attr_b = attribution_scope_key("kb-b", "hengcheng", "regional", "")

    assert attr_a
    assert attr_a != attr_b


def test_attribution_scope_key_changes_with_region_scope_or_project():
    """区域、范围、项目任一变化都必须产生不同身份。"""
    base = attribution_scope_key("kb-1", "hengcheng", "regional", "project-a")

    assert attribution_scope_key("kb-1", "other-region", "regional", "project-a") != base
    assert attribution_scope_key("kb-1", "hengcheng", "project", "project-a") != base
    assert attribution_scope_key("kb-1", "hengcheng", "regional", "project-b") != base


def test_attribution_scope_key_ignores_knowledge_base_without_attribution():
    """只有知识库没有区域/范围/项目时仍视为未归属。"""
    assert attribution_scope_key("kb-a", None, None, None) == ""
    assert attribution_scope_key("kb-b", None, None, None) == ""


def test_effective_attribution_keeps_values_for_bound_mode():
    """bound（一库一归属）保持原三元组不变。"""
    from pisuan.services.domain_factory_region import effective_attribution

    assert effective_attribution("hengcheng", "regional", "p1", kb_attribution_mode="bound") == (
        "hengcheng",
        "regional",
        "p1",
    )
    # 缺省（None）等价 bound，兼容未传模式的老调用方
    assert effective_attribution("hengcheng", "regional", None) == ("hengcheng", "regional", None)


def test_effective_attribution_collapses_for_shared_mode():
    """shared（共享模板库）必须收敛为空三元组，让跨矿区样例共用同一套模板。"""
    from pisuan.services.domain_factory_region import effective_attribution

    for region in ("hengcheng", "yining-beiqu", "nalinxili", None):
        assert effective_attribution(region, "regional", "p1", kb_attribution_mode="shared") == (
            None,
            None,
            None,
        )


def test_shared_kb_attribution_key_matches_legacy_empty_attribution():
    """共享库的归属键必须为空串，才能命中存量 211 条空归属模板/632 条大纲。"""
    from pisuan.services.domain_factory_region import effective_attribution

    region, scope, project = effective_attribution("weizhou", "regional", None, kb_attribution_mode="shared")
    assert attribution_scope_key("kb-tpl", region, scope, project) == ""
