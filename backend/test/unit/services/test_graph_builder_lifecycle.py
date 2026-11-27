import uuid

from neo4j import GraphDatabase

from pisuan.services.graph_builder import GraphBuilder

NEO4J_URI = "bolt://graph:7687"
NEO4J_AUTH = ("neo4j", "0123456789")
REPORT_TYPE = "eia_report"


def _cleanup(driver, *kb_ids: str) -> None:
    with driver.session() as session:
        for kb_id in kb_ids:
            session.run("MATCH (n) WHERE n.kb_id = $kb_id DETACH DELETE n", kb_id=kb_id)


def _title(para_id: str, path: list[str], title: str) -> dict:
    return {
        "id": para_id,
        "is_title": True,
        "title": title,
        "section_path": path,
        "content": "",
        "classify_type": "heading",
    }


def _prose(para_id: str, path: list[str], content: str, refs: list[dict] | None = None) -> dict:
    template = {"generalized": content, "slots": []}
    if refs:
        template["legal_references"] = refs
    return {
        "id": para_id,
        "is_title": False,
        "title": "",
        "section_path": path,
        "content": content,
        "classify_type": "prose",
        "template": template,
    }


def _legal_ref(name: str, source_para_id: str, code: str) -> dict:
    return {
        "name": name,
        "code": code,
        "type": "technical_standard",
        "scope": "national",
        "authority": "",
        "effective_date": "",
        "source_para_id": source_para_id,
    }


def _build(
    builder: GraphBuilder,
    *,
    kb_id: str,
    doc_id: str,
    paragraphs: list[dict],
    domain: str,
    document_key: str | None = None,
    project_name: str = "",
) -> dict:
    return builder.build_knowledge_graph(
        kb_id=kb_id,
        doc_id=doc_id,
        doc_title=doc_id,
        source_paragraphs=paragraphs,
        domain_code=domain,
        report_type_code=REPORT_TYPE,
        document_key=document_key,
        project_name=project_name,
    )


def _node_exists(driver, label: str, node_id: str) -> bool:
    with driver.session() as session:
        count = session.run(
            "MATCH (n) WHERE n.id = $id AND $label IN labels(n) RETURN count(n) AS n",
            id=node_id,
            label=label,
        ).single()["n"]
    return count > 0


def _document_key(driver, doc_id: str) -> str:
    with driver.session() as session:
        return session.run("MATCH (d:Document {id: $doc}) RETURN d.document_key AS key", doc=doc_id).single()["key"]


def _template_id_by_text(driver, doc_id: str, text: str) -> str | None:
    with driver.session() as session:
        row = session.run(
            """
            MATCH (d:Document {id: $doc})-[:HAS_SECTION]->(:Section)-[:COMPOSED_OF]->
                  (pt:ParagraphTemplate {text_pattern: $text})
            RETURN pt.id AS id LIMIT 1
            """,
            doc=doc_id,
            text=text,
        ).single()
    return row["id"] if row else None


def _canonical_key(title: str) -> str:
    """测试标题均为 ASCII，canonical_chapter_key 等于去掉全部空白后的标题。"""
    return "".join(title.split())


def _chapter_id(driver, doc_id: str, title: str) -> str | None:
    with driver.session() as session:
        row = session.run(
            """
            MATCH (d:Document {id: $doc})-[:CONTAINS_CHAPTER]->
                  (ch:ChapterTemplate {canonical_chapter_key: $key})
            RETURN ch.id AS id LIMIT 1
            """,
            doc=doc_id,
            key=_canonical_key(title),
        ).single()
    return row["id"] if row else None


def _legal_frequency(driver, name: str) -> int:
    with driver.session() as session:
        row = session.run(
            "MATCH (lr:LegalReference {name: $name}) RETURN lr.frequency AS frequency", name=name
        ).single()
    return row["frequency"] if row else 0


