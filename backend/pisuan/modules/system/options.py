"""系统配置定义；跨域汇总由 bootstrap 组合根拥有。"""

from pisuan.modules.system.services.options import Option
from pisuan.shared.web_providers import FETCH_PROVIDER_IDS, SEARCH_PROVIDER_IDS

system_options = Option(
    key="system_options",
    name="系统配置",
    description="API 与 worker 共用的管理员配置。",
    params={
        "internal": True,
        "fields": [
            {
                "key": "web_search_provider",
                "label": "默认搜索供应商",
                "type": "string",
                "environment": "WEB_SEARCH_PROVIDER",
                "default": "",
                "choices": ["", *SEARCH_PROVIDER_IDS],
            },
            {
                "key": "web_fetch_provider",
                "label": "默认网页抓取供应商",
                "type": "string",
                "default": "",
                "choices": ["", *FETCH_PROVIDER_IDS],
            },
            {
                "key": "default_model",
                "label": "默认对话模型",
                "type": "model",
                "default": "siliconflow-cn:deepseek-ai/DeepSeek-V4.1-Flash",
            },
            {
                "key": "fast_model",
                "label": "快速响应模型",
                "type": "model",
                "default": "siliconflow-cn:deepseek-ai/DeepSeek-V4.1-Flash",
            },
            {
                "key": "reference_model",
                "label": "来源标注模型",
                "type": "model",
                "default": "",
            },
            {
                "key": "embed_model",
                "label": "默认 Embedding 模型",
                "type": "model",
                "default": "siliconflow-cn:Pro/BAAI/bge-m3",
            },
            {
                "key": "reranker",
                "label": "默认 Re-Ranker 模型",
                "type": "model",
                "default": "siliconflow-cn:Pro/BAAI/bge-reranker-v2-m3",
            },
            {
                "key": "max_cooperation_depth",
                "label": "最大协作深度",
                "type": "integer",
                "min": 0,
                "default": 1,
            },
            {
                "key": "max_cooperation_concurrency",
                "label": "协作树并发执行上限",
                "type": "integer",
                "min": 1,
                "max": 20,
                "default": 12,
            },
            {
                "key": "default_ocr_engine",
                "label": "默认 OCR 解析引擎",
                "type": "ocr_engine",
                "default": "rapid_ocr",
            },
            # [pisuan-custom] 环评文件库的目标知识库绑定。字段名与所在 Option 与 0.7 线一致：
            # 已保存的值按 key 存在 config_options 里，而 Option.resolve 只返回定义中声明的字段，
            # 故必须留在 system_options 上，管理员已绑定的知识库才能读出来。
            {
                "key": "eia_corpus_kb_id",
                "label": "环评语料知识库 ID",
                "type": "string",
                "default": "",
                "des": "环评文件库 canonical md 推送的目标知识库（kb_xxx）；留空=未绑定",
            },
            # [pisuan-custom] 法规库（标准规范库加工）的目标知识库绑定，同上
            {
                "key": "regulation_library_kb_id",
                "label": "标准规范库知识库 ID",
                "type": "string",
                "default": "",
                "des": "标准规范库加工使用的目标知识库（kb_xxx）；留空=未绑定",
            },
        ],
    },
)
