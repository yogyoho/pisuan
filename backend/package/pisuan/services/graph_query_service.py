"""图谱查询服务:封装 Cypher,供工具直查 Neo4j 图谱。"""

from __future__ import annotations

import json
import os
from typing import Any

from neo4j import GraphDatabase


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
            return [r["key"] for r in result if r["key"]]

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
        attribution: str = "",
        kb_id: str = "",
    ) -> list[dict[str, Any]]:
        """查询某章节下的段落模板,含 Slot 和 LegalReference。

        section_key 精确匹配章节节点，只返回该节点段落角色关联的模板；
        canonical_key 保留旧的按名称递归查询，同名跨父路径时不保证唯一。
        顶级章节无模板时递归查子章节(HAS_CHILD*1..3),去重返回。
        """
        if section_key:
            return self._query_section_templates(
                domain, report_type, section_key, attribution=attribution, kb_id=kb_id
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
        self, domain: str, report_type: str, section_key: str, *, attribution: str = "", kb_id: str = ""
    ) -> list[dict[str, Any]]:
        """按章节节点精确查询模板，模板元数据携带所属叶子节身份。"""
        chapter_filter, chapter_params = _chapter_scope_filter(
            "ch", domain, report_type, attribution, kb_id
        )
        template_filter, template_params = _template_scope_filter("pt", attribution, kb_id)
        query_params = {**chapter_params, **template_params}
        with self._driver.session() as session:
            result = session.run(
                _render_cypher(
                    """
                MATCH (ch:ChapterTemplate {domain: $domain, report_type: $rt, id: $section_key})
                WHERE true __CHAPTER_FILTER__
                MATCH (ch)-[:REQUIRES_PARAGRAPH_ROLE]->(:ParagraphRole)-[:REALIZED_BY]->(pt:ParagraphTemplate)
                WHERE pt.domain = $domain AND pt.report_type = $rt __TEMPLATE_FILTER__
                OPTIONAL MATCH (pt)-[:HAS_SLOT]->(s:Slot)
                OPTIONAL MATCH (s)-[:CONSTRAINS]->(es:EntitySchema)
                OPTIONAL MATCH (pt)-[:CITES]->(lr:LegalReference)
                RETURN pt.id AS pt_id, pt.text_pattern AS pattern,
                       ch.id AS section_key, ch.canonical_chapter_key AS canonical_chapter_key,
                       ch.title AS chapter_title, ch.chapter_no AS chapter_no, ch.level AS section_level,
                       collect(DISTINCT {name: s.name, type: s.type, entity: es.name}) AS slots,
                       collect(DISTINCT {code: lr.code, name: lr.name}) AS refs
                ORDER BY pt_id
                """,
                    chapter_filter=chapter_filter,
                    template_filter=template_filter,
                ),
                domain=domain,
                rt=report_type,
                section_key=section_key,
                **query_params,
            )
            templates = []
            for rec in result:
                pattern = rec["pattern"]
                if not pattern:
                    continue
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
    ) -> dict[str, Any]:
        """返回大纲模板图谱的只读节点/边投影。

        scope=std 只返回标准种子章节层级；corpus 只返回语料章节及其角色/模板；
        all 同时返回。std 节点始终共享，corpus 节点按 attribution/kb_id 过滤。
        max_nodes 限制总节点数，超出时 truncated=True。
        """
        if scope not in {"std", "corpus", "all"}:
            raise ValueError(f"不支持的 scope: {scope}")
        max_nodes = max(1, int(max_nodes))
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

        chapter_budget = max(1, max_nodes // 2)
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

            hierarchy_rows: list[dict[str, Any]] = []
            if chapter_ids:
                hierarchy_rows = [
                    dict(record)
                    for record in session.run(
                        """
                        MATCH (parent:ChapterTemplate)-[:HAS_CHILD]->(child:ChapterTemplate)
                        WHERE parent.id IN $chapter_ids AND child.id IN $chapter_ids
                        RETURN parent.id AS parent_id, child.id AS child_id
                        ORDER BY parent.id, child.id
                        """,
                        chapter_ids=chapter_ids,
                    )
                ]

            role_rows: list[dict[str, Any]] = []
            role_truncated = False
            role_budget = 0 if scope == "std" else max(0, max_nodes - len(outline_rows) - len(chapter_rows))
            if chapter_ids and role_budget > 0:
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
                role_truncated = len(role_rows) > role_budget
                role_rows = role_rows[:role_budget]
            role_ids = [row["id"] for row in role_rows]

            template_rows: list[dict[str, Any]] = []
            template_truncated = False
            template_budget = max(
                0,
                max_nodes - len(outline_rows) - len(chapter_rows) - len(role_rows),
            )
            if role_ids and template_budget > 0:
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
                template_truncated = len(template_rows) > template_budget
                template_rows = template_rows[:template_budget]
            template_ids = [row["id"] for row in template_rows]

            slot_rows: list[dict[str, Any]] = []
            slot_truncated = False
            slot_budget = max(
                0,
                max_nodes - len(outline_rows) - len(chapter_rows) - len(role_rows) - len(template_rows),
            )
            if template_ids and slot_budget > 0:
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
            if template_ids and ref_budget > 0:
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
            if chapter_ids and scope != "std" and document_budget > 0:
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

        nodes: dict[str, dict[str, Any]] = {}
        edges: dict[str, dict[str, Any]] = {}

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

        def add_edge(source_id: str | None, target_id: str | None, edge_type: str) -> None:
            if not source_id or not target_id:
                return
            edge_id = f"{edge_type}:{source_id}:{target_id}"
            edges.setdefault(
                edge_id,
                {
                    "id": edge_id,
                    "source_id": source_id,
                    "target_id": target_id,
                    "type": edge_type,
                },
            )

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
            for outline_id in row.get("outline_ids") or []:
                add_edge(outline_id, row["id"], "HAS_CHAPTER")
        for row in hierarchy_rows:
            add_edge(row["parent_id"], row["child_id"], "HAS_CHILD")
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
            add_edge(row["chapter_id"], row["id"], "REQUIRES_PARAGRAPH_ROLE")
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
            add_edge(row["role_id"], row["id"], "REALIZED_BY")
        for row in slot_rows:
            if row.get("slot_id"):
                add_node(
                    row["slot_id"],
                    row["slot_name"] or row["slot_id"],
                    "Slot",
                    {"name": row["slot_name"], "type": row["slot_type"]},
                )
                add_edge(row["template_id"], row["slot_id"], "HAS_SLOT")
            if row.get("entity_id"):
                add_node(
                    row["entity_id"],
                    row["entity_name"] or row["entity_id"],
                    "EntitySchema",
                    {"name": row["entity_name"]},
                )
                if row.get("slot_id"):
                    add_edge(row["slot_id"], row["entity_id"], "CONSTRAINS")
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
            add_edge(row["template_id"], row["id"], "CITES")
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
            for chapter_id in row.get("chapter_ids") or []:
                add_edge(row["id"], chapter_id, "CONTAINS_CHAPTER")

        graph_edges = [edge for edge in edges.values() if edge["source_id"] in nodes and edge["target_id"] in nodes]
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
        }
