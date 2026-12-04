"""图谱查询服务:封装 Cypher,供工具直查 Neo4j 图谱。"""

from __future__ import annotations

import json
import os
from typing import Any

from neo4j import GraphDatabase

# 图谱投影的类型键（node_types 参数白名单）
_GRAPH_NODE_TYPE_KEYS = {"chapter", "role", "template", "slot", "entity", "legal_ref", "document"}
# Neo4j 标签 → 类型键（DomainOutline 归入章节类，属章节层级容器）
_GRAPH_LABEL_TYPE_KEY = {
    "ChapterTemplate": "chapter",
    "DomainOutline": "chapter",
    "ParagraphRole": "role",
    "ParagraphTemplate": "template",
    "Slot": "slot",
    "EntitySchema": "entity",
    "LegalReference": "legal_ref",
    "Document": "document",
}
# 主标签优先级（多标签节点取第一个命中的主标签决定类型）
_GRAPH_PRIMARY_LABELS = (
    "ChapterTemplate",
    "ParagraphRole",
    "ParagraphTemplate",
    "Slot",
    "EntitySchema",
    "LegalReference",
    "Document",
    "DomainOutline",
)


def _parse_json_field(value: Any) -> list[str] | None:
    """Neo4j 存的 JSON 字符串解析为 list, None/空返回 None。"""
    if not value:
        return None
    if isinstance(value, list):
        return value
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else None
    except (json.JSONDecodeError, TypeError):
        return None


def _parse_json_value(value: Any) -> Any:
    """Neo4j 存的 JSON 字符串解析为 Python 值；非 JSON 原样返回。"""
    if not isinstance(value, str) or not value:
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return value


def _chapter_scope_filter(
    alias: str,
    domain: str,
    report_type: str,
    attribution: str = "",
    kb_id: str = "",
) -> tuple[str, dict[str, Any]]:
    """章节节点归属过滤：有归属按归属键，否则按知识库；std 种子始终共享。"""
    if attribution:
        return (
            f" AND ({alias}.attribution = $attribution OR {alias}.id STARTS WITH $std_prefix)",
            {"attribution": attribution, "std_prefix": f"CH_{domain}_{report_type}_std_"},
        )
    if kb_id:
        return (
            f" AND ({alias}.kb_id = $kb_id OR {alias}.id STARTS WITH $std_prefix)",
            {"kb_id": kb_id, "std_prefix": f"CH_{domain}_{report_type}_std_"},
        )
    return "", {}


def _template_scope_filter(alias: str, attribution: str = "", kb_id: str = "") -> tuple[str, dict[str, Any]]:
    """段落模板归属过滤：模板不共享，命中归属/知识库才返回。"""
    if attribution:
        return f" AND {alias}.attribution = $attribution", {"attribution": attribution}
    if kb_id:
        return f" AND {alias}.kb_id = $kb_id", {"kb_id": kb_id}
    return "", {}


def _chapter_no_sort_key(value: Any) -> tuple[int, Any]:
    """把 3.1.2 与 3.1.10 按数字段排序，非数字章号排到数字之后。"""
    text = str(value or "")
    parts = text.split(".")
    if text and all(part.isdigit() for part in parts):
        return (0, tuple(int(part) for part in parts))
    return (1, text)


def _render_cypher(template: str, **parts: str) -> str:
    """按 __NAME__ 占位符注入过滤片段，避免 f-string 误解析 Cypher 的 map 花括号。"""
    for name, value in parts.items():
        template = template.replace(f"__{name.upper()}__", value)
    return template


