| 19:XX | Phase4 全链收官：新栈部署→验证门→backfill→OCR冒烟→收编 reset→0.8改名层重建→localized栈接管 | pisuan a932b8a85 / localized aad1dfda7（github 已推）/ 栈=10容器 healthy :5174/:5051 | done |
| 11:05 | P1 品牌门面恢复全链完成并活栈验证（landing/login/主题/页脚/资产/标题/版本号），UI 级登录冒烟 PASS；P2 领域工厂 UI（~26k 行）待启动 | pisuan f26cbfd70 / localized 881649262 | done |
| 13:35 | P2 领域工厂+EIA UI 套件迁入（~26k 行：12 api+37 组件+19 页+路由），活栈 6 页实测通过；3 个断链坑当场修复 | pisuan 874a881bc / localized 465e0f960+ | done |
| 14:10 | 工厂套件换源终态修正：gitee/D: 是中间态，权威源=localized 线 83b3442d4（归属组件 7 文件 +1184/-617）；分支已同步 github+gitee | pisuan 6c34b3f3e / localized ca68c2bff | done |
| 15:20 | EIA 域 11 tab 走查全过（零修复零控制台错误）：词表/文件库/元数据/标准限值/章节口径/备料/公式(bug-4218 回归✓)/实体/范式 md/句式 catalog；侧栏知识工厂入口已回归（AppLayout 0.7.3 原项） | localized 987094161 | done |
| 10:36 | Session end: 1 writes across 1 files (changelog.md) | 1 reads | ~45546 tok |
| 10:52 | Session end: 1 writes across 1 files (changelog.md) | 2 reads | ~45546 tok |
| 10:54 | Session end: 1 writes across 1 files (changelog.md) | 2 reads | ~45546 tok |

## Session: 2026-12-08 11:11

| Time | Action | File(s) | Outcome | ~Tokens |
|------|--------|---------|---------|--------|

## Session: 2026-12-08 11:13

| Time | Action | File(s) | Outcome | ~Tokens |
|------|--------|---------|---------|--------|
| 11:16 | Edited ../../Users/Lenovo/.claude/settings.json | 4→7 lines | ~51 |
| 11:16 | Session end: 1 writes across 1 files (settings.json) | 3 reads | ~51 tok |

- 2026-12-08 实体构建器数据恢复：PG 迁移曾遗漏 domain_entity_schemas（313 行）——从 oldpg-reader pg_dump 补迁成功；教训：跨栈 PG 迁移须按表盘点而非按模块猜测，凡 0.7.3 定制模块（domain_factory 系）的表都要逐张核对行数。
| 11:32 | Session end: 1 writes across 1 files (settings.json) | 4 reads | ~51 tok |
| 11:47 | Created ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | — | ~2720 |
| 11:55 | Edited ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | "docker exec pisuan-locali" → "docker exec -i pisuan-loc" | ~26 |
| 11:55 | Edited ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | 11→11 lines | ~119 |
| 11:55 | Edited ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | 4→4 lines | ~48 |
| 11:55 | Edited ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | 4→4 lines | ~47 |
| 11:55 | Edited ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | 4→4 lines | ~48 |
| 11:55 | Edited ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | 4→4 lines | ~49 |
| 11:55 | Edited ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | 4→4 lines | ~45 |
| 11:55 | Edited ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | 4→4 lines | ~45 |
| 11:55 | Edited ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-all.sh | 4→4 lines | ~46 |
| 11:58 | Created ../../Users/Lenovo/AppData/Local/Temp/phase4/backfill-fix2.sh | — | ~1013 |
| 12:07 | Created ../../Users/Lenovo/AppData/Local/Temp/phase4/graph-migrate.py | — | ~1090 |
| 12:12 | Created ../../Users/Lenovo/AppData/Local/Temp/phase4/graph-fix2.py | — | ~864 |

