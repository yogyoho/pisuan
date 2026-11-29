# spec-W1 分类器收敛/双产物/词表单测；依赖 pisuan 服务模块，宿主缺依赖不可 import——验证走容器道：MSYS_NO_PATHCONV=1 docker run --rm -v "C:\workspace\pisuan\backend:/app:ro" pisuan-api:0.7.3 pytest /app/test/unit/test_w1_prose_pipeline.py --noconftest -q
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "package"))

from pisuan.services.domain_factory_service import DomainFactoryService


def make_svc() -> DomainFactoryService:
    return DomainFactoryService.__new__(DomainFactoryService)


class TestClassifyConvergence:
    def test_heading_route(self):
        svc = make_svc()
        paras = [{"id": "p1", "content": "施工期环境影响", "is_title": True}]
        out = svc.classify_paragraphs(paras)
        assert out[0]["classify_type"] == "heading"

    def test_table_route_keeps_subtype(self):
        svc = make_svc()
        paras = [{"id": "p1", "content": "| 污染物 | 浓度 |\n|---|---|\n| SS | 50 |", "is_table": True}]
        out = svc.classify_paragraphs(paras)
        assert out[0]["classify_type"] == "table"
        assert out[0]["classify_tags"]  # 子类型标签仍在

    def test_figure_formula_legal_routes(self):
        svc = make_svc()
        paras = [
            {"id": "f1", "content": "![图4-1](media/fig41.png)"},
            {"id": "f2", "content": "L = 3.5 × K × Q / (C - C0) = 100"},
            {"id": "f3", "content": "依据《中华人民共和国水污染防治法》相关规定"},
        ]
        out = svc.classify_paragraphs(paras)
        assert out[0]["classify_type"] == "figure"
        assert out[1]["classify_type"] == "formula"
        assert out[2]["classify_type"] == "legal_reference"

    def test_hydro_prose_with_middle_dot_is_not_formula(self):
        """水化学类型 Cl·SO4-Na 与行内 K=/PH= 不能把长段散文误判为公式。"""
        svc = make_svc()
        content = (
            "马莲台煤矿据钻孔抽水试验，静止水位+9.62～19.05m，水位最大降深25.53～72.36m，"
            "涌水量0.74～6.16L/s，标准单位涌水量0.0095～0.3033L/S·m，属中等富水性含水层。"
            "平均渗透系数Kcp=0.6262m/d。据水质化验成果，水化学类型为Cl·SO4-Na型水，PH=7.8。"
        )
        out = svc.classify_paragraphs([{"id": "p1", "content": content}])
        assert out[0]["classify_type"] == "prose"

    def test_prose_fallback_param_tags(self):
        svc = make_svc()
        # 注：_UNIT_RE 单位分支为 m3/[dha]（ASCII），不含上标 m³/h，故 fixture 用 m3/h 真实触发 measurable
        paras = [{"id": "p1", "content": "矿井正常涌水量为 300 m3/h，采用集中排水方式。"}]
        out = svc.classify_paragraphs(paras)
        assert out[0]["classify_type"] == "prose"
        assert "measurable" in out[0]["classify_tags"]

    def test_prose_fallback_descriptive_tag(self):
        svc = make_svc()
        # 已验证（容器内实测真实常量）：has_unit=False、不命中 _SLOT_PATTERNS
        paras = [{"id": "p1", "content": "矿区范围内共有废弃井筒 12 处，均已完成封闭。"}]
        out = svc.classify_paragraphs(paras)
        assert out[0]["classify_type"] == "prose"
        # spec-W1 放宽语义：descriptive = 有数值且无单位无槽名（旧 verb 路由信号随双轨废弃）
        assert out[0]["classify_tags"] == ["descriptive"]

    def test_prose_fallback_plain_no_tags(self):
        svc = make_svc()
        paras = [{"id": "p1", "content": "该区域历史上曾发生多次洪水事件，对矿山生产构成威胁。"}]
        out = svc.classify_paragraphs(paras)
        assert out[0]["classify_type"] == "prose"
        assert out[0]["classify_tags"] == []

    def test_narrative_subtype_machinery_extinct(self):
        svc = make_svc()
        assert not hasattr(svc, "_match_narrative_subtype")
        # 行为墓碑：旧叙述子类型（"综上所述"→conclusion 等）不再作为类型/标签产出
        paras = [{"id": "p1", "content": "综上所述，矿区范围内共有 3 处废弃井筒需治理。"}]
        out = svc.classify_paragraphs(paras)
        assert out[0]["classify_type"] == "prose"
        assert not ({"conclusion", "methodology", "summary", "background"} & set(out[0]["classify_tags"]))

    def test_preclassified_skip(self):
        svc = make_svc()
        paras = [{"id": "p1", "content": "任意", "classify_type": "table", "classify_tags": ["x"]}]
        out = svc.classify_paragraphs(paras)
        assert out[0]["classify_type"] == "table"
        # 现行为：跳过分支将 classify_tags 重置为空列表（不保留入参 tags）
        assert out[0]["classify_tags"] == []

    def test_prose_types_triple(self):
        assert DomainFactoryService._PROSE_TYPES == ("prose", "parameter", "narrative")
        assert DomainFactoryService.VALID_SLOT_TYPES == ("parameter", "enum", "descriptive", "reference")


