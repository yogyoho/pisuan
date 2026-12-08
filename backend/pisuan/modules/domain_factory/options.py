"""领域知识工厂的管理员配置定义。

0.7 线这些定义寄居在上游的 `pisuan/config/options.py`；上游 0.8 改为「每个域拥有自己的 options
模块，由 bootstrap 组合根汇总」，故落到本模块并在 `bootstrap/options.py` 注册。

**key 与字段名必须与 0.7 线保持一致**：已保存的配置值按 Option 的 key 存在 `config_options`
表里，改名会让管理员已调好的配置在新栈上丢失。
"""

from pisuan.modules.system.services.options import Option

# 知识工厂 ETL 的 LLM 调用参数：泛化并发需随端点能力调整
# （串行本地模型如 llama.cpp 建议 2，云端高速模型可调大），故开放为管理员配置。
domain_factory_llm_opts = Option(
    key="domain_factory_llm",
    name="知识工厂 ETL",
    description="领域知识工厂 ETL 的 LLM 调用参数。",
    params={
        "fields": [
            {
                "key": "max_concurrency",
                "label": "泛化并发数",
                "type": "str",
                "default": 2,
                "help": "同时进行的泛化 LLM 调用数：串行本地模型建议 2；云端高速模型可调大。下一次运行即生效。",
            }
        ]
    },
)

# 另有一项我方配置 `eia_corpus_kb_id`（环评语料的目标知识库绑定）**不在这里**：
# 0.7 线它与上游各字段混存在同一个 JSON 值里（key="system_options"），无法在不改写存量行的
# 前提下拆成独立 Option；且 `Option.resolve` 只返回定义中声明的字段。故字段定义追加在
# `pisuan/modules/system/options.py` 的 system_options 里，读写见
# services/eia_corpus_task_service.py 的 bind_corpus_kb / get_bound_kb_id。

DOMAIN_FACTORY_OPTIONS = (domain_factory_llm_opts,)