def _legal_document_ids(driver, name: str) -> set[str]:
    with driver.session() as session:
        return {
            record["id"]
            for record in session.run(
                """
                MATCH (d:Document)-[:CITES_REF]->(lr:LegalReference {name: $name})
                RETURN DISTINCT d.id AS id
                """,
                name=name,
            )
        }


def _outline_source_count(driver, outline_id: str) -> int:
    with driver.session() as session:
        row = session.run(
            "MATCH (dol:DomainOutline {id: $id}) RETURN dol.source_count AS source_count",
            id=outline_id,
        ).single()
    return row["source_count"] if row else 0


def _chapter_frequency(driver, chapter_id: str) -> float:
    with driver.session() as session:
        return session.run(
            "MATCH (ch:ChapterTemplate {id: $id}) RETURN ch.frequency AS frequency",
            id=chapter_id,
        ).single()["frequency"]


def _outline_ids(driver, domain: str) -> list[str]:
    with driver.session() as session:
        return [
            record["id"]
            for record in session.run(
                "MATCH (dol:DomainOutline {domain: $domain, report_type: $rt}) RETURN dol.id AS id",
                domain=domain,
                rt=REPORT_TYPE,
            )
        ]


def test_reingest_removes_stale_sections_and_orphan_templates():
    """重入库删除旧子章节与失去来源的模板，仍被其他文档引用的共享模板保留。"""
    suffix = uuid.uuid4().hex[:10]
    domain = f"test_lifecycle_{suffix}"
    kb_id = f"kb_lifecycle_{suffix}"
    doc_a = f"doc_life_a_{suffix}"
    doc_b = f"doc_life_b_{suffix}"
    chapter_title = f"Chapter {suffix}"
    old_sub_title = f"Old Sub {suffix}"
    new_sub_title = f"New Sub {suffix}"
    shared_text = f"shared body {suffix}"
    orphan_text = f"orphan body {suffix}"
    new_text = f"new body {suffix}"

    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    builder = GraphBuilder()
    try:
        _cleanup(driver, kb_id)
        _build(
            builder,
            kb_id=kb_id,
            doc_id=doc_a,
            paragraphs=[
                _title(f"t1_{suffix}", ["1"], chapter_title),
                _title(f"t2_{suffix}", ["1", "1.1"], old_sub_title),
                _prose(f"p1_{suffix}", ["1"], shared_text),
                _prose(f"p2_{suffix}", ["1"], orphan_text),
            ],
            domain=domain,
        )
        _build(
            builder,
            kb_id=kb_id,
            doc_id=doc_b,
            paragraphs=[
                _title(f"t3_{suffix}", ["1"], f"Chapter B {suffix}"),
                _prose(f"p3_{suffix}", ["1"], shared_text),
            ],
            domain=domain,
        )

        old_sub_id = _chapter_id(driver, doc_a, old_sub_title)
        chapter_id = _chapter_id(driver, doc_a, chapter_title)
        shared_template_id = _template_id_by_text(driver, doc_a, shared_text)
        orphan_template_id = _template_id_by_text(driver, doc_a, orphan_text)
        assert old_sub_id and chapter_id and shared_template_id and orphan_template_id

        _build(
            builder,
            kb_id=kb_id,
            doc_id=doc_a,
            paragraphs=[
                _title(f"t4_{suffix}", ["1"], chapter_title),
                _title(f"t5_{suffix}", ["1", "1.2"], new_sub_title),
                _prose(f"p4_{suffix}", ["1"], new_text),
            ],
            domain=domain,
        )

        assert not _node_exists(driver, "Section", old_sub_id)
        assert not _node_exists(driver, "ParagraphTemplate", orphan_template_id)
        assert _node_exists(driver, "ParagraphTemplate", shared_template_id)
        assert _node_exists(driver, "ChapterTemplate", chapter_id)

        new_sub_id = _chapter_id(driver, doc_a, new_sub_title)
        assert new_sub_id and new_sub_id != old_sub_id
        with driver.session() as session:
            new_child_edges = session.run(
                """
                MATCH (:ChapterTemplate {id: $parent})-[:HAS_CHILD]->(:ChapterTemplate {id: $child})
                RETURN count(*) AS n
                """,
                parent=chapter_id,
                child=new_sub_id,
            ).single()["n"]
            old_child_edges = session.run(
                """
                MATCH (:ChapterTemplate {id: $parent})-[:HAS_CHILD]->(ch:ChapterTemplate)
                WHERE ch.title = $title
                RETURN count(*) AS n
                """,
                parent=chapter_id,
                title=old_sub_title,
            ).single()["n"]
            shared_sources = session.run(
                """
                MATCH (:Document {id: $doc})-[:HAS_SECTION]->(:Section)-[:COMPOSED_OF]->
                      (pt:ParagraphTemplate {id: $template})
                RETURN count(*) AS n
                """,
                doc=doc_b,
                template=shared_template_id,
            ).single()["n"]
        assert new_child_edges == 1
        assert old_child_edges == 0
        assert shared_sources == 1
    finally:
        builder.close()
        _cleanup(driver, kb_id)
        driver.close()


