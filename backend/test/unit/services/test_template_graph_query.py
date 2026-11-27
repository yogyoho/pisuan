import uuid

import pytest
from neo4j import GraphDatabase

from pisuan.services.graph_query_service import GraphQueryService

NEO4J_URI = "bolt://graph:7687"
NEO4J_AUTH = ("neo4j", "0123456789")
REPORT_TYPE = "eia_report"


def _cleanup(driver, kb_id: str) -> None:
    with driver.session() as session:
        session.run("MATCH (n) WHERE n.kb_id = $kb_id DETACH DELETE n", kb_id=kb_id)


def _seed_graph(driver, *, domain: str, kb_id: str, attribution: str) -> dict[str, str]:
    std_prefix = f"CH_{domain}_{REPORT_TYPE}_std_"
    ids = {
        "std_prefix": std_prefix,
        "std_id": f"{std_prefix}1",
        "std_child_id": f"{std_prefix}1_1",
        "std_outline_id": f"OUTLINE_{domain}_{REPORT_TYPE}",
        "corpus_id": f"CH_{domain}_{REPORT_TYPE}_1_corpus",
        "corpus_child_id": f"CH_{domain}_{REPORT_TYPE}_2_corpus",
        "corpus_outline_id": f"OUTLINE_{domain}_{REPORT_TYPE}_{attribution}",
        "role_id": f"ROLE_{domain}_{REPORT_TYPE}_1",
        "template_id": f"TPL_{domain}_{REPORT_TYPE}_1",
        "slot_id": f"SLOT_{domain}_{REPORT_TYPE}_1",
        "entity_id": f"ENTITY_{domain}_{REPORT_TYPE}_1",
        "ref_id": f"LEGAL_{domain}_{REPORT_TYPE}_1",
        "doc_id": f"doc_{domain}_{REPORT_TYPE}_1",
    }
    with driver.session() as session:
        session.run(
            """
            MERGE (std:ChapterTemplate {id: $std_id})
            SET std.domain = $domain, std.report_type = $rt, std.title = 'Std Chapter',
                std.canonical_chapter_key = 'Std Chapter', std.level = 1, std.`order` = 1,
                std.chapter_no = '1', std.frequency = 1.0, std.rigidity = 'rigid',
                std.kb_id = $kb_id, std.attribution = ''
            MERGE (std_child:ChapterTemplate {id: $std_child_id})
            SET std_child.domain = $domain, std_child.report_type = $rt,
                std_child.title = 'Std Child', std_child.canonical_chapter_key = 'Std Child',
                std_child.level = 2, std_child.`order` = 1, std_child.chapter_no = '1.1',
                std_child.frequency = 1.0, std_child.rigidity = 'rigid',
                std_child.kb_id = $kb_id, std_child.attribution = ''
            MERGE (std)-[:HAS_CHILD]->(std_child)
            MERGE (std_outline:DomainOutline {id: $std_outline_id})
            SET std_outline.domain = $domain, std_outline.report_type = $rt,
                std_outline.source_count = 1, std_outline.kb_id = $kb_id,
                std_outline.attribution = ''
            MERGE (std_outline)-[:HAS_CHAPTER]->(std)
            MERGE (std_outline)-[:HAS_CHAPTER]->(std_child)

            MERGE (corpus:ChapterTemplate {id: $corpus_id})
            SET corpus.domain = $domain, corpus.report_type = $rt,
                corpus.title = 'Corpus Chapter', corpus.canonical_chapter_key = 'Corpus Chapter',
                corpus.level = 1, corpus.`order` = 2, corpus.chapter_no = '2',
                corpus.frequency = 0.5, corpus.rigidity = 'flexible',
                corpus.kb_id = $kb_id, corpus.attribution = $attribution,
                corpus.purpose = 'purpose', corpus.key_points = '["a","b"]',
                corpus.content_contract = '{"key_elements":["a"]}'
            MERGE (corpus_child:ChapterTemplate {id: $corpus_child_id})
            SET corpus_child.domain = $domain, corpus_child.report_type = $rt,
                corpus_child.title = 'Corpus Child',
                corpus_child.canonical_chapter_key = 'Corpus Child',
                corpus_child.level = 2, corpus_child.`order` = 1,
                corpus_child.chapter_no = '2.1', corpus_child.frequency = 0.5,
                corpus_child.rigidity = 'flexible', corpus_child.kb_id = $kb_id,
                corpus_child.attribution = $attribution
            MERGE (corpus)-[:HAS_CHILD]->(corpus_child)
            MERGE (corpus_outline:DomainOutline {id: $corpus_outline_id})
            SET corpus_outline.domain = $domain, corpus_outline.report_type = $rt,
                corpus_outline.source_count = 1, corpus_outline.kb_id = $kb_id,
                corpus_outline.attribution = $attribution
            MERGE (corpus_outline)-[:HAS_CHAPTER]->(corpus)
            MERGE (corpus_outline)-[:HAS_CHAPTER]->(corpus_child)

            MERGE (role:ParagraphRole {id: $role_id})
            SET role.role = 'Role 1', role.`order` = 1, role.required_slots = '["x"]',
                role.kb_id = $kb_id, role.attribution = $attribution
            MERGE (corpus)-[:REQUIRES_PARAGRAPH_ROLE]->(role)

            MERGE (template:ParagraphTemplate {id: $template_id})
            SET template.text_pattern = 'Template text', template.classify_type = 'prose',
                template.source_only = false, template.kb_id = $kb_id,
                template.attribution = $attribution
            MERGE (role)-[:REALIZED_BY]->(template)

            MERGE (slot:Slot {id: $slot_id})
            SET slot.name = 'x', slot.type = 'number', slot.kb_id = $kb_id
            MERGE (template)-[:HAS_SLOT]->(slot)

            MERGE (entity:EntitySchema {id: $entity_id})
            SET entity.name = 'Entity 1', entity.entity_key = 'entity_1', entity.kb_id = $kb_id
            MERGE (slot)-[:CONSTRAINS]->(entity)

            MERGE (ref:LegalReference {id: $ref_id})
            SET ref.name = 'Ref 1', ref.code = 'GB 1', ref.type = 'technical_standard',
                ref.frequency = 1, ref.kb_id = $kb_id
            MERGE (template)-[:CITES]->(ref)

            MERGE (doc:Document {id: $doc_id})
            SET doc.title = 'Doc 1', doc.kb_id = $kb_id, doc.attribution = $attribution,
                doc.document_key = $document_key
            MERGE (doc)-[:CONTAINS_CHAPTER]->(corpus)
            MERGE (doc)-[:CONTRIBUTES_TO]->(corpus_outline)
            """,
            domain=domain,
            rt=REPORT_TYPE,
            kb_id=kb_id,
            attribution=attribution,
            document_key=f"doc-key-{domain}",
            **ids,
        )
    return ids


