"""章节提取的提示词契约：schema 行 = 数据类型 + 单位。

[pisuan-custom] bug 修复的回归测试：原实现算了 unit 却没用，schema 行写成 "{dt}{dt}"
（数据类型重复两遍，如「数值数值」），模型看到的变量定义是坏的。
"""

import pytest

import pisuan.modules.domain_factory.services.domain_factory_service as service_module
from pisuan.modules.domain_factory.services.domain_factory_service import DomainFactoryService

pytestmark = pytest.mark.unit

PARA = {
    "chapter_path": "3.2 矿井涌水量预测",
    "classify_type": "prose",
    "content": "矿井正常涌水量为 3200 m³/d，最大涌水量为 8000 m³/d。",
}


class _FakeResponse:
    def __init__(self, content):
        self.content = content


class _FakeAdapter:
    def __init__(self):
        self.prompts = []

    async def call(self, prompt):
        self.prompts.append(prompt)
        return _FakeResponse("{}")


@pytest.fixture
def service(monkeypatch):
    """构造服务并打掉 extract_by_chapter 的全部外部依赖，只留提示词构建的真实逻辑。"""
    instance = DomainFactoryService()
    monkeypatch.setattr(instance, "_group_by_chapter", lambda paragraphs: {"3.2 矿井涌水量预测": paragraphs})
    monkeypatch.setattr(
        instance,
        "_get_local_schema",
        lambda chapter_path, domain_code, report_type_code: {
            "涌水量": {"data_type": "数值", "unit": "m³/d"},
            "评价结论": {"data_type": "文本"},
        },
    )
    return instance


async def test_schema_lines_use_data_type_and_unit(service, monkeypatch):
    """提示词里的变量定义 = 数据类型 + 单位；文本类型没有单位时不追加内容。"""
    adapter = _FakeAdapter()

    async def fake_options(db=None):
        return {"default_model": "fake-model"}

    monkeypatch.setattr("pisuan.modules.models.chat.select_model", lambda **kwargs: adapter)
    monkeypatch.setattr(service_module, "system_options", type("O", (), {"get": staticmethod(fake_options)}))

    results = await service.extract_by_chapter([PARA], "general", "eia_report")

    assert results == {}
    prompt = adapter.prompts[0]
    assert '"涌水量": "数值 (m³/d)"' in prompt
    assert '"评价结论": "文本"' in prompt
    # 修复前是 "{dt}{dt}"：数据类型重复两遍
    assert "数值数值" not in prompt
    assert "文本文本" not in prompt


async def test_units_are_taken_from_the_chapter_schema_not_hardcoded(service, monkeypatch):
    """不同章节的变量各有各的单位：第二个章节的 prompt 用它自己的单位。"""
    adapter = _FakeAdapter()

    async def fake_options(db=None):
        return {"default_model": "fake-model"}

    monkeypatch.setattr("pisuan.modules.models.chat.select_model", lambda **kwargs: adapter)
    monkeypatch.setattr(service_module, "system_options", type("O", (), {"get": staticmethod(fake_options)}))

    def fake_schema(chapter_path, domain_code, report_type_code):
        return {"沉陷深度": {"data_type": "数值", "unit": "mm"}}

    monkeypatch.setattr(service, "_get_local_schema", fake_schema)
    other = {**PARA, "chapter_path": "4.1 地表沉陷预测"}

    await service.extract_by_chapter([other], "general", "eia_report")

    assert '"沉陷深度": "数值 (mm)"' in adapter.prompts[0]