def test_reingest_updates_document_key_and_is_stable_for_same_content():
    """内容变化时 document_key 更新；相同内容重复构建保持稳定。"""
    suffix = uuid.uuid4().hex[:10]
    domain = f"test_doc_key_{suffix}"
    kb_id = f"kb_doc_key_{suffix}"
    doc_id = f"doc_key_{suffix}"
    title = f"Chapter {suffix}"

    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    builder = GraphBuilder()
    try:
        _cleanup(driver, kb_id)
        content_a = f"content A {suffix}"
        content_b = f"content B {suffix}"

        _build(
            builder,
            kb_id=kb_id,
            doc_id=doc_id,
            paragraphs=[_title(f"t1_{suffix}", ["1"], title), _prose(f"p1_{suffix}", ["1"], content_a)],
            domain=domain,
        )
        key_a = _document_key(driver, doc_id)

        _build(
            builder,
            kb_id=kb_id,
            doc_id=doc_id,
            paragraphs=[_title(f"t1_{suffix}", ["1"], title), _prose(f"p1_{suffix}", ["1"], content_b)],
            domain=domain,
        )
        key_b = _document_key(driver, doc_id)

        _build(
            builder,
            kb_id=kb_id,
            doc_id=doc_id,
            paragraphs=[_title(f"t1_{suffix}", ["1"], title), _prose(f"p1_{suffix}", ["1"], content_b)],
            domain=domain,
        )
        key_b_repeat = _document_key(driver, doc_id)

        assert key_a != key_b
        assert key_b_repeat == key_b
    finally:
        builder.close()
        _cleanup(driver, kb_id)
        driver.close()