@pytest.fixture
def seeded_graph():
    suffix = uuid.uuid4().hex[:10]
    domain = f"test_template_graph_{suffix}"
    kb_id = f"kb_template_graph_{suffix}"
    attribution = f"attr_{suffix}"
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    _cleanup(driver, kb_id)
    ids = _seed_graph(driver, domain=domain, kb_id=kb_id, attribution=attribution)
    try:
        yield {"domain": domain, "kb_id": kb_id, "attribution": attribution, "ids": ids}
    finally:
        _cleanup(driver, kb_id)
        driver.close()


@pytest.mark.asyncio
async def test_template_graph_std_scope_returns_only_std_chapters(seeded_graph):
    service = GraphQueryService()
    try:
        graph = await service.get_template_graph(seeded_graph["domain"], REPORT_TYPE, scope="std")
        chapter_ids = [node["id"] for node in graph["nodes"] if node["type"] == "ChapterTemplate"]
        assert set(chapter_ids) == {
            seeded_graph["ids"]["std_id"],
            seeded_graph["ids"]["std_child_id"],
        }
        assert all(node_id.startswith(seeded_graph["ids"]["std_prefix"]) for node_id in chapter_ids)
        assert graph["stats"]["roles"] == 0
        assert graph["stats"]["templates"] == 0
        assert graph["stats"]["documents"] == 0
        assert graph["truncated"] is False
        assert "HAS_CHILD" in {edge["type"] for edge in graph["edges"]}
        outlines = [node for node in graph["nodes"] if node["type"] == "DomainOutline"]
        assert outlines and outlines[0]["properties"]["is_std"] is True
    finally:
        service.close()


