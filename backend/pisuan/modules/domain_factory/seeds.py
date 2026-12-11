"""领域知识工厂的内置种子数据。

app-init 在建表之后调用：这些行是功能运转的前提（五阶段文件夹、词表改名裁决、
实体六分类），新库为空时必须补齐。全部幂等——只补不存在的行，绝不覆盖或删除
管理员在运行期录入或修改过的数据，因此可以安全重跑。

与 0.7 线的对应关系：原先散在三个 `upgrade_business_vN_to_vN+1` 升级方法里
（v13 / v18 / v23），靠 schema 版本号保证只跑一次。全新部署下模型即终态、
不再有逐版升级，故改为「每次 app-init 幂等补齐」，与上游内置 provider /
MCP / Skill 的同步方式一致。
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pisuan.modules.domain_factory.models.domain_entity import DEFAULT_ENTITY_CATEGORIES
from pisuan.modules.domain_factory.models.domain_factory import _LEXICON_BLOCKLIST_SEED

# 环评文件库的五个阶段文件夹（name, stage_key, sort）。stage_key 是稳定键，
# 名称与排序属展示属性，交给管理员在界面上维护。
EIA_LIBRARY_STAGE_FOLDERS: tuple[tuple[str, str, int], ...] = (
    ("规划环评", "planning_eia", 1),
    ("项目环评·井工", "project_eia_underground", 2),
    ("项目环评·露天", "project_eia_openpit", 3),
    ("后评价", "post_eia", 4),
    ("跟踪评价", "tracking_eia", 5),
)

_LEXICON_SEED_REASON = "方案B 改名裁决种子"


async def seed_domain_factory_builtin_data(db: AsyncSession) -> None:
    """补齐领域知识工厂的内置种子行。只插入缺失项，不改动已有行。"""
    # stage_key 上没有唯一约束，不能用 ON CONFLICT；沿用 0.7 线 v18 的 WHERE NOT EXISTS 写法。
    # :stage_key 在语句里出现两次，PostgreSQL 会分别推断为插入目标列类型（varchar）与比较类型（text）
    # 而报 AmbiguousParameter；两处都显式转 ::text 使类型一致。
    for name, stage_key, sort in EIA_LIBRARY_STAGE_FOLDERS:
        await db.execute(
            text(
                """
                INSERT INTO eia_library_folders (name, stage_key, sort)
                SELECT CAST(:name AS text), CAST(:stage_key AS text), :sort
                WHERE NOT EXISTS (SELECT 1 FROM eia_library_folders WHERE stage_key = CAST(:stage_key AS text))
                """
            ),
            {"name": name, "stage_key": stage_key, "sort": sort},
        )

    for seed in _LEXICON_BLOCKLIST_SEED:
        await db.execute(
            text(
                """
                INSERT INTO eia_lexicon_suppressions
                    (stage, caliber, unit, new_caliber, reason, created_by)
                VALUES (:stage, :caliber, :unit, :new_caliber, :reason, 'import')
                ON CONFLICT (stage, caliber, unit) DO NOTHING
                """
            ),
            {**seed, "reason": _LEXICON_SEED_REASON},
        )

    for code, name_cn, description, sort_order in DEFAULT_ENTITY_CATEGORIES:
        await db.execute(
            text(
                """
                INSERT INTO domain_entity_categories
                    (code, name_cn, description, sort_order, is_active)
                VALUES (:code, :name_cn, :description, :sort_order, TRUE)
                ON CONFLICT (code) DO NOTHING
                """
            ),
            {"code": code, "name_cn": name_cn, "description": description, "sort_order": sort_order},
        )
    await db.flush()