def test_legal_reference_frequency_counts_distinct_documents():
    """frequency 按 distinct 文档重算，重复入库和同文档多次引用都不增加。"""
    suffix = uuid.uuid4().hex[:10]
    domain = f"test_legal_freq_{suffix}"
    kb_id = f"kb_legal_freq_{suffix}"
    doc_a = f"doc_legal_a_{suffix}"
    doc_b = f"doc_legal_b_{suffix}"
    ref_name = f"Test Standard {suffix}"
    ref_code = f"GB {suffix}"

    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    builder = GraphBuilder()
    try:
        _cleanup(driver, kb_id)
        paragraphs_a = [
            _title(f"ta_{suffix}", ["1"], f"Chapter A {suffix}"),
            _prose(f"pa_{suffix}", ["1"], f"body A {suffix}", [_legal_ref(ref_name, f"pa_{suffix}", ref_code)]),
        ]
        paragraphs_b = [
            _title(f"tb_{suffix}", ["1"], f"Chapter B {suffix}"),
            _prose(f"pb_{suffix}", ["1"], f"body B {suffix}", [_legal_ref(ref_name, f"pb_{suffix}", ref_code)]),
        ]

        _build(builder, kb_id=kb_id, doc_id=doc_a, paragraphs=paragraphs_a, domain=domain)
        _build(builder, kb_id=kb_id, doc_id=doc_b, paragraphs=paragraphs_b, domain=domain)
        assert _legal_frequency(driver, ref_name) == 2
        assert _legal_document_ids(driver, ref_name) == {doc_a, doc_b}

        _build(builder, kb_id=kb_id, doc_id=doc_a, paragraphs=paragraphs_a, domain=domain)
        assert _legal_frequency(driver, ref_name) == 2

        paragraphs_a_twice = [
            _title(f"ta_{suffix}", ["1"], f"Chapter A {suffix}"),
            _prose(
                f"pa1_{suffix}",
                ["1"],
                f"body A1 {suffix}",
                [_legal_ref(ref_name, f"pa1_{suffix}", ref_code)],
            ),
            _prose(
                f"pa2_{suffix}",
                ["1"],
                f"body A2 {suffix}",
                [_legal_ref(ref_name, f"pa2_{suffix}", ref_code)],
            ),
        ]
        _build(builder, kb_id=kb_id, doc_id=doc_a, paragraphs=paragraphs_a_twice, domain=domain)
        assert _legal_frequency(driver, ref_name) == 2

        builder.delete_document_graph(doc_b)
        assert _legal_frequency(driver, ref_name) == 1
        assert _legal_document_ids(driver, ref_name) == {doc_a}

        builder.delete_document_graph(doc_a)
        assert _legal_frequency(driver, ref_name) == 0
        assert _legal_document_ids(driver, ref_name) == set()
    finally:
        builder.close()
        _cleanup(driver, kb_id)
        driver.close()


def test_delete_document_graph_cleans_document_and_recomputes_outline():
    """删除文档后清理派生图、重算 outline，并对不存在文档保持 no-op。"""
    suffix = uuid.uuid4().hex[:10]
    domain = f"test_delete_{suffix}"
    kb_id = f"kb_delete_{suffix}"
    doc_a = f"doc_delete_a_{suffix}"
    doc_b = f"doc_delete_b_{suffix}"
    common_title = f"Common {suffix}"
    unique_b_title = f"Unique B {suffix}"
    unique_b_text = f"body B {suffix}"
    outline_id = f"OUTLINE_{domain}_{REPORT_TYPE}"

    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    builder = GraphBuilder()
    try:
        _cleanup(driver, kb_id)
        _build(
            builder,
            kb_id=kb_id,
            doc_id=doc_a,
            paragraphs=[
                _title(f"ta_{suffix}", ["1"], common_title),
                _prose(f"pa_{suffix}", ["1"], f"body A {suffix}"),
            ],
            domain=domain,
            document_key=f"key-a-{suffix}",
        )
        _build(
            builder,
            kb_id=kb_id,
            doc_id=doc_b,
            paragraphs=[
                _title(f"tb_{suffix}", ["1"], unique_b_title),
                _prose(f"pb_{suffix}", ["1"], unique_b_text),
            ],
            domain=domain,
            document_key=f"key-b-{suffix}",
        )

        common_chapter_id = _chapter_id(driver, doc_a, common_title)
        unique_b_chapter_id = _chapter_id(driver, doc_b, unique_b_title)
        unique_b_template_id = _template_id_by_text(driver, doc_b, unique_b_text)
        assert common_chapter_id and unique_b_chapter_id and unique_b_template_id
        assert _outline_source_count(driver, outline_id) == 2

        builder.delete_document_graph(doc_b)

        assert not _node_exists(driver, "Document", doc_b)
        assert not _node_exists(driver, "ChapterTemplate", unique_b_chapter_id)
        assert not _node_exists(driver, "ParagraphTemplate", unique_b_template_id)
        assert _outline_source_count(driver, outline_id) == 1
        assert _chapter_frequency(driver, common_chapter_id) == 1.0
        assert _node_exists(driver, "DomainOutline", outline_id)

        missing = builder.delete_document_graph(doc_b)
        assert missing.get("skipped") is True
    finally:
        builder.close()
        _cleanup(driver, kb_id)
        driver.close()