@pytest.mark.asyncio
async def test_template_graph_corpus_scope_excludes_std_and_expands_details(seeded_graph):
    service = GraphQueryService()
    try:
        graph = await service.get_template_graph(
            seeded_graph["domain"],
            REPORT_TYPE,
            scope="corpus",
            attribution=seeded_graph["attribution"],
        )
        chapter_ids = [node["id"] for node in graph["nodes"] if node["type"] == "ChapterTemplate"]
        assert chapter_ids
        assert all(not node_id.startswith(seeded_graph["ids"]["std_prefix"]) for node_id in chapter_ids)
        types = {node["type"] for node in graph["nodes"]}
        assert {
            "DomainOutline",
            "ChapterTemplate",
            "ParagraphRole",
            "ParagraphTemplate",
            "Slot",
            "EntitySchema",
            "LegalReference",
            "Document",
        } <= types
        edge_types = {edge["type"] for edge in graph["edges"]}
        assert {
            "HAS_CHAPTER",
            "HAS_CHILD",
            "REQUIRES_PARAGRAPH_ROLE",
            "REALIZED_BY",
            "HAS_SLOT",
            "CONSTRAINS",
            "CITES",
            "CONTAINS_CHAPTER",
        } <= edge_types
        assert graph["stats"] == {
            "chapters": 2,
            "roles": 1,
            "templates": 1,
            "slots": 1,
            "entities": 1,
            "legal_references": 1,
            "documents": 1,
            "total_nodes": 9,
            "total_edges": 9,
        }
        assert graph["truncated"] is False
        outlines = [node for node in graph["nodes"] if node["type"] == "DomainOutline"]
        assert outlines and outlines[0]["properties"]["is_std"] is False

        by_kb = await service.get_template_graph(
            seeded_graph["domain"],
            REPORT_TYPE,
            scope="corpus",
            kb_id=seeded_graph["kb_id"],
        )
        assert {node["id"] for node in by_kb["nodes"] if node["type"] == "ChapterTemplate"} == set(chapter_ids)
    finally:
        service.close()


@pytest.mark.asyncio
async def test_template_graph_combines_attribution_and_kb_filter(seeded_graph):
    other_kb_id = f"{seeded_graph['kb_id']}_other"
    other_chapter_id = f"CH_{seeded_graph['domain']}_{REPORT_TYPE}_other_kb"
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        with driver.session() as session:
            session.run(
                """
                MERGE (ch:ChapterTemplate {id: $id})
                SET ch.domain = $domain, ch.report_type = $rt, ch.title = 'Other KB',
                    ch.canonical_chapter_key = 'Other KB', ch.level = 1, ch.`order` = 3,
                    ch.kb_id = $other_kb_id, ch.attribution = $attribution
                """,
                id=other_chapter_id,
                domain=seeded_graph["domain"],
                rt=REPORT_TYPE,
                other_kb_id=other_kb_id,
                attribution=seeded_graph["attribution"],
            )

        service = GraphQueryService()
        try:
            graph = await service.get_template_graph(
                seeded_graph["domain"],
                REPORT_TYPE,
                scope="corpus",
                attribution=seeded_graph["attribution"],
                kb_id=seeded_graph["kb_id"],
            )
            chapter_ids = {node["id"] for node in graph["nodes"] if node["type"] == "ChapterTemplate"}
            assert seeded_graph["ids"]["corpus_id"] in chapter_ids
            assert other_chapter_id not in chapter_ids
        finally:
            service.close()
    finally:
        with driver.session() as session:
            session.run("MATCH (n) WHERE n.kb_id = $kb_id DETACH DELETE n", kb_id=other_kb_id)
        driver.close()


@pytest.mark.asyncio
async def test_template_graph_all_scope_includes_std_and_corpus(seeded_graph):
    service = GraphQueryService()
    try:
        graph = await service.get_template_graph(seeded_graph["domain"], REPORT_TYPE, scope="all")
        chapter_ids = {node["id"] for node in graph["nodes"] if node["type"] == "ChapterTemplate"}
        assert seeded_graph["ids"]["std_id"] in chapter_ids
        assert seeded_graph["ids"]["corpus_id"] in chapter_ids
        assert graph["truncated"] is False
    finally:
        service.close()


@pytest.mark.asyncio
async def test_template_graph_max_nodes_truncates(seeded_graph):
    service = GraphQueryService()
    try:
        graph = await service.get_template_graph(seeded_graph["domain"], REPORT_TYPE, scope="corpus", max_nodes=3)
        assert graph["truncated"] is True
        assert len(graph["nodes"]) <= 3
    finally:
        service.close()


@pytest.mark.asyncio
async def test_template_graph_rejects_unknown_scope(seeded_graph):
    service = GraphQueryService()
    try:
        with pytest.raises(ValueError, match="scope"):
            await service.get_template_graph(seeded_graph["domain"], REPORT_TYPE, scope="unknown")
    finally:
        service.close()


@pytest.mark.asyncio
async def test_template_graph_available_scopes_reports_corpus_attribution(seeded_graph):
    service = GraphQueryService()
    try:
        graph = await service.get_template_graph(seeded_graph["domain"], REPORT_TYPE, scope="corpus")
        assert any(
            row["attribution"] == seeded_graph["attribution"]
            and row["kb_id"] == seeded_graph["kb_id"]
            and row["chapters"] == 2
            for row in graph["available_scopes"]
        )
    finally:
        service.close()