class TestDualProductAndVocab:
    def test_prompt_v2_contains_vocab_and_summary_fields(self):
        svc = make_svc()
        prompt = svc._build_text_generalize_prompt("测试文本内容超过二十个字符了吧", "", "1.2", "煤矿")
        assert "parameter|enum|descriptive|reference" in prompt
        assert '"summary"' in prompt
        assert '"key_points"' in prompt

    def test_yaml_template_matches_code_default(self):
        """文件默认模板必须与 _PROMPT_DEFAULTS 同源，避免运行期读 YAML 时退回旧协议。"""
        svc = make_svc()
        assert svc._load_prompts_from_file()["template"] == svc._PROMPT_DEFAULTS["template"].strip()
        assert '"generalized"' in svc._load_prompts_from_file()["template"]
        assert '"template": "泛化后的模板文本"' not in svc._load_prompts_from_file()["template"]

    def test_normalize_coerces_invalid_type_and_counts(self):
        svc = make_svc()
        resp = {
            "generalized": "涌水量为 {{涌水量}}",
            "slots": [
                {"name": "涌水量", "type": "数值", "value": "300"},   # 非法 → 强转+计数
                {"name": "方式", "value": "集中排水"},                  # 缺 type → 补 parameter 不计数
                {"name": "口径", "type": "enum", "value": "x"},        # 合法保留
            ],
        }
        out = svc._normalize_template_response(resp)
        types = [s["type"] for s in out["slots"]]
        assert types == ["parameter", "parameter", "enum"]
        assert out["metadata"]["slot_type_coerced"] == 1

    def test_normalize_merges_incoming_metadata(self):
        """setdefault 合并语义：resp 自带 metadata 的键保留，仅叠加 slot_type_coerced（不被覆盖）"""
        svc = make_svc()
        resp = {
            "generalized": "涌水量为 {{涌水量}}",
            "metadata": {"chapter": "1"},
            "slots": [{"name": "涌水量", "type": "数值", "value": "300"}],
        }
        out = svc._normalize_template_response(resp)
        assert out["metadata"]["chapter"] == "1"
        assert out["metadata"]["slot_type_coerced"] == 1

    def test_normalize_defaults_dual_product_fields(self):
        svc = make_svc()
        out = svc._normalize_template_response({"generalized": "x", "slots": []})
        assert out["summary"] == ""
        assert out["key_points"] == []

    def test_prose_coverage_denominator(self):
        paras = [
            {"classify_type": "prose", "template": {"generalized": "x"}},
            {"classify_type": "prose"},                                    # 无模板
            {"classify_type": "parameter", "template": {"generalized": "y"}},  # legacy 计入
            {"classify_type": "narrative"},                                # legacy 计入分母
            {"classify_type": "heading"},
            {"classify_type": "table", "template": {"generalized": "z"}},  # 结构类不计
        ]
        generalized, total = DomainFactoryService.compute_prose_coverage(paras)
        # 任务书原文误写 (2, 3)：按其自身口径（分母=prose/parameter/narrative 三值段落，
        # 与 _PROSE_TYPES 及上方四行注释一致）应为 (2, 4)，实测亦为 (2, 4)
        assert (generalized, total) == (2, 4)

    def test_prose_coverage_legacy_string_template(self):
        """legacy 字符串模板（非 dict）被 isinstance dict 守护排除：计入分母、不计入分子"""
        paras = [
            {"classify_type": "prose", "template": "旧版字符串模板"},
            {"classify_type": "prose", "template": {"generalized": "x"}},
        ]
        generalized, total = DomainFactoryService.compute_prose_coverage(paras)
        assert (generalized, total) == (1, 2)