def test_reingest_with_new_attribution_removes_old_outline_and_keeps_shared_template():
    """换 kb/归属重入库清理旧章节，旧 outline 仍由其他文档维持，共享模板不误删。"""
    suffix = uuid.uuid4().hex[:10]
    domain = f"test_attr_{suffix}"
    kb_a = f"kb_attr_a_{suffix}"
    kb_b = f"kb_attr_b_{suffix}"
    doc_a = f"doc_attr_a_{suffix}"
    doc_b = f"doc_attr_b_{suffix}"
    project = f"Project {suffix}"
    chapter_title = f"Chapter {suffix}"
    shared_text = f"shared attr body {suffix}"
    new_text = f"new attr body {suffix}"

    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    builder = GraphBuilder()
    try:
        _cleanup(driver, kb_a, kb_b)
        _build(
            builder,
            kb_id=kb_a,
            doc_id=doc_a,
            paragraphs=[
                _title(f"ta_{suffix}", ["1"], chapter_title),
                _prose(f"pa_{suffix}", ["1"], shared_text),
            ],
            domain=domain,
            project_name=project,
        )
        _build(
            builder,
            kb_id=kb_a,
            doc_id=doc_b,
            paragraphs=[
                _title(f"tb_{suffix}", ["1"], f"Chapter B {suffix}"),
                _prose(f"pb_{suffix}", ["1"], shared_text),
            ],
            domain=domain,
            project_name=project,
        )

        old_outline_ids = _outline_ids(driver, domain)
        assert len(old_outline_ids) == 1
        old_outline_id = old_outline_ids[0]
        old_chapter_id = _chapter_id(driver, doc_a, chapter_title)
        shared_template_id = _template_id_by_text(driver, doc_a, shared_text)
        assert old_chapter_id and shared_template_id

        _build(
            builder,
            kb_id=kb_b,
            doc_id=doc_a,
            paragraphs=[
                _title(f"ta_{suffix}", ["1"], chapter_title),
                _prose(f"pa_{suffix}", ["1"], new_text),
            ],
            domain=domain,
            project_name=project,
        )

        new_outline_ids = _outline_ids(driver, domain)
        assert old_outline_id in new_outline_ids
        assert len(new_outline_ids) == 2
        new_outline_id = next(item for item in new_outline_ids if item != old_outline_id)

        assert not _node_exists(driver, "ChapterTemplate", old_chapter_id)
        new_chapter_id = _chapter_id(driver, doc_a, chapter_title)
        assert new_chapter_id and new_chapter_id != old_chapter_id
        assert _node_exists(driver, "ParagraphTemplate", shared_template_id)
        assert _outline_source_count(driver, old_outline_id) == 1
        assert _outline_source_count(driver, new_outline_id) == 1

        with driver.session() as session:
            shared_sources = session.run(
                """
                MATCH (:Document {id: $doc})-[:HAS_SECTION]->(:Section)-[:COMPOSED_OF]->
                      (pt:ParagraphTemplate {id: $template})
                RETURN count(*) AS n
                """,
                doc=doc_b,
                template=shared_template_id,
            ).single()["n"]
            document_kb = session.run("MATCH (d:Document {id: $doc}) RETURN d.kb_id AS kb_id", doc=doc_a).single()[
                "kb_id"
            ]
        assert shared_sources == 1
        assert document_kb == kb_b
    finally:
        builder.close()
        _cleanup(driver, kb_a, kb_b)
        driver.close()


