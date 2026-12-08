"""本模块拥有的管理员配置定义。"""

from pisuan.modules.system.services.options import Option

mineru_ocr_host_opts = Option(
    key="mineru_ocr_host_opts",
    name="MinerU 自托管",
    description="配置 MinerU 4.1 Tasks 服务，与官方云服务分别接入。",
    params={
        "fields": [
            {
                "key": "server_url",
                "label": "服务地址",
                "type": "url",
                "environment": "MINERU_API_URI",
                "placeholder": "http://mineru-api:30001",
                "help": "留空时读取 MINERU_API_URI。",
            },
            {
                "key": "tier",
                "label": "解析档位",
                "type": "string",
                "default": "standard",
                "choices": ["flash", "basic", "standard", "advanced"],
                "choice_labels": {
                    "flash": "快速（Flash）",
                    "basic": "基础（Basic）",
                    "standard": "标准（Standard）",
                    "advanced": "高精度（Advanced）",
                },
                "help": "服务必须开放所选档位。",
            },
        ]
    },
)

mineru_official_api_opts = Option(
    key="mineru_official_api_opts",
    name="MinerU 官方云服务",
    description="配置 MinerU 官方云服务凭证与默认解析模型。",
    params={
        "fields": [
            {
                "key": "api_key",
                "label": "API Key",
                "type": "password",
                "environment": "MINERU_API_KEY",
                "sensitive": True,
                "help": "留空时读取 MINERU_API_KEY，建议优先使用环境变量。",
            },
            {
                "key": "model_version",
                "label": "解析模型",
                "type": "string",
                "default": "pipeline",
                "choices": ["pipeline", "vlm"],
                "choice_labels": {"pipeline": "Pipeline（传统解析）", "vlm": "VLM（视觉模型解析）"},
                "help": "Pipeline 使用传统解析流程；VLM 使用视觉模型解析。",
            },
        ]
    },
)

paddleocr_api_opts = Option(
    key="paddleocr_api_opts",
    name="PaddleOCR API",
    description="PaddleOCR-VL、PP-OCRv6 和 PP-StructureV3 共用此配置。",
    params={
        "fields": [
            {
                "key": "api_url",
                "label": "API 地址",
                "type": "url",
                "environment": "PADDLEOCR_API_URL",
                "placeholder": "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs",
                "help": "留空时读取 PADDLEOCR_API_URL。",
            },
            {
                "key": "api_token",
                "label": "Access Token",
                "type": "password",
                "environment": "PADDLEOCR_API_TOKEN",
                "sensitive": True,
                "help": "留空时读取 PADDLEOCR_API_TOKEN，建议优先使用环境变量。",
            },
        ]
    },
)

# [pisuan-custom] 本地部署（llama.cpp GGUF）的独立配置，0.7 线迁移。
paddleocr_vl_local_opts = Option(
    key="paddleocr_vl_local_opts",
    name="PaddleOCR-VL 本地服务",
    description="配置自部署 PaddleOCR-VL（llama.cpp OpenAI 兼容）服务地址与模型名。",
    params={
        "fields": [
            {
                "key": "base_url",
                "label": "服务地址",
                "type": "url",
                "environment": "PADDLEOCR_VL_LOCAL_BASE_URL",
                "placeholder": "http://host.docker.internal:8111/v1",
                "help": "留空时读取 PADDLEOCR_VL_LOCAL_BASE_URL。容器内访问宿主服务用 host.docker.internal。",
            },
            {
                "key": "model",
                "label": "模型名",
                "type": "string",
                "environment": "PADDLEOCR_VL_LOCAL_MODEL",
                "default": "PaddleOCR-VL-1.6-GGUF.gguf",
                "help": "留空时读取 PADDLEOCR_VL_LOCAL_MODEL。",
            },
        ]
    },
)

OCR_ENGINE_OPTIONS = {
    "mineru_ocr": mineru_ocr_host_opts,
    "mineru_official": mineru_official_api_opts,
    "paddleocr_vl_1_6": paddleocr_api_opts,
    "paddleocr_pp_ocrv6": paddleocr_api_opts,
    "paddleocr_pp_structure_v3": paddleocr_api_opts,
    "paddleocr_vl_local": paddleocr_vl_local_opts,
}
DOCUMENT_OPTIONS = tuple({option.key: option for option in OCR_ENGINE_OPTIONS.values()}.values())