def flatten_leaf_sections(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把章节节点展开为叶子节，保留完整父路径与稳定节点身份。"""
    by_id = {node["id"]: dict(node) for node in nodes if node.get("id")}
    for node in by_id.values():
        node["_children"] = []

    roots: list[dict[str, Any]] = []
    for node in by_id.values():
        parent_id = node.get("parent_id")
        if parent_id is None:
            roots.append(node)
        else:
            parent = by_id.get(parent_id)
            if parent is None:
                raise ValueError(f"ChapterTemplate 层级断链: {node['id']} -> {parent_id}")
            parent["_children"].append(node)

    def sort_key(node: dict[str, Any]) -> tuple[bool, int, str, str]:
        order = node.get("order")
        return (order is None, order if order is not None else 0, node.get("chapter_no") or "", node["id"])

    for node in by_id.values():
        node["_children"].sort(key=sort_key)
    roots.sort(key=sort_key)

    leaves: list[dict[str, Any]] = []
    walked: set[str] = set()

    def walk(node: dict[str, Any], ancestors: tuple[str, ...]) -> None:
        section_key = node["id"]
        if section_key in ancestors:
            raise ValueError(f"ChapterTemplate 层级存在环: {section_key}")
        canonical = node.get("canonical_chapter_key") or node.get("title") or section_key
        path = (*ancestors, canonical)
        walked.add(section_key)
        children = node["_children"]
        if children:
            for child in children:
                walk(child, path)
            return
        leaves.append(
            {
                "section_key": section_key,
                "canonical_chapter_key": canonical,
                "title": node.get("title") or canonical,
                "chapter_no": node.get("chapter_no"),
                "level": node.get("level"),
                "order": node.get("order"),
                "path": list(path),
                "parent_section_key": node.get("parent_id"),
                "is_leaf": True,
            }
        )

    for root in roots:
        walk(root, ())
    if by_id and len(walked) != len(by_id):
        raise ValueError("ChapterTemplate 层级存在环")
    return leaves


class GraphQueryService:
    """查询知识图谱的 ChapterTemplate/ParagraphTemplate/Slot/LegalReference。

    替代工具层对 DB 的直接查询,图谱作为单一数据源。
    """

    def __init__(self):
        uri = os.getenv("NEO4J_URI", "bolt://graph:7687")
        user = os.getenv("NEO4J_USERNAME", "neo4j")
        password = os.getenv("NEO4J_PASSWORD", "0123456789")
        self._driver = GraphDatabase.driver(uri, auth=(user, password))

    def close(self) -> None:
        self._driver.close()

    async def list_chapter_keys(
        self, domain: str, report_type: str, *, attribution: str = "", kb_id: str = ""
    ) -> list[str]:
        """列出某 domain+report_type 下所有 canonical_chapter_key(去重、非空)。"""
        scope_filter, scope_params = _chapter_scope_filter("ch", domain, report_type, attribution, kb_id)
        with self._driver.session() as session:
            result = session.run(
                _render_cypher(
                    """
                MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt})
                WHERE ch.canonical_chapter_key IS NOT NULL AND ch.canonical_chapter_key <> ''
                  AND ch.level = 1
                  __SCOPE_FILTER__
                RETURN DISTINCT ch.canonical_chapter_key AS key, ch.`order` AS ord
                ORDER BY ord
                """,
                    scope_filter=scope_filter,
                ),
                domain=domain,
                rt=report_type,
                **scope_params,
            )
            # DISTINCT 作用在 (key, order) 对上，同名键不同 order 会重复；按键稳定去重
            return list(dict.fromkeys(r["key"] for r in result if r["key"]))

    async def list_leaf_sections(
        self, domain: str, report_type: str, *, attribution: str = "", kb_id: str = ""
    ) -> list[dict[str, Any]]:
        """列出叶子章节，返回稳定 section_key、完整路径和章节定位信息。"""
        scope_filter, scope_params = _chapter_scope_filter("ch", domain, report_type, attribution, kb_id)
        with self._driver.session() as session:
            result = session.run(
                _render_cypher(
                    """
                MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt})
                WHERE ch.id IS NOT NULL
                  AND ch.canonical_chapter_key IS NOT NULL AND ch.canonical_chapter_key <> ''
                  __SCOPE_FILTER__
                OPTIONAL MATCH (parent:ChapterTemplate)-[:HAS_CHILD]->(ch)
                RETURN ch.id AS id, ch.canonical_chapter_key AS canonical_chapter_key,
                       ch.title AS title, ch.chapter_no AS chapter_no, ch.level AS level,
                       ch.`order` AS `order`, parent.id AS parent_id
                ORDER BY ch.level, ch.`order`, ch.id
                """,
                    scope_filter=scope_filter,
                ),
                domain=domain,
                rt=report_type,
                **scope_params,
            )
            nodes = [dict(record) for record in result]
        return flatten_leaf_sections(nodes)

    async def get_chapter_outline(
        self,
        domain: str,
        report_type: str,
        canonical_key: str,
        *,
        attribution: str = "",
        kb_id: str = "",
    ) -> dict[str, Any] | None:
        """查询单个章节大纲,含子章节和段落角色预览。

        canonical_key 支持 "canonical||level" 复合格式(list_outline_templates 返回)，
        按 (canonical, level) 精确匹配；纯 canonical 时按 canonical 匹配(向后兼容)。
        同 canonical 多节点并存时确定性选取:std 种子节点优先,其次按 id 升序(与 update_chapter_template 同款)。
        """
        parts = (canonical_key or "").split("||")
        canonical = parts[0]
        level = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        scope_filter, scope_params = _chapter_scope_filter("ch", domain, report_type, attribution, kb_id)
        child_filter, child_params = _chapter_scope_filter("sub", domain, report_type, attribution, kb_id)
        role_filter = ""
        role_params: dict[str, Any] = {}
        if attribution:
            role_filter, role_params = " AND pr.attribution = $attribution", {"attribution": attribution}
        elif kb_id:
            role_filter, role_params = " AND pr.kb_id = $kb_id", {"kb_id": kb_id}
        query_params = {**scope_params, **child_params, **role_params}
        with self._driver.session() as session:
            if level is not None:
                result = session.run(
                    _render_cypher(
                        """
                    MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt, canonical_chapter_key: $key, level: $lvl})
                    WHERE true __SCOPE_FILTER__
                    WITH ch
                    ORDER BY CASE WHEN ch.id STARTS WITH $std_prefix THEN 0 ELSE 1 END, ch.id
                    LIMIT 1
                    OPTIONAL MATCH (ch)-[:HAS_CHILD]->(sub:ChapterTemplate)
                    WHERE true __CHILD_FILTER__
                    OPTIONAL MATCH (ch)-[:REQUIRES_PARAGRAPH_ROLE]->(pr:ParagraphRole)
                    WHERE true __ROLE_FILTER__
                    RETURN ch.canonical_chapter_key AS key, ch.title AS title,
                           ch.level AS level, ch.`order` AS `order`,
                           ch.rigidity AS rigidity, ch.frequency AS frequency,
                           ch.content_contract AS content_contract,
                           ch.purpose AS purpose,
                           ch.key_points AS key_points,
                           ch.regulations AS regulations,
                           ch.writing_hints AS writing_hints,
                           ch.extraction_regex AS extraction_regex,
                           ch.expected_tables AS expected_tables,
                           ch.expected_charts AS expected_charts,
                           ch.expected_formulas AS expected_formulas,
                           collect(DISTINCT {title: sub.title, key: sub.canonical_chapter_key,
                                             chapter_no: sub.chapter_no}) AS children,
                           collect(DISTINCT pr.name) AS roles
                    """,
                        scope_filter=scope_filter,
                        child_filter=child_filter,
                        role_filter=role_filter,
                    ),
                    domain=domain, rt=report_type, key=canonical, lvl=level,
                    std_prefix=f"CH_{domain}_{report_type}_std_",
                    **query_params,
                )
            else:
                result = session.run(
                    _render_cypher(
                        """
                    MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt, canonical_chapter_key: $key})
                    WHERE true __SCOPE_FILTER__
                    WITH ch
                    ORDER BY CASE WHEN ch.id STARTS WITH $std_prefix THEN 0 ELSE 1 END, ch.id
                    LIMIT 1
                OPTIONAL MATCH (ch)-[:HAS_CHILD]->(sub:ChapterTemplate)
                WHERE true __CHILD_FILTER__
                OPTIONAL MATCH (ch)-[:REQUIRES_PARAGRAPH_ROLE]->(pr:ParagraphRole)
                WHERE true __ROLE_FILTER__
                RETURN ch.canonical_chapter_key AS key, ch.title AS title,
                       ch.level AS level, ch.`order` AS `order`,
                       ch.rigidity AS rigidity, ch.frequency AS frequency,
                       ch.content_contract AS content_contract,
                       ch.purpose AS purpose,
                       ch.key_points AS key_points,
                       ch.regulations AS regulations,
                       ch.writing_hints AS writing_hints,
                       ch.extraction_regex AS extraction_regex,
                       ch.expected_tables AS expected_tables,
                       ch.expected_charts AS expected_charts,
                       ch.expected_formulas AS expected_formulas,
                       collect(DISTINCT {title: sub.title, key: sub.canonical_chapter_key,
                                         chapter_no: sub.chapter_no}) AS children,
                       collect(DISTINCT pr.name) AS roles
                """,
                    scope_filter=scope_filter,
                    child_filter=child_filter,
                    role_filter=role_filter,
                ),
                domain=domain,
                rt=report_type,
                key=canonical,
                std_prefix=f"CH_{domain}_{report_type}_std_",
                **query_params,
            )
            rec = result.single()
            if rec is None or rec["key"] is None:
                return None
            return {
                "canonical_chapter_key": rec["key"],
                "title": rec["title"],
                "level": rec["level"],
                "order": rec["order"],
                "rigidity": rec["rigidity"],
                "frequency": rec["frequency"],
                "content_contract": rec["content_contract"],
                "purpose": rec["purpose"],
                "key_points": _parse_json_field(rec["key_points"]),
                "regulations": _parse_json_field(rec["regulations"]),
                "writing_hints": rec["writing_hints"],
                "extraction_regex": rec["extraction_regex"],
                "expected_tables": _parse_json_field(rec["expected_tables"]),
                "expected_charts": _parse_json_field(rec["expected_charts"]),
                "expected_formulas": _parse_json_field(rec["expected_formulas"]),
                "child_chapters": [c for c in rec["children"] if c and c.get("title")],
                "paragraph_roles": [r for r in (rec["roles"] or []) if r],
            }

    @staticmethod
    def _derive_content_contract(key_points: list[str] | None, expected_tables: list[str] | None) -> dict[str, Any] | None:
        """从 key_points / expected_tables 推导初始 content_contract。

        供治理脚本回填 content_contract 到图谱节点时使用。
        两者均为空时返回 None(无推导依据)。
        """
        kp = key_points or []
        et = expected_tables or []
        if not kp and not et:
            return None
        return {
            "key_elements": list(kp),
            "structure_type": "narrative_text",
        }

    async def get_templates(
        self,
        domain: str,
        report_type: str,
        canonical_key: str | None = None,
        *,
        section_key: str | None = None,
        chapter_no: str | None = None,
        include_descendants: bool = False,
        attribution: str = "",
        kb_id: str = "",
    ) -> list[dict[str, Any]]:
        """查询章节段落模板,含 Slot 和 LegalReference。

        section_key 精确匹配一个章节节点；chapter_no 聚合该章号下的所有样例章节节点，
        配合 include_descendants 可覆盖整棵子树（例如 3.1 → 3.1.1～3.1.6），只返回叶子节模板；
        中间章节的直属模板不进入候选，只在末尾返回一条 `_source=aggregation_scope` 的计数记录。
        三种范围互斥，返回记录始终携带实际所属节的 section_key，并按数字章号排序。
        canonical_key 保留旧的按名称递归查询，同名跨父路径时不保证唯一。
        """
        # 工具层负责把非法组合转成 invalid_args；这里是服务直调契约，同样显式失败，
        # 但不重复工具的错误文案与结构化返回。
        for field, value in (
            ("section_key", section_key),
            ("chapter_no", chapter_no),
            ("canonical_key", canonical_key),
        ):
            if value is not None and not value.strip():
                raise ValueError(f"{field} 不能为空字符串或纯空白")
        if section_key and chapter_no:
            raise ValueError("section_key 与 chapter_no 只能传一个")
        if section_key and include_descendants:
            raise ValueError("section_key 不支持 include_descendants")
        if include_descendants and not chapter_no:
            raise ValueError("include_descendants 只能与 chapter_no 一起使用")
        if canonical_key and (section_key or chapter_no):
            raise ValueError("canonical_key 不能与 section_key/chapter_no 同时使用")
        if section_key or chapter_no:
            return self._query_section_templates(
                domain,
                report_type,
                section_key=section_key,
                chapter_no=chapter_no,
                include_descendants=include_descendants,
                attribution=attribution,
                kb_id=kb_id,
            )
        if not canonical_key:
            return []
        templates = self._query_templates(domain, report_type, canonical_key, attribution=attribution, kb_id=kb_id)
        if templates:
            return templates
        child_keys = self._query_child_canonical_keys(
            domain, report_type, canonical_key, attribution=attribution, kb_id=kb_id
        )
        all_templates = []
        seen_patterns: set[str] = set()
        for child_key in child_keys:
            for t in self._query_templates(
                domain, report_type, child_key, attribution=attribution, kb_id=kb_id
            ):
                pattern = t.get("text_pattern", "")
                if pattern and pattern not in seen_patterns:
                    seen_patterns.add(pattern)
                    all_templates.append(t)
        return all_templates

    def _query_templates(
        self, domain: str, report_type: str, canonical_key: str, *, attribution: str = "", kb_id: str = ""
    ) -> list[dict[str, Any]]:
        """查询单个 canonical_chapter_key 的段落模板(不递归)。"""
        chapter_filter, chapter_params = _chapter_scope_filter(
            "ch", domain, report_type, attribution, kb_id
        )
        template_filter, template_params = _template_scope_filter("pt", attribution, kb_id)
        query_params = {**chapter_params, **template_params}
        with self._driver.session() as session:
            result = session.run(
                _render_cypher(
                    """
                MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt, canonical_chapter_key: $key})
                WHERE true __CHAPTER_FILTER__
                MATCH (pt:ParagraphTemplate {
                    canonical_chapter_key: $key,
                    domain: $domain,
                    report_type: $rt
                })
                WHERE true __TEMPLATE_FILTER__
                OPTIONAL MATCH (pt)-[:HAS_SLOT]->(s:Slot)
                OPTIONAL MATCH (s)-[:CONSTRAINS]->(es:EntitySchema)
                OPTIONAL MATCH (pt)-[:CITES]->(lr:LegalReference)
                RETURN pt.id AS pt_id, pt.text_pattern AS pattern,
                       collect(DISTINCT {name: s.name, type: s.type, entity: es.name}) AS slots,
                       collect(DISTINCT {code: lr.code, name: lr.name}) AS refs
                """,
                    chapter_filter=chapter_filter,
                    template_filter=template_filter,
                ),
                domain=domain,
                rt=report_type,
                key=canonical_key,
                **query_params,
            )
            templates = []
            for rec in result:
                pattern = rec["pattern"]
                if not pattern:
                    continue
                slots = [
                    {"name": s["name"], "type": s["type"], "entity_ref": s["entity"]}
                    for s in rec["slots"]
                    if s and s.get("name")
                ]
                refs = [{"code": r["code"], "name": r["name"]} for r in rec["refs"] if r and r.get("code")]
                templates.append(
                    {
                        "text_pattern": pattern,
                        "slots": slots,
                        "legal_references": refs,
                    }
                )
            return templates

    def _query_section_templates(
        self,
        domain: str,
        report_type: str,
        *,
        section_key: str | None = None,
        chapter_no: str | None = None,
        include_descendants: bool = False,
        attribution: str = "",
        kb_id: str = "",
    ) -> list[dict[str, Any]]:
        """按章节节点或章号查询模板，模板元数据携带实际所属节身份。"""
        chapter_filter, chapter_params = _chapter_scope_filter(
            "ch", domain, report_type, attribution, kb_id
        )
        root_filter, root_params = _chapter_scope_filter(
            "root", domain, report_type, attribution, kb_id
        )
        child_filter, child_params = _chapter_scope_filter(
            "child", domain, report_type, attribution, kb_id
        )
        template_filter, template_params = _template_scope_filter("pt", attribution, kb_id)
        if section_key:
            target_field = "id"
            target_param = "section_key"
            target_value = section_key
        elif chapter_no:
            target_field = "chapter_no"
            target_param = "chapter_no"
            target_value = chapter_no
        else:
            return []
        target_params = {target_param: target_value}

        if include_descendants:
            # 路径中间的章节节点也要同域同库/同归属；只过滤终点会让跨 scope 的中间节把远端叶子带进来。
            path_scope_filter, _ = _chapter_scope_filter(
                "n", domain, report_type, attribution, kb_id
            )
            path_scope = path_scope_filter.removeprefix(" AND ")
            path_clause = (
                " AND ALL(n IN nodes(p) WHERE n.domain = $domain AND n.report_type = $rt"
                + (f" AND {path_scope}" if path_scope else "")
                + ")"
            )
            scope_match = f"""
                MATCH (root:ChapterTemplate {{domain: $domain, report_type: $rt}})
                WHERE true __ROOT_FILTER__
                  AND root.{target_field} = ${target_param}
                MATCH p=(root)-[:HAS_CHILD*0..]->(ch:ChapterTemplate {{domain: $domain, report_type: $rt}})
                WHERE true __CHAPTER_FILTER__{path_clause}
                """
        else:
            scope_match = f"""
                MATCH (ch:ChapterTemplate {{domain: $domain, report_type: $rt}})
                WHERE true __CHAPTER_FILTER__
                  AND ch.{target_field} = ${target_param}
                """

        query_params = {
            **root_params,
            **chapter_params,
            **child_params,
            **template_params,
            **target_params,
        }
        with self._driver.session() as session:
            result = session.run(
                _render_cypher(
                    scope_match
                    + """
                MATCH (ch)-[:REQUIRES_PARAGRAPH_ROLE]->(:ParagraphRole)-[:REALIZED_BY]->(pt:ParagraphTemplate)
                WHERE pt.domain = $domain AND pt.report_type = $rt __TEMPLATE_FILTER__
                WITH DISTINCT ch, pt
                OPTIONAL MATCH (pt)-[:HAS_SLOT]->(s:Slot)
                OPTIONAL MATCH (s)-[:CONSTRAINS]->(es:EntitySchema)
                OPTIONAL MATCH (pt)-[:CITES]->(lr:LegalReference)
                RETURN pt.id AS pt_id, pt.text_pattern AS pattern,
                       ch.id AS section_key, ch.canonical_chapter_key AS canonical_chapter_key,
                       ch.title AS chapter_title, ch.chapter_no AS chapter_no, ch.level AS section_level,
                       ch.`order` AS section_order,
                       EXISTS {
                           MATCH (ch)-[:HAS_CHILD]->(child:ChapterTemplate {
                               domain: $domain, report_type: $rt
                           })
                           WHERE true __CHILD_FILTER__
                       } AS has_children,
                       collect(DISTINCT {name: s.name, type: s.type, entity: es.name}) AS slots,
                       collect(DISTINCT {code: lr.code, name: lr.name}) AS refs
                """,
                    root_filter=root_filter,
                    chapter_filter=chapter_filter,
                    child_filter=child_filter,
                    template_filter=template_filter,
                ),
                domain=domain,
                rt=report_type,
                **query_params,
            )
            templates = []
            excluded_pt_ids: set[str] = set()
            candidate_pt_ids: set[str] = set()
            for rec in result:
                if include_descendants and rec["has_children"]:
                    # 中间章节的直属模板不进入逐节写作候选，但计数后显式告知，避免静默丢失。
                    excluded_pt_ids.add(rec["pt_id"])
                    continue
                pattern = rec["pattern"]
                if not pattern:
                    continue
                candidate_pt_ids.add(rec["pt_id"])
                slots = [
                    {"name": slot["name"], "type": slot["type"], "entity_ref": slot["entity"]}
                    for slot in rec["slots"]
                    if slot and slot.get("name")
                ]
                refs = [{"code": ref["code"], "name": ref["name"]} for ref in rec["refs"] if ref and ref.get("code")]
                templates.append(
                    {
                        "template_id": rec["pt_id"],
                        "text_pattern": pattern,
                        "slots": slots,
                        "legal_references": refs,
                        "section_key": rec["section_key"],
                        "canonical_chapter_key": rec["canonical_chapter_key"],
                        "chapter_title": rec["chapter_title"],
                        "chapter_no": rec["chapter_no"],
                        "section_level": rec["section_level"],
                        "section_order": rec["section_order"],
                    }
                )
            templates.sort(
                key=lambda item: (
                    _chapter_no_sort_key(item.get("chapter_no")),
                    item.get("chapter_title") or "",
                    item.get("section_order") or 0,
                    item.get("section_level") or 0,
                    item.get("section_key") or "",
                    item.get("template_id") or "",
                )
            )
            excluded_non_leaf = len(excluded_pt_ids - candidate_pt_ids)
            if excluded_non_leaf:
                templates.append(
                    {
                        "_source": "aggregation_scope",
                        "excluded_non_leaf": excluded_non_leaf,
                        "hint": f"另有 {excluded_non_leaf} 份模板属于有子节的中间章节，"
                        "逐节写作只接受叶子节，未列入候选。",
                    }
                )
            return templates

    def _query_child_canonical_keys(
        self, domain: str, report_type: str, canonical_key: str, *, attribution: str = "", kb_id: str = ""
    ) -> list[str]:
        """查询某章节的所有子章节 canonical_chapter_key(去重, HAS_CHILD*1..3)。"""
        chapter_filter, chapter_params = _chapter_scope_filter(
            "ch", domain, report_type, attribution, kb_id
        )
        child_filter, child_params = _chapter_scope_filter(
            "sub", domain, report_type, attribution, kb_id
        )
        query_params = {**chapter_params, **child_params}
        with self._driver.session() as session:
            result = session.run(
                _render_cypher(
                    """
                MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt, canonical_chapter_key: $key})
                WHERE true __CHAPTER_FILTER__
                OPTIONAL MATCH (ch)-[:HAS_CHILD*1..3]->(sub:ChapterTemplate)
                WHERE sub.canonical_chapter_key IS NOT NULL AND sub.canonical_chapter_key <> ''
                  __CHILD_FILTER__
                RETURN DISTINCT sub.canonical_chapter_key AS key
                """,
                    chapter_filter=chapter_filter,
                    child_filter=child_filter,
                ),
                domain=domain, rt=report_type, key=canonical_key,
                **query_params,
            )
            return [r["key"] for r in result if r["key"]]

    async def list_outline_templates(
        self, domain: str, report_type: str, *, attribution: str = "", kb_id: str = ""
    ) -> list[dict[str, Any]]:
        """列出大纲模板完整目录树(含子章节),供页面左侧树形展示。

        查所有 std_ 节点(不限 level) + HAS_CHILD 父子关系,按 level/order 构建树。
        返回根节点列表,每个节点含 {key, title, order, level, children, ...}。
        """
        chapter_filter, chapter_params = _chapter_scope_filter(
            "ch", domain, report_type, attribution, kb_id
        )
        with self._driver.session() as session:
            result = session.run(
                _render_cypher(
                    """
                MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt})
                WHERE true __CHAPTER_FILTER__
                OPTIONAL MATCH (parent)-[:HAS_CHILD]->(ch)
                WITH ch, parent
                ORDER BY ch.level, ch.`order`
                RETURN ch.canonical_chapter_key AS key, ch.title AS title,
                       ch.`order` AS `order`, ch.level AS level,
                       ch.chapter_no AS chapter_no,
                       ch.frequency AS frequency, ch.rigidity AS rigidity,
                       ch.purpose AS purpose, ch.content_contract AS content_contract,
                       parent.canonical_chapter_key AS parent_key, parent.level AS parent_level
                """,
                    chapter_filter=chapter_filter,
                ),
                domain=domain, rt=report_type,
                **chapter_params,
            )
            # 用 (canonical, level) 作内部 key，避免同 canonical 跨 level 合并错乱；
            # 返回的 node.key 编码为 "canonical||level" 保证前端唯一 + 可回查。
            nodes: dict[tuple[str, int], dict[str, Any]] = {}
            roots: list[dict[str, Any]] = []
            for r in result:
                canonical = r["key"]
                level = r["level"]
                if not canonical:
                    continue
                nkey = (canonical, level)
                if nkey in nodes:
                    continue
                cc = r["content_contract"]
                if isinstance(cc, str):
                    try:
                        cc = json.loads(cc)
                    except (json.JSONDecodeError, TypeError):
                        cc = None
                node = {
                    "key": f"{canonical}||{level}",
                    "title": r["title"] or canonical,
                    "order": r["order"],
                    "level": level,
                    "chapter_no": r["chapter_no"],
                    "frequency": r["frequency"],
                    "rigidity": r["rigidity"],
                    "is_universal": r["rigidity"] == "rigid",
                    "purpose_preview": (r["purpose"] or "")[:80],
                    "content_contract_summary": {
                        "required_count": len((cc or {}).get("required_elements", [])),
                        "optional_count": len((cc or {}).get("optional_elements", [])),
                        "total_reports": (cc or {}).get("total_reports", 0),
                    } if cc else None,
                    "children": [],
                }
                nodes[nkey] = node
                pk = r["parent_key"]
                pl = r["parent_level"]
                if pk is not None and pl is not None and (pk, pl) in nodes:
                    nodes[(pk, pl)]["children"].append(node)
                else:
                    roots.append(node)
            return roots

    async def update_chapter_template(
        self,
        domain: str,
        report_type: str,
        canonical_key: str,
        updates: dict[str, Any],
        *,
        attribution: str = "",
        kb_id: str = "",
    ) -> bool:
        """更新章节模板字段，按 (canonical, level) 身份匹配（与 get_chapter_outline 同款拆分）。"""
        import json as _json

        allowed_fields = {
            "purpose", "key_points", "writing_hints", "regulations",
            "content_contract", "extraction_regex",
            "expected_tables", "expected_charts", "expected_formulas",
        }
        filtered = {k: v for k, v in updates.items() if k in allowed_fields}
        if not filtered:
            return False

        # chapter_key 支持 "canonical||level" 复合格式(list_outline_templates 返回)，纯 canonical 时不限 level
        parts = (canonical_key or "").split("||")
        canonical = parts[0]
        level = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None

        set_clauses = []
        params: dict[str, Any] = {"domain": domain, "rt": report_type, "key": canonical}
        if level is not None:
            params["lvl"] = level
        for field, value in filtered.items():
            if field in ("key_points", "regulations", "expected_tables", "expected_charts", "expected_formulas", "content_contract"):
                params[field] = _json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
            else:
                params[field] = value
            set_clauses.append(f"ch.{field} = ${field}")

        level_clause = "AND ch.level = $lvl" if level is not None else ""
        scope_clause = ""
        if attribution:
            scope_clause = "AND ch.attribution = $attribution"
            params["attribution"] = attribution
        elif kb_id:
            scope_clause = "AND ch.kb_id = $kb_id"
            params["kb_id"] = kb_id
        # 与 GET 同款确定性选取:同 canonical 多节点时只更新 std 优先的那个,保证保存→刷新读回同一节点
        params["std_prefix"] = f"CH_{domain}_{report_type}_std_"
        with self._driver.session() as session:
            result = session.run(
                f"""
                MATCH (ch:ChapterTemplate)
                WHERE ch.domain = $domain AND ch.report_type = $rt
                  AND ch.canonical_chapter_key = $key
                  {level_clause}
                  {scope_clause}
                WITH ch
                ORDER BY CASE WHEN ch.id STARTS WITH $std_prefix THEN 0 ELSE 1 END, ch.id
                LIMIT 1
                SET {', '.join(set_clauses)}
                RETURN count(ch) AS cnt
                """,
                **params,
            )
            rec = result.single()
            return rec is not None and rec["cnt"] > 0

    async def lookup_chapter_order(
        self, domain: str, report_type: str, canonical_key: str, *, attribution: str = "", kb_id: str = ""
    ) -> int | None:
        """查询章节顺序号。"""
        chapter_filter, chapter_params = _chapter_scope_filter(
            "ch", domain, report_type, attribution, kb_id
        )
        with self._driver.session() as session:
            result = session.run(
                _render_cypher(
                    """
                MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt, canonical_chapter_key: $key})
                WHERE true __CHAPTER_FILTER__
                RETURN ch.`order` AS `order`
                ORDER BY ch.`order`, ch.id
                LIMIT 1
                """,
                    chapter_filter=chapter_filter,
                ),
                domain=domain,
                rt=report_type,
                key=canonical_key,
                **chapter_params,
            )
            rec = result.single()
            if rec is None:
                return None
            order = rec["order"]
            return int(order) if order is not None else None

    async def get_template_graph(
        self,
        domain: str,
        report_type: str,
        *,
        scope: str = "corpus",
        attribution: str = "",
        kb_id: str = "",
        max_nodes: int = 300,
        node_types: str = "",
        search: str = "",
        focus_id: str = "",
        focus_depth: int = 1,
        quality_issues: bool = False,
    ) -> dict[str, Any]:
        """返回大纲模板图谱的只读节点/边投影。

        scope=std 只返回标准种子章节层级；corpus 只返回语料章节及其角色/模板；
        all 同时返回。std 节点始终共享，corpus 节点按 attribution/kb_id 过滤。
        max_nodes 限制总节点数，超出时 truncated=True。

        查询/验证模式（与 scope、归属过滤叠加）：
        - node_types：逗号分隔的类型白名单（chapter/role/template/slot/entity/legal_ref/document），
          在预算层裁剪，截断标记如实反映可见类型；
        - search：关键字匹配（title/canonical/role/text_pattern/name/code/id），返回
          命中节点（≤50）及其 1 跳邻域，响应附 matches 列表；
        - focus_id + focus_depth(1-3)：以焦点节点为中心取多跳邻域子图；焦点节点必须
          属于当前 scope/归属范围，邻域不做归属过滤（展示真实关联，含共享 std 节点），
          响应附 focus 回显；
        - quality_issues=True：响应附加 issues 质量检查聚合（计数 + 问题节点 id ≤50）。
        """
        if scope not in {"std", "corpus", "all"}:
            raise ValueError(f"不支持的 scope: {scope}")
        max_nodes = max(1, int(max_nodes))
        try:
            focus_depth = int(focus_depth)
        except (TypeError, ValueError):
            raise ValueError(f"不支持的邻域深度: {focus_depth}") from None
        if not 1 <= focus_depth <= 3:
            raise ValueError(f"邻域深度必须在 1-3 之间: {focus_depth}")
        requested_types = {t.strip() for t in (node_types or "").split(",") if t.strip()}
        invalid_types = requested_types - _GRAPH_NODE_TYPE_KEYS
        if invalid_types:
            raise ValueError(f"不支持的节点类型: {','.join(sorted(invalid_types))}")
        enabled_types = requested_types or set(_GRAPH_NODE_TYPE_KEYS)
        search_term = (search or "").strip()
        focus_key = (focus_id or "").strip()
        std_prefix = f"CH_{domain}_{report_type}_std_"
        params: dict[str, Any] = {
            "domain": domain,
            "rt": report_type,
            "std_prefix": std_prefix,
        }

        conditions: list[str] = []
        if scope == "std":
            conditions.append("ch.id STARTS WITH $std_prefix")
        else:
            corpus_conditions: list[str] = []
            if attribution:
                corpus_conditions.append("ch.attribution = $attribution")
                params["attribution"] = attribution
            if kb_id:
                corpus_conditions.append("ch.kb_id = $kb_id")
                params["kb_id"] = kb_id
            if scope == "corpus":
                conditions.append("NOT ch.id STARTS WITH $std_prefix")
                conditions.extend(corpus_conditions)
            elif corpus_conditions:
                corpus_filter = " AND ".join(corpus_conditions)
                conditions.append(f"(ch.id STARTS WITH $std_prefix OR ({corpus_filter}))")
        where_clause = " AND ".join(conditions) if conditions else "true"

        # 查询/验证模式：聚焦与搜索走独立子图构造；全景模式叠加类型预算门
        if focus_key or search_term:
            return self._graph_query_view(
                domain=domain,
                report_type=report_type,
                scope=scope,
                attribution=attribution,
                kb_id=kb_id,
                std_prefix=std_prefix,
                enabled_types=enabled_types,
                focus_key=focus_key,
                focus_depth=focus_depth,
                search_term=search_term,
                max_nodes=max_nodes,
                quality_issues=quality_issues,
            )

        type_enabled = {
            "chapter": "chapter" in enabled_types,
            "role": "role" in enabled_types,
            "template": "template" in enabled_types,
            "slot": "slot" in enabled_types,
            "legal_ref": "legal_ref" in enabled_types,
            "document": "document" in enabled_types,
        }

        # 章节是投影的根：关闭章节会级联隐藏下游链路（角色→模板→槽位/法规/文档）
        chapter_budget = max(1, max_nodes // 2) if type_enabled["chapter"] else 0
        with self._driver.session() as session:
            chapter_rows = [
                dict(record)
                for record in session.run(
                    _render_cypher(
                        """
                        MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt})
                        WHERE __WHERE__
                        OPTIONAL MATCH (dol:DomainOutline)-[:HAS_CHAPTER]->(ch)
                        WITH ch, collect(DISTINCT dol.id) AS outline_ids
                        ORDER BY ch.level, ch.`order`, ch.id
                        LIMIT $limit
                        RETURN ch.id AS id, ch.title AS title,
                               ch.canonical_chapter_key AS canonical_chapter_key,
                               ch.level AS level, ch.`order` AS `order`,
                               ch.chapter_no AS chapter_no, ch.rigidity AS rigidity,
                               ch.frequency AS frequency, ch.kb_id AS kb_id,
                               ch.attribution AS attribution, ch.purpose AS purpose,
                               ch.key_points AS key_points,
                               ch.content_contract AS content_contract,
                               ch.id STARTS WITH $std_prefix AS is_std,
                               outline_ids
                        """,
                        where=where_clause,
                    ),
                    limit=chapter_budget + 1,
                    **params,
                )
            ]
            chapter_truncated = len(chapter_rows) > chapter_budget
            chapter_rows = chapter_rows[:chapter_budget]
            outline_ids = sorted(
                {outline_id for row in chapter_rows for outline_id in (row.get("outline_ids") or []) if outline_id}
            )

            outline_rows = []
            if outline_ids:
                outline_rows = [
                    dict(record)
                    for record in session.run(
                        """
                        MATCH (dol:DomainOutline)
                        WHERE dol.id IN $ids
                        RETURN dol.id AS id, dol.domain AS domain,
                               dol.report_type AS report_type,
                               dol.source_count AS source_count,
                               dol.attribution AS attribution,
                               dol.kb_id AS kb_id
                        """,
                        ids=outline_ids,
                    )
                ]

            chapter_allowance = max(0, max_nodes - len(outline_rows))
            if len(chapter_rows) > chapter_allowance:
                chapter_rows = chapter_rows[:chapter_allowance]
                chapter_truncated = True
            chapter_ids = [row["id"] for row in chapter_rows]
            selected_outline_ids = {
                outline_id for row in chapter_rows for outline_id in (row.get("outline_ids") or []) if outline_id
            }
            outline_rows = [row for row in outline_rows if row["id"] in selected_outline_ids]

            role_rows: list[dict[str, Any]] = []
            role_truncated = False
            role_budget = (
                0
                if scope == "std" or not type_enabled["role"]
                else max(0, max_nodes - len(outline_rows) - len(chapter_rows))
            )
            if role_budget > 0:
                if type_enabled["chapter"] and chapter_ids:
                    role_rows = [
                        dict(record)
                        for record in session.run(
                            """
                            UNWIND $chapter_ids AS chapter_id
                            MATCH (ch:ChapterTemplate {id: chapter_id})-[r:REQUIRES_PARAGRAPH_ROLE]->(pr:ParagraphRole)
                            RETURN ch.id AS chapter_id, pr.id AS id, pr.role AS role,
                                   pr.`order` AS `order`, pr.required_slots AS required_slots,
                                   pr.kb_id AS kb_id, pr.attribution AS attribution
                            ORDER BY chapter_id, pr.`order`, pr.id
                            LIMIT $limit
                            """,
                            chapter_ids=chapter_ids,
                            limit=role_budget + 1,
                        )
                    ]
                else:
                    # 章节被过滤掉时的直取路径：按归属过滤角色，不挂章节边
                    role_guards = ""
                    if attribution:
                        role_guards += " AND pr.attribution = $attribution"
                    if kb_id:
                        role_guards += " AND pr.kb_id = $kb_id"
                    role_rows = [
                        dict(record)
                        for record in session.run(
                            f"""
                            MATCH (pr:ParagraphRole) WHERE true{role_guards}
                            RETURN null AS chapter_id, pr.id AS id, pr.role AS role,
                                   pr.`order` AS `order`, pr.required_slots AS required_slots,
                                   pr.kb_id AS kb_id, pr.attribution AS attribution
                            ORDER BY pr.`order`, pr.id
                            LIMIT $limit
                            """,
                            limit=role_budget + 1,
                            **params,
                        )
                    ]
                role_truncated = len(role_rows) > role_budget
                role_rows = role_rows[:role_budget]
            role_ids = [row["id"] for row in role_rows]

            template_rows: list[dict[str, Any]] = []
            template_truncated = False
            template_budget = max(
                0,
                max_nodes - len(outline_rows) - len(chapter_rows) - len(role_rows),
            )
            if template_budget > 0 and type_enabled["template"] and scope != "std":
                if role_ids:
                    template_rows = [
                        dict(record)
                        for record in session.run(
                            """
                            UNWIND $role_ids AS role_id
                            MATCH (pr:ParagraphRole {id: role_id})-[r:REALIZED_BY]->(pt:ParagraphTemplate)
                            RETURN pr.id AS role_id, pt.id AS id, pt.text_pattern AS text_pattern,
                                   pt.classify_type AS classify_type, pt.source_only AS source_only,
                                   pt.kb_id AS kb_id, pt.attribution AS attribution
                            ORDER BY role_id, pt.id
                            LIMIT $limit
                            """,
                            role_ids=role_ids,
                            limit=template_budget + 1,
                        )
                    ]
                else:
                    # 角色/章节被过滤时的直取路径：按 domain/rt + 归属过滤模板
                    template_scope, template_params = _template_scope_filter("pt", attribution, kb_id)
                    template_rows = [
                        dict(record)
                        for record in session.run(
                            f"""
                            MATCH (pt:ParagraphTemplate {{domain: $domain, report_type: $rt}})
                            WHERE true{template_scope}
                            RETURN pt.id AS id, pt.text_pattern AS text_pattern,
                                   pt.classify_type AS classify_type, pt.source_only AS source_only,
                                   pt.kb_id AS kb_id, pt.attribution AS attribution
                            ORDER BY pt.id
                            LIMIT $limit
                            """,
                            limit=template_budget + 1,
                            domain=domain,
                            rt=report_type,
                            **template_params,
                        )
                    ]
                template_truncated = len(template_rows) > template_budget
                template_rows = template_rows[:template_budget]
            template_ids = [row["id"] for row in template_rows]

            slot_rows: list[dict[str, Any]] = []
            slot_truncated = False
            slot_budget = max(
                0,
                max_nodes - len(outline_rows) - len(chapter_rows) - len(role_rows) - len(template_rows),
            )
            if slot_budget > 0 and type_enabled["slot"] and scope != "std":
                if template_ids:
                    slot_rows = [
                        dict(record)
                        for record in session.run(
                            """
                            UNWIND $template_ids AS template_id
                            MATCH (pt:ParagraphTemplate {id: template_id})
                            OPTIONAL MATCH (pt)-[:HAS_SLOT]->(slot:Slot)
                            OPTIONAL MATCH (slot)-[:CONSTRAINS]->(es:EntitySchema)
                            RETURN pt.id AS template_id, slot.id AS slot_id,
                                   slot.name AS slot_name, slot.type AS slot_type,
                                   es.id AS entity_id, es.name AS entity_name
                            ORDER BY template_id, slot_id, entity_id
                            LIMIT $limit
                            """,
                            template_ids=template_ids,
                            limit=slot_budget + 1,
                        )
                    ]
                else:
                    # 上游被过滤时的直取路径：槽位是共享词表，按 kb_id 归口
                    slot_guards = " AND sl.kb_id = $kb_id" if kb_id else ""
                    slot_rows = [
                        dict(record)
                        for record in session.run(
                            f"""
                            MATCH (sl:Slot) WHERE true{slot_guards}
                            RETURN null AS template_id, sl.id AS slot_id,
                                   sl.name AS slot_name, sl.type AS slot_type,
                                   null AS entity_id, null AS entity_name
                            ORDER BY sl.id
                            LIMIT $limit
                            """,
                            limit=slot_budget + 1,
                            kb_id=kb_id,
                        )
                    ]
                slot_truncated = len(slot_rows) > slot_budget
                slot_rows = slot_rows[:slot_budget]

            ref_rows: list[dict[str, Any]] = []
            ref_truncated = False
            ref_budget = max(
                0,
                max_nodes
                - len(outline_rows)
                - len(chapter_rows)
                - len(role_rows)
                - len(template_rows)
                - len(slot_rows),
            )
            if ref_budget > 0 and type_enabled["legal_ref"] and scope != "std":
                if template_ids:
                    ref_rows = [
                        dict(record)
                        for record in session.run(
                            """
                            UNWIND $template_ids AS template_id
                            MATCH (pt:ParagraphTemplate {id: template_id})-[:CITES]->(lr:LegalReference)
                            RETURN pt.id AS template_id, lr.id AS id, lr.name AS name,
                                   lr.code AS code, lr.type AS type, lr.frequency AS frequency
                            ORDER BY template_id, lr.id
                            LIMIT $limit
                            """,
                            template_ids=template_ids,
                            limit=ref_budget + 1,
                        )
                    ]
                else:
                    # 上游被过滤时的直取路径：按归属过滤法规
                    ref_scope, ref_params = _template_scope_filter("lr", attribution, kb_id)
                    ref_rows = [
                        dict(record)
                        for record in session.run(
                            f"""
                            MATCH (lr:LegalReference) WHERE true{ref_scope}
                            RETURN null AS template_id, lr.id AS id, lr.name AS name,
                                   lr.code AS code, lr.type AS type, lr.frequency AS frequency
                            ORDER BY lr.id
                            LIMIT $limit
                            """,
                            limit=ref_budget + 1,
                            **ref_params,
                        )
                    ]
                ref_truncated = len(ref_rows) > ref_budget
                ref_rows = ref_rows[:ref_budget]

            document_rows: list[dict[str, Any]] = []
            document_truncated = False
            document_budget = max(
                0,
                max_nodes
                - len(outline_rows)
                - len(chapter_rows)
                - len(role_rows)
                - len(template_rows)
                - len(slot_rows)
                - len(ref_rows),
            )
            if document_budget > 0 and type_enabled["document"] and scope != "std":
                if chapter_ids:
                    document_rows = [
                        dict(record)
                        for record in session.run(
                            """
                            UNWIND $chapter_ids AS chapter_id
                            MATCH (d:Document)-[:CONTAINS_CHAPTER]->(ch:ChapterTemplate {id: chapter_id})
                            WITH d, collect(DISTINCT ch.id) AS chapter_ids
                            RETURN d.id AS id, d.title AS title, d.kb_id AS kb_id,
                                   d.attribution AS attribution, chapter_ids
                            ORDER BY id
                            LIMIT $limit
                            """,
                            chapter_ids=chapter_ids,
                            limit=document_budget + 1,
                        )
                    ]
                else:
                    # 章节/上游被过滤时的直取路径：按归属过滤文档
                    doc_scope, doc_params = _template_scope_filter("d", attribution, kb_id)
                    document_rows = [
                        dict(record)
                        for record in session.run(
                            f"""
                            MATCH (d:Document) WHERE true{doc_scope}
                            RETURN d.id AS id, d.title AS title, d.kb_id AS kb_id,
                                   d.attribution AS attribution, [] AS chapter_ids
                            ORDER BY id
                            LIMIT $limit
                            """,
                            limit=document_budget + 1,
                            **doc_params,
                        )
                    ]
                document_truncated = len(document_rows) > document_budget
                document_rows = document_rows[:document_budget]

            scope_rows = [
                dict(record)
                for record in session.run(
                    """
                    MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt})
                    WHERE NOT ch.id STARTS WITH $std_prefix
                    RETURN ch.attribution AS attribution, ch.kb_id AS kb_id,
                           count(*) AS chapters
                    ORDER BY chapters DESC, kb_id
                    LIMIT 20
                    """,
                    **params,
                )
            ]

            issues: list[dict[str, Any]] = []
            if quality_issues:
                issues = self._collect_quality_issues(
                    session, domain, report_type, scope, attribution, kb_id, std_prefix
                )

        nodes: dict[str, dict[str, Any]] = {}

        def add_node(
            node_id: str | None,
            name: str | None,
            node_type: str,
            properties: dict[str, Any],
        ) -> None:
            if not node_id or node_id in nodes:
                return
            nodes[node_id] = {
                "id": node_id,
                "name": name or node_id,
                "type": node_type,
                "properties": properties,
            }

        std_outline_ids = {
            outline_id
            for row in chapter_rows
            if row["is_std"]
            for outline_id in (row.get("outline_ids") or [])
            if outline_id
        }
        for row in outline_rows:
            add_node(
                row["id"],
                row["id"],
                "DomainOutline",
                {
                    "domain": row["domain"],
                    "report_type": row["report_type"],
                    "source_count": row["source_count"],
                    "attribution": row["attribution"],
                    "kb_id": row["kb_id"],
                    "is_std": row["id"] in std_outline_ids,
                },
            )
        for row in chapter_rows:
            add_node(
                row["id"],
                row["title"] or row["canonical_chapter_key"] or row["id"],
                "ChapterTemplate",
                {
                    "canonical_chapter_key": row["canonical_chapter_key"],
                    "level": row["level"],
                    "order": row["order"],
                    "chapter_no": row["chapter_no"],
                    "rigidity": row["rigidity"],
                    "frequency": row["frequency"],
                    "kb_id": row["kb_id"],
                    "attribution": row["attribution"],
                    "purpose": row["purpose"],
                    "key_points": _parse_json_field(row["key_points"]),
                    "content_contract": _parse_json_value(row["content_contract"]),
                    "is_std": bool(row["is_std"]),
                },
            )
        for row in role_rows:
            add_node(
                row["id"],
                row["role"] or row["id"],
                "ParagraphRole",
                {
                    "role": row["role"],
                    "order": row["order"],
                    "required_slots": _parse_json_field(row["required_slots"]),
                    "kb_id": row["kb_id"],
                    "attribution": row["attribution"],
                },
            )
        for row in template_rows:
            text = row["text_pattern"] or ""
            name = text[:80] + ("…" if len(text) > 80 else "")
            add_node(
                row["id"],
                name or row["id"],
                "ParagraphTemplate",
                {
                    "text_pattern": text,
                    "classify_type": row["classify_type"],
                    "source_only": row["source_only"],
                    "kb_id": row["kb_id"],
                    "attribution": row["attribution"],
                },
            )
        for row in slot_rows:
            if row.get("slot_id"):
                add_node(
                    row["slot_id"],
                    row["slot_name"] or row["slot_id"],
                    "Slot",
                    {"name": row["slot_name"], "type": row["slot_type"]},
                )
            if row.get("entity_id"):
                add_node(
                    row["entity_id"],
                    row["entity_name"] or row["entity_id"],
                    "EntitySchema",
                    {"name": row["entity_name"]},
                )
        for row in ref_rows:
            add_node(
                row["id"],
                row["code"] or row["name"] or row["id"],
                "LegalReference",
                {
                    "name": row["name"],
                    "code": row["code"],
                    "type": row["type"],
                    "frequency": row["frequency"],
                },
            )
        for row in document_rows:
            add_node(
                row["id"],
                row["title"] or row["id"],
                "Document",
                {
                    "kb_id": row["kb_id"],
                    "attribution": row["attribution"],
                },
            )

        # 类型独立直取后，跨类型关系统一由「可见节点间连边」查询补齐
        all_ids = list(nodes)
        with self._driver.session() as session:
            edge_rows = [
                dict(record)
                for record in session.run(
                    "MATCH (a)-[r]->(b) WHERE a.id IN $ids AND b.id IN $ids "
                    "RETURN DISTINCT a.id AS source_id, b.id AS target_id, type(r) AS rel_type",
                    ids=all_ids,
                )
            ]
        graph_edges = [
            {
                "id": f"{row['rel_type']}:{row['source_id']}:{row['target_id']}",
                "source_id": row["source_id"],
                "target_id": row["target_id"],
                "type": row["rel_type"],
            }
            for row in edge_rows
        ]
        type_counts: dict[str, int] = {}
        for node in nodes.values():
            type_counts[node["type"]] = type_counts.get(node["type"], 0) + 1

        return {
            "nodes": list(nodes.values()),
            "edges": graph_edges,
            "truncated": any(
                [
                    chapter_truncated,
                    role_truncated,
                    template_truncated,
                    slot_truncated,
                    ref_truncated,
                    document_truncated,
                ]
            ),
            "scope": scope,
            "stats": {
                "chapters": type_counts.get("ChapterTemplate", 0),
                "roles": type_counts.get("ParagraphRole", 0),
                "templates": type_counts.get("ParagraphTemplate", 0),
                "slots": type_counts.get("Slot", 0),
                "entities": type_counts.get("EntitySchema", 0),
                "legal_references": type_counts.get("LegalReference", 0),
                "documents": type_counts.get("Document", 0),
                "total_nodes": len(nodes),
                "total_edges": len(graph_edges),
            },
            "available_scopes": [
                {
                    "attribution": row["attribution"],
                    "kb_id": row["kb_id"],
                    "chapters": row["chapters"],
                }
                for row in scope_rows
            ],
            "issues": issues,
        }

    # ------------------------------------------------------------------
    # 查询/验证模式：聚焦邻域与关键字搜索（只读子图构造）
    # ------------------------------------------------------------------

    def _graph_query_view(
        self,
        *,
        domain: str,
        report_type: str,
        scope: str,
        attribution: str,
        kb_id: str,
        std_prefix: str,
        enabled_types: set[str],
        focus_key: str,
        focus_depth: int,
        search_term: str,
        max_nodes: int,
        quality_issues: bool = False,
    ) -> dict[str, Any]:
        """聚焦/搜索模式的通用子图视图。

        聚焦模式以焦点节点为种子取 1-3 跳邻域；搜索模式返回全部命中节点（≤50）
        及其 1 跳邻域。焦点/命中节点必须属于当前 scope/归属；邻域不做归属过滤
        （展示真实关联，含共享 std/槽位节点）。类型过滤只作用于邻域，种子节点
        是用户显式定位的对象，始终保留。
        """
        keep_depth = focus_depth if focus_key else 1
        with self._driver.session() as session:
            if focus_key:
                seed_rows = [
                    dict(record)
                    for record in session.run(
                        "MATCH (n) WHERE n.id = $id RETURN labels(n) AS labels, properties(n) AS props",
                        id=focus_key,
                    )
                ]
                if not seed_rows:
                    raise ValueError(f"焦点节点不存在: {focus_key}")
                if not self._seed_in_scope(
                    seed_rows[0]["props"] or {}, seed_rows[0]["labels"] or [], scope, attribution, kb_id, std_prefix
                ):
                    raise ValueError(f"焦点节点不属于当前 scope/归属范围: {focus_key}")
                matches: list[dict[str, Any]] = []
                seed_ids = [focus_key]
            else:
                matches = self._search_graph_matches(
                    session,
                    domain,
                    report_type,
                    scope,
                    attribution,
                    kb_id,
                    std_prefix,
                    enabled_types,
                    search_term,
                )
                seed_ids = [item["id"] for item in matches]

            scope_rows = self._graph_scope_rows(session, domain, report_type, std_prefix)
            issues: list[dict[str, Any]] = []
            if quality_issues:
                issues = self._collect_quality_issues(
                    session, domain, report_type, scope, attribution, kb_id, std_prefix
                )

            nodes: dict[str, dict[str, Any]] = {}
            truncated = False
            if seed_ids:
                raw_nodes = self._fetch_neighborhood(session, seed_ids)
                ordered: list[tuple[int, str]] = []
                for node_id, info in raw_nodes.items():
                    is_seed = node_id in seed_ids
                    if not is_seed and (info["dist"] > keep_depth or info["type"] not in enabled_types):
                        continue
                    ordered.append((0 if is_seed else info["dist"], node_id))
                    nodes[node_id] = self._graph_generic_node(node_id, info["labels"], info["props"], std_prefix)
                ordered.sort()
                if len(ordered) > max_nodes:
                    truncated = True
                    dropped = {node_id for _, node_id in ordered[max_nodes:]}
                    for node_id in dropped:
                        nodes.pop(node_id, None)
                kept_ids = list(nodes)
                edge_rows = self._graph_edges_between(session, kept_ids)
                graph_edges = [
                    {
                        "id": f"{row['rel_type']}:{row['source_id']}:{row['target_id']}",
                        "source_id": row["source_id"],
                        "target_id": row["target_id"],
                        "type": row["rel_type"],
                    }
                    for row in edge_rows
                ]
            else:
                graph_edges = []

        type_counts: dict[str, int] = {}
        for node in nodes.values():
            type_counts[node["type"]] = type_counts.get(node["type"], 0) + 1

        payload: dict[str, Any] = {
            "nodes": list(nodes.values()),
            "edges": graph_edges,
            "truncated": truncated,
            "scope": scope,
            "stats": {
                "chapters": type_counts.get("ChapterTemplate", 0),
                "roles": type_counts.get("ParagraphRole", 0),
                "templates": type_counts.get("ParagraphTemplate", 0),
                "slots": type_counts.get("Slot", 0),
                "entities": type_counts.get("EntitySchema", 0),
                "legal_references": type_counts.get("LegalReference", 0),
                "documents": type_counts.get("Document", 0),
                "total_nodes": len(nodes),
                "total_edges": len(graph_edges),
            },
            "available_scopes": scope_rows,
            "issues": issues,
        }
        if focus_key:
            payload["focus"] = {"id": focus_key, "depth": focus_depth}
        if search_term:
            payload["matches"] = matches
        return payload

    def _seed_in_scope(
        self,
        props: dict[str, Any],
        labels: list[str],
        scope: str,
        attribution: str,
        kb_id: str,
        std_prefix: str,
    ) -> bool:
        """判断候选种子节点是否属于当前 scope/归属范围。"""
        node_id = str(props.get("id") or "")
        if "ChapterTemplate" in labels:
            is_std = node_id.startswith(std_prefix)
            attr_ok = (not attribution) or props.get("attribution") == attribution
            kb_ok = (not kb_id) or props.get("kb_id") == kb_id
            if scope == "std":
                return is_std
            if scope == "corpus":
                return (not is_std) and attr_ok and kb_ok
            return is_std or (attr_ok and kb_ok)
        if attribution and props.get("attribution") != attribution:
            return False
        if kb_id and props.get("kb_id") != kb_id:
            return False
        return True

    def _fetch_neighborhood(self, session, seed_ids: list[str]) -> dict[str, dict[str, Any]]:
        """取种子节点 3 跳内的节点（带最短距离），供上层按深度裁剪。"""
        rows = session.run(
            """
            MATCH (start) WHERE start.id IN $seeds
            OPTIONAL MATCH p = (start)-[*1..3]-(nd)
            WITH start, nd, CASE WHEN p IS NULL THEN 0 ELSE length(p) END AS dist
            RETURN coalesce(nd.id, start.id) AS node_id,
                   labels(coalesce(nd, start)) AS labels,
                   properties(coalesce(nd, start)) AS props,
                   min(dist) AS dist
            """,
            seeds=seed_ids,
        )
        raw: dict[str, dict[str, Any]] = {}
        for row in rows:
            node_id = row["node_id"]
            if not node_id or node_id in raw:
                continue
            props = self._safe_props(row["props"] or {})
            raw[node_id] = {
                "labels": row["labels"] or [],
                "props": props,
                "dist": row["dist"] or 0,
                "type": self._label_to_type(row["labels"] or []),
            }
        return raw

    @staticmethod
    def _safe_props(props: dict[str, Any]) -> dict[str, Any]:
        """Neo4j 时间/空间类型无法被 pydantic JSON 序列化，统一降级为字符串。"""
        safe: dict[str, Any] = {}
        for key, value in props.items():
            if value is None or isinstance(value, (str, int, float, bool)):
                safe[key] = value
            else:
                safe[key] = str(value)
        return safe

    def _label_to_type(self, labels: list[str]) -> str:
        primary = next((lb for lb in _GRAPH_PRIMARY_LABELS if lb in labels), None)
        return _GRAPH_LABEL_TYPE_KEY.get(primary, "Unknown") if primary else "Unknown"

    def _graph_generic_node(
        self, node_id: str, labels: list[str], props: dict[str, Any], std_prefix: str
    ) -> dict[str, Any]:
        """把通用属性节点转换为前端投影节点（name/type/properties）。"""
        node_type = self._label_to_type(labels)
        name = props.get("title") or props.get("name") or props.get("role") or props.get("code") or node_id
        if props.get("text_pattern"):
            text = props["text_pattern"]
            name = text[:80] + ("…" if len(text) > 80 else "")
        if "ChapterTemplate" in labels:
            props = {**props, "is_std": node_id.startswith(std_prefix)}
        return {"id": node_id, "name": name, "type": node_type, "properties": props}

    def _graph_edges_between(self, session, kept_ids: list[str]) -> list[dict[str, Any]]:
        return [
            dict(record)
            for record in session.run(
                """
                MATCH (a)-[r]->(b) WHERE a.id IN $ids AND b.id IN $ids
                RETURN DISTINCT a.id AS source_id, b.id AS target_id, type(r) AS rel_type
                """,
                ids=kept_ids,
            )
        ]

    def _graph_scope_rows(self, session, domain: str, report_type: str, std_prefix: str) -> list[dict[str, Any]]:
        return [
            dict(record)
            for record in session.run(
                """
                MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt})
                WHERE NOT ch.id STARTS WITH $std_prefix
                RETURN ch.attribution AS attribution, ch.kb_id AS kb_id,
                       count(*) AS chapters
                ORDER BY chapters DESC, kb_id
                LIMIT 20
                """,
                domain=domain,
                rt=report_type,
                std_prefix=std_prefix,
            )
        ]

    def _search_graph_matches(
        self,
        session,
        domain: str,
        report_type: str,
        scope: str,
        attribution: str,
        kb_id: str,
        std_prefix: str,
        enabled_types: set[str],
        search_term: str,
    ) -> list[dict[str, Any]]:
        """跨投影标签搜索节点；命中上限 50，按 id 稳定排序。槽位/实体作为共享词表不做归属过滤。"""
        params: dict[str, Any] = {
            "domain": domain,
            "rt": report_type,
            "std_prefix": std_prefix,
            "q": search_term.lower(),
        }
        branches: list[str] = []
        if "chapter" in enabled_types:
            conds = ["n.domain = $domain", "n.report_type = $rt"]
            if scope == "std":
                conds.append("n.id STARTS WITH $std_prefix")
            elif scope == "corpus":
                conds.append("NOT n.id STARTS WITH $std_prefix")
            if attribution:
                conds.append("n.attribution = $attribution")
                params["attribution"] = attribution
            if kb_id:
                conds.append("n.kb_id = $kb_id")
                params["kb_id"] = kb_id
            branches.append("(n:ChapterTemplate AND " + " AND ".join(conds) + ")")
        for label, type_key in (
            ("ParagraphRole", "role"),
            ("ParagraphTemplate", "template"),
            ("LegalReference", "legal_ref"),
            ("Document", "document"),
            ("Slot", "slot"),
        ):
            if type_key not in enabled_types:
                continue
            guards: list[str] = []
            if type_key != "slot":
                if attribution:
                    guards.append("n.attribution = $attribution")
                    params.setdefault("attribution", attribution)
                if kb_id:
                    guards.append("n.kb_id = $kb_id")
                    params.setdefault("kb_id", kb_id)
            branch = f"(n:{label}" + (" AND " + " AND ".join(guards) if guards else "") + ")"
            branches.append(branch)
        if not branches:
            return []
        text_expr = (
            "toLower(coalesce(n.title,'') || ' ' || coalesce(n.canonical_chapter_key,'') "
            "|| ' ' || coalesce(n.role,'') || ' ' || coalesce(n.text_pattern,'') "
            "|| ' ' || coalesce(n.name,'') || ' ' || coalesce(n.code,'') || ' ' || coalesce(n.id,''))"
        )
        rows = session.run(
            f"MATCH (n) WHERE ({' OR '.join(branches)}) AND {text_expr} CONTAINS $q "
            "RETURN n.id AS id, labels(n) AS labels, properties(n) AS props "
            "ORDER BY id LIMIT 50",
            **params,
        )
        matches = [
            {
                "id": row["id"],
                "type": self._label_to_type(row["labels"] or []),
                "name": self._graph_generic_node(row["id"], row["labels"] or [], row["props"] or {}, std_prefix)[
                    "name"
                ],
            }
            for row in rows
            if row["id"]
        ]
        return matches

    def _collect_quality_issues(
        self,
        session,
        domain: str,
        report_type: str,
        scope: str,
        attribution: str,
        kb_id: str,
        std_prefix: str,
    ) -> list[dict[str, Any]]:
        """聚合六项图谱质量检查；每项返回真实计数与问题节点 id（≤50）。"""
        params: dict[str, Any] = {
            "domain": domain,
            "rt": report_type,
            "std_prefix": std_prefix,
        }
        if attribution:
            params["attribution"] = attribution
        if kb_id:
            params["kb_id"] = kb_id

        chapter_conds: list[str] = []
        if scope == "std":
            chapter_conds.append("{alias}.id STARTS WITH $std_prefix")
        elif scope == "corpus":
            chapter_conds.append("NOT {alias}.id STARTS WITH $std_prefix")
        if attribution:
            chapter_conds.append("{alias}.attribution = $attribution")
        if kb_id:
            chapter_conds.append("{alias}.kb_id = $kb_id")
        chapter_where = " AND ".join(c.format(alias="ch") for c in chapter_conds) if chapter_conds else "true"

        def type_conds(alias: str) -> list[str]:
            conds: list[str] = []
            if attribution:
                conds.append(f"{alias}.attribution = $attribution")
            if kb_id:
                conds.append(f"{alias}.kb_id = $kb_id")
            return conds

        def where(alias: str, extra: str = "") -> str:
            conds = type_conds(alias) + ([extra] if extra else [])
            return " AND ".join(conds) if conds else "true"

        def issue(check: str, label: str, alias: str, count_cypher: str, match_cypher: str, **extra) -> dict[str, Any]:
            total = session.run(count_cypher, **params).single()["c"]
            ids = [
                r["id"]
                for r in session.run(
                    match_cypher + f" RETURN {alias}.id AS id ORDER BY {alias}.id LIMIT 50", **params
                )
            ]
            item: dict[str, Any] = {"check": check, "label": label, "count": total, "node_ids": ids}
            item.update(extra)
            return item

        issues: list[dict[str, Any]] = []

        # 1. 章节缺编写目的（std 与语料在当前 scope 内分别计数）
        std_where = (
            f"{chapter_where} AND ch.id STARTS WITH $std_prefix AND (ch.purpose IS NULL OR trim(ch.purpose) = '')"
        )
        corpus_where = (
            f"{chapter_where} AND NOT ch.id STARTS WITH $std_prefix AND (ch.purpose IS NULL OR trim(ch.purpose) = '')"
        )
        purpose_std = session.run(
            f"MATCH (ch:ChapterTemplate {{domain: $domain, report_type: $rt}}) WHERE {std_where} RETURN count(ch) AS c",
            **params,
        ).single()["c"]
        purpose_corpus = session.run(
            f"MATCH (ch:ChapterTemplate {{domain: $domain, report_type: $rt}}) "
            f"WHERE {corpus_where} RETURN count(ch) AS c",
            **params,
        ).single()["c"]
        issues.append(
            {
                "check": "chapters_missing_purpose",
                "label": "章节缺编写目的",
                "count": purpose_std + purpose_corpus,
                "std_count": purpose_std,
                "corpus_count": purpose_corpus,
                "node_ids": [
                    r["id"]
                    for r in session.run(
                        f"MATCH (ch:ChapterTemplate {{domain: $domain, report_type: $rt}}) "
                        f"WHERE ({std_where}) OR ({corpus_where}) "
                        f"RETURN ch.id AS id ORDER BY ch.id LIMIT 50",
                        **params,
                    )
                ],
            }
        )

        # 2. 角色失去实现
        issues.append(
            issue(
                "roles_without_realization",
                "段落要点无关联模板",
                "pr",
                f"MATCH (pr:ParagraphRole) WHERE {where('pr', 'NOT (pr)-[:REALIZED_BY]->()')} RETURN count(pr) AS c",
                f"MATCH (pr:ParagraphRole) WHERE {where('pr', 'NOT (pr)-[:REALIZED_BY]->()')}",
            )
        )

        # 3. 模板无槽位
        issues.append(
            issue(
                "templates_without_slots",
                "模板无槽位",
                "pt",
                f"MATCH (pt:ParagraphTemplate) WHERE {where('pt', 'NOT (pt)-[:HAS_SLOT]->()')} RETURN count(pt) AS c",
                f"MATCH (pt:ParagraphTemplate) WHERE {where('pt', 'NOT (pt)-[:HAS_SLOT]->()')}",
            )
        )

        # 4. 槽位未绑定实体（Slot 是共享词表，仅按 kb_id 归口，无归属属性）
        slot_conds: list[str] = ["NOT (sl)-[:CONSTRAINS]->()"]
        if kb_id:
            slot_conds.append("sl.kb_id = $kb_id")
        slot_where = " AND ".join(slot_conds)
        issues.append(
            issue(
                "slots_without_entity",
                "槽位未绑定实体",
                "sl",
                f"MATCH (sl:Slot) WHERE {slot_where} RETURN count(sl) AS c",
                f"MATCH (sl:Slot) WHERE {slot_where}",
            )
        )

        # 5. 孤立节点（任何增删边都不存在的投影节点，删除清理回归的哨兵）
        chapter_branch_conds = [c.format(alias="n") for c in chapter_conds]
        chapter_branch = (
            "(n:ChapterTemplate AND n.domain = $domain AND n.report_type = $rt"
            + (" AND " + " AND ".join(chapter_branch_conds) if chapter_branch_conds else "")
            + ")"
        )
        scope_branches = [chapter_branch]
        for label in ("ParagraphRole", "ParagraphTemplate", "LegalReference", "Document"):
            conds = type_conds("n")
            scope_branches.append("(n:" + label + (" AND " + " AND ".join(conds) if conds else "") + ")")
        orphan_where = "(" + " OR ".join(scope_branches) + ") AND NOT (n)--()"
        issues.append(
            issue(
                "orphan_nodes",
                "孤立节点",
                "n",
                f"MATCH (n) WHERE {orphan_where} RETURN count(n) AS c",
                f"MATCH (n) WHERE {orphan_where}",
            )
        )

        # 6. std/语料身份冲突（std 节点携带归属属性）
        std_conflict_where = (
            "ch.id STARTS WITH $std_prefix "
            "AND ((ch.attribution IS NOT NULL AND ch.attribution <> '') OR (ch.kb_id IS NOT NULL AND ch.kb_id <> ''))"
        )
        issues.append(
            issue(
                "std_corpus_conflict",
                "std/语料身份冲突",
                "ch",
                f"MATCH (ch:ChapterTemplate {{domain: $domain, report_type: $rt}}) "
                f"WHERE {std_conflict_where} RETURN count(ch) AS c",
                f"MATCH (ch:ChapterTemplate {{domain: $domain, report_type: $rt}}) WHERE {std_conflict_where}",
            )
        )
        return issues