- 2026-12-08 全库逐表盘点补迁：33 张 domain_factory/regulation/eia/evaluation 系表 + Neo4j 域工厂图（13 类节点/17 类关系）全部对齐 0.7.3；kb_id 直改新 id。跳过项：对话/运行时表（弃）、knowledge_graph_* PG（全属死 kb_9ks49hyvfj）、projects 旧 112（workdir 悬空待决策）、旧账号 30（29 测试 + hjy 待决策）、skill_registry 系（0.8 已删功能）。
| 12:20 | Session end: 14 writes across 5 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 6 reads | ~6510 tok |
| 13:18 | Session end: 14 writes across 5 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 23 reads | ~6510 tok |
| 13:24 | Session end: 14 writes across 5 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 23 reads | ~6510 tok |
| 21:58 | Edited frontend/src/modules/settings/ui/UserInfoComponent.vue | removed 5 lines | ~8 |
| 21:58 | Edited frontend/src/modules/settings/ui/SettingsModal.vue | 10→6 lines | ~34 |
| 21:58 | Edited frontend/src/modules/settings/ui/SettingsModal.vue | 15→13 lines | ~74 |
| 21:58 | Edited frontend/src/modules/settings/ui/SettingsModal.vue | removed 6 lines | ~2 |
| 21:59 | Edited frontend/src/modules/settings/ui/SettingsModal.vue | removed 86 lines | ~26 |
| 21:59 | Edited frontend/src/modules/settings/ui/SettingsModal.vue | 9→5 lines | ~34 |
| 22:02 | Session end: 20 writes across 7 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 24 reads | ~10141 tok |
| 22:06 | Edited frontend/src/pages/GeneralOverviewView.vue | 28→28 lines | ~137 |
| 22:06 | Edited frontend/src/pages/GeneralOverviewView.vue | 15→15 lines | ~83 |
| 22:06 | Edited frontend/src/pages/GeneralOverviewView.vue | 11→11 lines | ~60 |
| 22:06 | Edited frontend/src/pages/GeneralOverviewView.vue | 27→28 lines | ~187 |
| 22:06 | Edited frontend/src/shared/ui/PageHeader.vue | 8→3 lines | ~46 |
| 22:06 | Edited frontend/src/shared/ui/PageHeader.vue | 4→3 lines | ~27 |
| 22:06 | Edited frontend/src/shared/ui/PageHeader.vue | reduced (-15 lines) | ~62 |

- 2026-12-08 前端删除同步（改名链）：Star 推广 UI 删除 + opencode 排版 token 迁移（42 文件）经 Reviewer（2 blocking 修复：GeneralOverviewView 半截迁移对齐孪生页、PageHeader subtitle 死代码回退）后入库 pisuan-custom（f9375ba1b/9e9f9f501），cherry-pick 重放到 localized 镜像（9b3c459ef/9ce777ac0，SettingsModal 一处冲突取源侧终态），改名脚本零 delta，gitee 已推。镜像分支改用 cherry-pick（不再 reset），保住直改提交（实体构建器图标/树已在两侧、hooks 重放为改名链产物不收编）。
- ⚠️ github pisuan-custom 已被 opencode 强推为另一条线（914 提交、带上游 PR 号，与本地 499 提交线 merge-base 在 031e2c726）——双线权威待用户裁决，本地新提交暂未推 github。localized 的 origin=C:/workspace/pisuan（路径远端），链上 origin/pisuan-custom 一直指本地线。
| 22:15 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 27 reads | ~10784 tok |
| 22:15 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 28 reads | ~10784 tok |
| 22:17 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 29 reads | ~10784 tok |
| 22:21 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 31 reads | ~10784 tok |
| 22:23 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 32 reads | ~10784 tok |
| 22:47 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 32 reads | ~10784 tok |

- ⚠️ pisuan-localized-frontend:0.8.1.beta2 镜像 tag 被 dev/production 两种 target 共用：重建须用 docker-compose.yml（dev target，对应运行容器）；用 docker-compose.prod.yml 会覆盖成 nginx 变体致容器 exit 127。运行栈 env 用 .env（PISUAN_FRONTEND_PORT=5174）；.env.prod 是 0.7.3 旧配置（pisuan-prod/0.7.3）禁用。
| 22:49 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 33 reads | ~10784 tok |

- 2026-12-08 知识库下拉修复：0.8 KB 列表响应键 databases→knowledge_bases，4 处前端未适配（EtlWorkbench 入库确认/StandardsPanel/RegulationEnrichPanel/RegulationLibraryView），已修+重放+浏览器实测。教训：0.7.3→0.8 移植的前端 API 解析须逐个核对响应形状。
| 23:02 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 33 reads | ~10784 tok |
| 18:48 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 33 reads | ~10784 tok |
| 18:59 | Session end: 27 writes across 9 files (settings.json, backfill-all.sh, backfill-fix2.sh, graph-migrate.py, graph-fix2.py) | 33 reads | ~10784 tok |