class FakeStructuredRunnable:
    def __init__(self, data, err=None):
        self.data, self.err = data, err

    async def ainvoke(self, prompt):
        if self.err:
            raise self.err
        return self.data


class FakeLCModel:
    def __init__(self, data=None, err=None):
        self.data, self.err = data, err
        self.bind_calls = 0

    def with_structured_output(self, schema):
        self.bind_calls += 1
        return FakeStructuredRunnable(self.data, self.err)


class FakeAdapter:
    def __init__(self, lc):
        self.model, self.model_name = lc, "fake-model"


class TestStructuredChannel:
    def setup_method(self):
        # _structured_support 是进程级 ClassVar 缓存，跨用例清零避免用例顺序耦合
        DomainFactoryService._structured_support.clear()

    def _make_svc(self, monkeypatch, lc):
        import pisuan.models.chat as chat_mod
        svc = make_svc()
        monkeypatch.setattr(chat_mod, "select_model", lambda **kw: FakeAdapter(lc))
        # 裸容器无 Redis/Postgres：system_options.get() 在模型初始化 try 块内即抛
        # 'NoneType' object is not callable（pg_manager 未初始化），须一并 stub（仅测试侧）。
        # Option 是 frozen+slots dataclass，实例/类属性不可 setattr——改为替换服务模块的绑定
        import pisuan.services.domain_factory_service as svc_mod
        class _FakeSystemOptions:
            async def get(self):
                return {"default_model": "fake-model"}
        monkeypatch.setattr(svc_mod, "system_options", _FakeSystemOptions())
        # 降级通道 stub：返回合法模板 JSON
        async def fake_call(model, prompt):
            return '{"generalized": "x {{A}}", "slots": []}', {"error_type": None, "attempts": 1}
        monkeypatch.setattr(svc, "_call_llm_with_retry", fake_call)
        return svc

    def test_structured_success(self, monkeypatch):
        from pisuan.services.domain_factory_service import GeneralizedTemplate
        lc = FakeLCModel(data=GeneralizedTemplate(generalized="x {{A}}", slots=[], summary="s", key_points=["k"]))
        svc = self._make_svc(monkeypatch, lc)
        import asyncio
        resp, outcome = asyncio.run(svc._generalize_text_tracked("内容超过二十个字符了吧啊", "1.1"))
        assert outcome["status"] == "success" and outcome["channel"] == "structured"
        assert outcome["attempts"] == 1 and lc.bind_calls == 1
        assert resp["summary"] == "s" and resp["generalized"] == "x {{A}}"

    def test_structured_empty_generalized_backfill(self, monkeypatch):
        """I-1 兜底网：structured 通道成功但模型省略 generalized（model_dump 物化为空串）
        → 回填原文截断 text[:500] + \"...\"，outcome 仍为 structured 成功通道"""
        import asyncio

        from pisuan.services.domain_factory_service import GeneralizedTemplate

        lc = FakeLCModel(data=GeneralizedTemplate(generalized="", slots=[]))
        svc = self._make_svc(monkeypatch, lc)
        # >500 字符：同一断言顺带钉住 text[:500] 截断分支（Task4 审查折入 M-1）
        text = "矿井正常涌水量为 300 m3/h，采用集中排水方式，排水系统运行记录完整可查。" * 20
        assert len(text) > 500
        resp, outcome = asyncio.run(svc._generalize_text_tracked(text, "1.1"))
        assert outcome["status"] == "success" and outcome["channel"] == "structured"
        assert resp["generalized"] == text[:500] + "..."

    def test_structured_unsupported_downgrades_then_caches(self, monkeypatch):
        lc = FakeLCModel(err=RuntimeError("tools not supported"))
        svc = self._make_svc(monkeypatch, lc)
        import asyncio
        _, outcome = asyncio.run(svc._generalize_text_tracked("内容超过二十个字符了吧啊", "1.1"))
        assert outcome["channel"] == "prompt" and svc._structured_support.get("fake-model") is False
        _, outcome2 = asyncio.run(svc._generalize_text_tracked("再来一段超过二十个字符的内容啊", "1.2"))
        assert outcome2["channel"] == "prompt" and lc.bind_calls == 1  # 缓存生效，不再试探

    def test_structured_validation_error_downgrades_then_caches(self, monkeypatch):
        """provider 侧 output parser 因 Literal 词表拒绝非法 type，structured 调用在 ainvoke 内抛
        ValidationError——与 RuntimeError 同 except 捕获：降级 prompt 通道 + 缓存 False + 不计 structured"""
        import asyncio

        from pydantic import ValidationError

        from pisuan.services.domain_factory_service import GeneralizedTemplate

        try:
            GeneralizedTemplate(slots=[{"name": "a", "type": "数值"}])  # type 在 Literal 词表外 → 构造即抛
        except ValidationError as e:
            err = e
        lc = FakeLCModel(err=err)
        svc = self._make_svc(monkeypatch, lc)
        resp, outcome = asyncio.run(svc._generalize_text_tracked("内容超过二十个字符了吧啊", "1.1"))
        # ValidationError 落入同一 except → prompt 通道兜底成功，返回正常模板
        assert outcome["status"] == "success" and outcome["channel"] == "prompt"
        assert resp["generalized"] == "x {{A}}" and resp["slots"] == []
        assert svc._structured_support.get("fake-model") is False
        # 缓存生效：后续调用不再探测 structured（bind_calls 不再增加，channel 恒为 prompt）
        _, outcome2 = asyncio.run(svc._generalize_text_tracked("再来一段超过二十个字符的内容啊", "1.2"))
        assert outcome2["channel"] == "prompt" and lc.bind_calls == 1

        # 全链路计数：真实 _record_outcome 只认 channel=="structured"，降级路径全程 prompt → structured 计数不增加
        async def fake_templates():
            return {"template": None}

        monkeypatch.setattr(svc, "_load_prompt_templates", fake_templates)
        paras = [{"id": "p0", "content": "这段内容足够长可以被处理到了吧，补充更多文字"}]
        gen = asyncio.run(
            svc.generalize_paragraphs(paragraphs=paras, schema_variables=[], domain_label="煤矿", max_concurrency=1)
        )
        assert gen["stats"]["structured"] == 0 and gen["stats"]["success"] == 1

    def test_prompt_legacy_shape_falls_back_with_schema_invalid(self, monkeypatch):
        """prompt 通道返回旧协议（template + 字符串 slots）时不得记为 success，必须落 fallback。"""
        import asyncio

        lc = FakeLCModel(err=RuntimeError("unsupported"))
        svc = self._make_svc(monkeypatch, lc)
        svc._structured_support["fake-model"] = False

        async def legacy_call(model, prompt):
            return '{"template": "x {{A}}", "slots": ["A"]}', {"error_type": None, "attempts": 1}

        monkeypatch.setattr(svc, "_call_llm_with_retry", legacy_call)
        resp, outcome = asyncio.run(
            svc._generalize_text_tracked("测试内容超过二十个字符了吧啊补充更多文字", "1.1")
        )
        assert outcome["status"] == "fallback"
        assert outcome["error_type"] == "schema_invalid"
        assert outcome["attempts"] == 2
        assert resp["metadata"]["fallback"] is True
        assert resp["slots"] == [
            {"name": "数值", "type": "NumericValue", "description": "自动抽取数值", "suggested_source": "文本推断"}
        ]

    def test_record_outcome_counts_channel(self, monkeypatch):
        """集成验证 _record_outcome 的通道计数：fake tracked 返回带 channel 的 outcome"""
        import asyncio
        svc = make_svc()
        outcomes = iter(
            [
                (
                    {"generalized": "a", "slots": []},
                    {"status": "success", "error_type": None, "attempts": 1, "channel": "structured"},
                ),
                (
                    {"generalized": "b", "slots": []},
                    {"status": "success", "error_type": None, "attempts": 1, "channel": "prompt"},
                ),
            ]
        )
        async def fake_tracked(text, chapter_hint, prompt=None):
            return next(outcomes)
        monkeypatch.setattr(svc, "_generalize_text_tracked", fake_tracked)
        async def fake_templates():
            return {"template": None}
        monkeypatch.setattr(svc, "_load_prompt_templates", fake_templates)
        # 内容 >=20 字符：低于阈值会在 _run_for_paragraph 直接跳过（不进 tracked、不计数）
        paras = [{"id": f"p{i}", "content": f"第{i}段内容足够长可以被处理到了吧，补充更多文字"} for i in range(2)]
        gen = asyncio.run(
            svc.generalize_paragraphs(paragraphs=paras, schema_variables=[], domain_label="煤矿", max_concurrency=1)
        )
        assert gen["stats"]["structured"] == 1
        assert gen["stats"]["success"] == 2