def test_delete_document_graph_keeps_std_role_without_realized_template():
    """删除语料文档时，std 章节上的角色不受语料角色清理影响。"""
    suffix = uuid.uuid4().hex[:10]
    domain = f"test_std_role_{suffix}"
    kb_id = f"kb_std_role_{suffix}"
    doc_id = f"doc_std_role_{suffix}"
    chapter_title = f"Chapter {suffix}"
    std_chapter_id = f"CH_{domain}_{REPORT_TYPE}_std_1"
    std_role_id = f"ROLE_std_{suffix}"

    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    builder = GraphBuilder()
    try:
        _cleanup(driver, kb_id)
        _build(
            builder,
            kb_id=kb_id,
            doc_id=doc_id,
            paragraphs=[
                _title(f"t_{suffix}", ["1"], chapter_title),
                _prose(f"p_{suffix}", ["1"], f"body {suffix}"),
            ],
            domain=domain,
        )
        outline_ids = _outline_ids(driver, domain)
        assert len(outline_ids) == 1
        outline_id = outline_ids[0]

        with driver.session() as session:
            session.run(
                """
                MATCH (dol:DomainOutline {id: $outline_id})
                MERGE (std:ChapterTemplate {id: $std_id})
                SET std.domain = $domain, std.report_type = $rt, std.title = 'Std Chapter',
                    std.canonical_chapter_key = 'Std Chapter', std.level = 1,
                    std.`order` = 99, std.kb_id = $kb_id, std.attribution = ''
                MERGE (dol)-[:HAS_CHAPTER]->(std)
                MERGE (role:ParagraphRole {id: $role_id})
                SET role.role = 'Std Role', role.kb_id = $kb_id, role.attribution = ''
                MERGE (std)-[:REQUIRES_PARAGRAPH_ROLE]->(role)
                """,
                outline_id=outline_id,
                std_id=std_chapter_id,
                domain=domain,
                rt=REPORT_TYPE,
                kb_id=kb_id,
                role_id=std_role_id,
            )

        result = builder.delete_document_graph(doc_id)
        assert result["skipped"] is False
        assert _node_exists(driver, "ParagraphRole", std_role_id)
    finally:
        builder.close()
        _cleanup(driver, kb_id)
        driver.close()


def test_delete_document_graph_keeps_std_when_doc_lacks_domain_props():
    """旧版文档节点缺 domain/report_type 属性时，std 前缀从章节 id 收集，std 不被误删。"""
    suffix = uuid.uuid4().hex[:10]
    kb_id = f"kb_legacy_doc_{suffix}"
    doc_id = f"doc_legacy_{suffix}"
    std_chapter_id = f"CH_general_eia_report_std_{suffix}"
    corpus_chapter_id = f"CH_general_eia_report_1_{suffix}"

    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    builder = GraphBuilder()
    try:
        _cleanup(driver, kb_id)
        with driver.session() as session:
            # 模拟旧版管线创建的文档节点：没有 domain_code / report_type_code 属性
            session.run(
                """
                CREATE (d:Document {id: $doc_id})
                SET d.kb_id = $kb_id, d.title = 'legacy doc'
                MERGE (std:ChapterTemplate {id: $std_id})
                SET std.kb_id = $kb_id, std.attribution = ''
                MERGE (corpus:ChapterTemplate {id: $corpus_id})
                SET corpus.kb_id = $kb_id, corpus.attribution = ''
                MERGE (d)-[:CONTAINS_CHAPTER]->(std)
                MERGE (d)-[:CONTAINS_CHAPTER]->(corpus)
                """,
                doc_id=doc_id,
                kb_id=kb_id,
                std_id=std_chapter_id,
                corpus_id=corpus_chapter_id,
            )

        result = builder.delete_document_graph(doc_id)
        assert result["skipped"] is False
        assert _node_exists(driver, "ChapterTemplate", std_chapter_id)
        assert not _node_exists(driver, "ChapterTemplate", corpus_chapter_id)
    finally:
        builder.close()
        _cleanup(driver, kb_id)
        driver.close()