def test_narrative_path_symbols_extinct():
    real = Path(__file__).resolve().parents[2] / "package" / "pisuan" / "services" / "domain_factory_service.py"
    src = real.read_text(encoding="utf-8")
    for sym in ("_extract_narrative_summaries", "NARRATIVE_SUMMARY_PROMPT",
                "_parse_narrative_json", "_generalize_text("):
        assert sym not in src, f"叙述死路径残留: {sym}"


class TestValidatorProseGate:
    """spec-W1 Task5 消费面：pre_commit_validator 散文门（bug-370 幽灵字段修正 + D7 legacy 豁免）"""

    def _validate(self, paragraphs):
        import asyncio

        from pisuan.services.pre_commit_validator import PreCommitValidator

        return asyncio.run(PreCommitValidator().validate({"source_paragraphs": paragraphs}))

    def test_prose_generalized_required(self):
        """prose 段 template 无 generalized → 失败且错误信息含该段 id"""
        result = self._validate([
            {"id": "a", "classify_type": "prose", "template": {}},
            {"id": "b", "classify_type": "parameter", "template": {"generalized": "x"}},
            {"id": "c", "classify_type": "heading"},
        ])
        assert not result.passed
        assert any("a" in e for e in result.errors)
        assert not any("b" in e for e in result.errors)
        assert not any("c" in e for e in result.errors)

    def test_legacy_parameter_generalized_passes(self):
        """legacy parameter 段 template.generalized 有值 → 与 prose 同等对待，通过"""
        result = self._validate([
            {"id": "p1", "classify_type": "parameter",
             "template": {"generalized": "规模 {{规模}}", "slots": [{"name": "规模"}]}},
        ])
        assert result.passed

    def test_heading_skipped(self):
        result = self._validate([{"id": "h1", "classify_type": "heading"}])
        assert result.passed

    def test_text_pattern_no_longer_required(self):
        """text_pattern 幽灵字段不再被要求（段落侧无写入方，bug-370 恒假门）：有 generalized 即通过。
        fixture 显式带空 text_pattern——钉住「存在且为空被忽略」，防回归成 OR 门仍有绿相的漏洞"""
        result = self._validate([
            {"id": "a", "classify_type": "prose",
             "template": {"generalized": "x", "text_pattern": "", "slots": [{"name": "n1"}]}},
        ])
        assert result.passed

    def test_legacy_narrative_exempt(self):
        """D7（2026-10-06）：narrative 仅存 legacy 值（旧摘要形态无 generalized），豁免 generalized 门"""
        result = self._validate([
            {"id": "n1", "classify_type": "narrative", "template": {"summary": "x"}},
        ])
        assert result.passed


class TestSelectGeneralizeTodo:
    """?????????????? generalized ??????????"""

    def test_empty_generalized_template_is_included(self):
        """????? generalized ?? = ??????????????????"""
        paras = [
            {"id": "filled", "classify_type": "prose", "template": {"generalized": "x {{A}}", "slots": []}},
            {"id": "empty", "classify_type": "prose", "template": {"generalized": "", "slots": []}},
            {"id": "no_tmpl", "classify_type": "prose"},
            {"id": "fallback", "classify_type": "prose", "template": {"generalized": "y", "metadata": {"fallback": True}}},
            {"id": "heading", "classify_type": "heading", "template": {}},
        ]
        picked = DomainFactoryService._select_generalize_todo(paras)
        picked_ids = [p["id"] for p in picked]
        assert picked_ids == ["empty", "no_tmpl", "fallback"]

    def test_heading_and_filled_excluded(self):
        paras = [
            {"id": "h", "classify_type": "heading"},
            {"id": "filled", "classify_type": "parameter", "template": {"generalized": "z"}},
        ]
        picked = DomainFactoryService._select_generalize_todo(paras)
        assert [p["id"] for p in picked] == []
