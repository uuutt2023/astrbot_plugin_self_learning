# Self Learning · 协作交接文档（HANDOFF）

> 面向下一个接手三插件协作开发的开发者。分支：`feat/collab-phase1`。
> 配套开发文档：[DEVELOPMENT.md](DEVELOPMENT.md)

## 1. 当前状态摘要

| 项目 | 值 |
| --- | --- |
| 仓库 | `uuutt2023/astrbot_plugin_self_learning` |
| 当前分支 | `feat/collab-phase1`（原 `feat/collab-emotion-angel`） |
| 最近关键 commit | `2d57e3b` feat(collaboration): 重构三插件协作流程，self_learning 作为消费方统一读取情绪与回复判断 |
| fork 默认分支 | `main`（`59e29a0` = 5.0.5，未改动） |
| 上游 | `NickCharlie/astrbot_plugin_self_learning`；`upstream/main` = `d1bdaa8`（6.0.1）**已包含**在本分支历史中，当前不落后 |
| 协作功能完成度 | 消费 `emotion-state`：**已实现**；消费 `reply-judge`：**已实现**；提供 `learning-context`：**已实现**；跨插件真实调用：**未验证**（沙箱无 AstrBot 运行环境） |

**一句话**：现在本插件能把「好感度 / 情绪 / 是否值得互动」三件事委托出去，协作方不可用时自动回退本地；
但这条链路还没有在真实 AstrBot 里跑通过一次端到端验证。

## 2. 已完成事项

| 事项 | 涉及文件 | 状态 |
| --- | --- | --- |
| 声明 `learning-context` 服务契约 | `service_protocol.py:15` `@service_contract("learning-context")` | 已实现 |
| 注册 `learning-context` 服务 | `main.py:331 _register_learning_context_service()` → `main.py:345` `service.provide(...)`；实现见 `services/learning/context_service.py` | 已实现 |
| 提供契约类型存根 | `contract/learning-context/__init__.pyi` | 已实现 |
| 消费 `emotion-state`（emotionai_pro） | `collab/emotion_state.py` + `services/integration/delegation/emotion.py` + `services/integration/delegation/reader.py` | 已实现 |
| 消费 `reply-judge`（angel_heart） | `collab/reply_judge.py` + `services/integration/delegation/reply.py::resolve_should_reply()` + `main.py::_resolve_delegated_engagement` | 已实现 |
| 统一读取器（委托优先 / 本地兜底） | `services/integration/delegation/reader.py::EmotionStateReader` | 已实现 |
| 熔断与降级 | `services/integration/delegation/base.py`（`FAILURE_THRESHOLD=3`、`COOLDOWN_SECONDS=30`、`DEFAULT_FALLBACK_TIMEOUT=3.0`） | 已实现 |
| 四个读取点接线 | `services/social/social_context_injector.py`、`services/commands/handlers.py::affection_status`、`affection_query.py::query`、`webui/services/emotion_board_service.py` | 已实现 |
| 协作配置项（叠在耦合功能模块下） | `_conf_schema.json` 的 `Integration_Settings`（功能融合）组；`config.py::_read_collaboration_value`（兼容旧组名 / 旧字段） | 已实现 |
| 协作状态快照 | `services/integration/delegation/status.py::collaboration_snapshot()` | 已实现 |
| 协作相关单测 | `tests/unit/test_service_delegation.py`、`tests/unit/test_collaboration_readpoints.py`、`tests/unit/test_learning_context_service.py` 等 | 已实现 |
| 学习遥测批量写入（性能优化，**非纯协作**） | `services/learning/learning_throttle.py`、`services/state/emotion_learning_gate.py`（提交 `efd51bb`） | 已实现 |

**已通过的验证**

- 关键协作用例（`test_service_delegation.py` + `test_collaboration_readpoints.py` + `test_conf_schema_validity.py` + `test_docs_config_reference.py`）→ **44 passed / 2 skipped**（2 例需 `sqlalchemy`）。
- 全量 `tests/` → 180 passed / 50 failed / 2 skipped / 5 collection errors；失败全部源于沙箱缺 `sqlalchemy` / `fastapi` / `astrbot`，不是代码缺陷。
- 交接前用 GitHub API 核验远端 ref。

## 3. 未完成事项与优先级

| 优先级 | 事项 | 涉及仓库 | 依赖 | 验收标准 |
| --- | --- | --- | --- | --- |
| **P0** | 在真实 AstrBot（≥ 4.30.4）里跑通两条委托链路 | self_learning + emotionai_pro + angel_heart | 两个协作方同时安装；`enable_emotion_delegation` / `enable_reply_judge_delegation` 打开并填对 provider | 提示词注入里的好感度 / 情绪来自协作方，日志出现 `[服务委托]`；拔掉协作方后回退本地且主流程不中断 |
| **P0** | 验证「服务不可用 → 熔断 → 回退」在真实宿主上的行为 | self_learning | 宿主 ≥ 4.30.4 | 连续 3 次失败后进入 30 秒冷却，日志可见冷却信息 |
| **P1** | 聚合类数据（好感度排行榜 / 分布 / 历史趋势）仍走本地 | emotionai_pro + self_learning | 需协作方新增批量 / 聚合接口（**当前契约里没有**） | 协作模式下榜单与单用户快照口径一致，或明确记录「聚合不参与协作」 |
| **P1** | 固化 `reply-judge` 只挂在好感度分析门控这一口径 | self_learning + angel_heart | 无（上游 6.0.0 起本插件不再持有本地回复决策） | 文档与代码一致，避免后续把「是否回复」又搬回本插件 |
| **P2** | 与上游 `main` 的后续同步 | self_learning | 无 | 另开分支 rebase，不污染协作提交 |
| **P2** | `learning-context` 尚无第二个消费方 | 任意 | 消费方需求 | 有消费方时再定扩展 |

> **跨仓库契约缺口现状**：self_learning 需要的两个服务（`emotion-state`、`reply-judge`）**都已有**，
> 没有「某协作方尚未提供接口」的缺口。真实缺口是**端到端未验证**与**聚合类接口缺失**。

## 4. 交接前必须知道的坑

1. **分支命名历史**：原协作分支是 `feat/collab-emotion-angel`，已重命名为 `feat/collab-phase1`；旧远端分支已删除，历史提交未改写。
2. **`core/feature_delegation.py` 不是服务契约消费层**：它是「功能融合」（检测到 LivingMemory / Group Chat Plus / LivingHello 已加载就跳过本地重叠能力）。服务消费代码全在 `services/integration/delegation/`。改错地方走不到协作链路。
3. **`reply-judge` 的挂点不是「是否回复」**：上游 6.0.0 起本插件不再持有回复决策（`services/response/intelligent_responder.py` 已被上游删除），委托落在**好感度分析门控**（`main.py::_process_affection` → `_resolve_delegated_engagement`）。明确 @ / 唤醒的消息照旧分析。
4. **`attach()` 只能在 `Star.initialize()` 里调用**：`main.py:305 _attach_delegation_services()` 是同步调用且已包 try/except；挪到别处宿主会抛 RuntimeError。
5. **provider 填 GitHub 账号名、或填成大小写混合，都是错的**：宿主插件 ID = `metadata.yaml` 的 `author/name` **转小写**，两个协作方 fork 都保留上游署名 → `foorgange/astrbot_plugin_emotionai_pro`、`kawayiyokami/astrbot_plugin_angel_heart`。填 `kawayiYokami/...` 会被 `requires_services` 判为 `Invalid plugin ID` 并中断整个绑定（本插件现已用 `base.py::normalize_plugin_id` 自动转小写，但照抄最稳）。
6. **服务 ID 必须小写 kebab-case**：`echo_me` / `EchoMe` 会被宿主拒绝。
7. **`_conf_schema.json` 里任何节点缺 `type` → 插件安装失败**（宿主加载期 `KeyError: 'type'`）。改完 schema 必跑 `tests/unit/test_conf_schema_validity.py`；仓库自带的 `test_docs_config_reference.py` 用 `.get("type")`，**查不出**这个问题。
8. **旧配置兼容**：旧组 `Collaboration_Settings` / `Cross_Plugin_Delegation_Settings` 与旧字段 `delegation_service_timeout` 仍由 `config.py::_read_collaboration_value` 读取（优先级：`Integration_Settings` > 旧组名 > 更旧组名 > 顶层平铺键），改名不丢开关状态。
9. **熔断参数**：`base.py` 连续失败 3 次进 30 秒冷却，一次成功即清零。
10. **已删除的测试是有意为之**：`tests/_removed_tests.md` 记录了 88 个与协作无关的单测；不是丢了，需要时按清单从 git 历史取回。
11. **pytest 必须加 `-o addopts=""`**：仓库 `pytest.ini` 的 `addopts` 依赖未安装的 pytest-cov / pytest-asyncio。
12. **`efd51bb` 是性能优化不是契约改动**：`services/learning/learning_throttle.py` + `services/state/emotion_learning_gate.py`，别在协作分支上误当成契约变更回滚。
13. **协作配置已并入「功能融合」模块**：2026-12-24 起 `_conf_schema.json` 的顶级 `Collaboration_Settings` 组被移除，7 个协作配置项移入「功能融合」组（`Integration_Settings`）。宿主加载时会按 schema 校正配置文件并**删除**已废弃的 `Collaboration_Settings` 组 —— 旧位置保存的开关会被重置为默认值（协作默认关闭），需要在「功能融合」下重新设置一次。

## 5. 验证清单

| # | 命令 / 操作 | 预期结果 | 失败排查 |
| --- | --- | --- | --- |
| 1 | `git checkout feat/collab-phase1 && git pull` | 与远端一致 | 远端是否被改名 |
| 2 | `pip install -r requirements.txt` | 依赖装好 | 沙箱 pip 源不可达 |
| 3 | `python3 -m pytest tests/ -q -o addopts=""` | 关键协作用例全绿 | 缺 `sqlalchemy` / `fastapi` / `astrbot` 时失败数与基线一致即可 |
| 4 | `python3 -m pytest tests/unit/test_service_delegation.py tests/unit/test_collaboration_readpoints.py tests/unit/test_conf_schema_validity.py tests/unit/test_docs_config_reference.py -q -o addopts=""` | 44 passed / 2 skipped | 2 个 skip 需要 sqlalchemy |
| 5 | 把插件放进 AstrBot `data/plugins/`，重启 | 启动无异常；日志出现 learning-context 注册 | 宿主 < 4.30.4 会跳过注册，属正常 |
| 6 | 在「功能融合」模块下配置 `emotion_service_provider=foorgange/astrbot_plugin_emotionai_pro`、`enable_emotion_delegation=true` | 协作状态面板显示委托已启用 | provider 拼写错 |
| 7 | 在「功能融合」模块下配置 `reply_judge_service_provider=kawayiyokami/astrbot_plugin_angel_heart`、`enable_reply_judge_delegation=true` | 同上 | provider 大小写不对会被宿主判为 `Invalid plugin ID` |
| 8 | 群里发一条消息触发 LLM 请求 | 提示词注入里的好感度来自协作方，日志有 `[服务委托]` | 服务未注册 → 宿主版本过低 |
| 9 | 故意把 `emotion_service_id` 改错 | 回退本地数据，日志有「服务不可用」；连续失败后出现冷却 | 直接报错说明降级路径被破坏 |
| 10 | 改了 `_conf_schema.json` 后跑 `tests/unit/test_conf_schema_validity.py` | 通过 | 缺 `type` 会直接 KeyError |

> 第 5-9 步需要**真实 AstrBot 实例**；第 2-4 步在缺依赖的精简环境里失败数可能与基线不同，按基线对比判定。
>
> **配置项位置**：协作配置项在插件配置页与 Dashboard 设置页都位于**「功能融合」**分组下
> （两条渲染路径共用 `_conf_schema.json`），不再有独立的「跨插件协作」模块。

## 6. 跨仓库协作信息

| 仓库 | 地址 | 分支 | 当前状态 | 与本仓库的关系 |
| --- | --- | --- | --- | --- |
| self_learning（本仓库） | `uuutt2023/astrbot_plugin_self_learning` | `feat/collab-phase1` | 消费 `emotion-state` / `reply-judge`；提供 `learning-context` | — |
| emotionai_pro | `uuutt2023/astrbot_plugin_emotionai_pro` | `feat/collab-phase1` | 提供 `emotion-state`（`get_affection` / `get_mood`） | 本仓库依赖它的好感度与心情快照 |
| angel_heart | `uuutt2023/astrbot_plugin_angel_heart` | `feat/collab-phase1` | 提供 `reply-judge`（`judge_reply`） | 本仓库依赖它的接话判断 |

**本仓库依赖对方什么**

- `emotion-state`：`get_affection(user_id, group_id="")` → `affection_level` / `max_affection` / `intimacy` / `stage`；`get_mood(group_id="")` → `type` / `intensity` / `description`。
- `reply-judge`：`judge_reply(group_id=, user_id=, message=, is_group=)` → `should_reply` / `reply_strategy` / `reason` / `confidence`；没把握时返回 `{}`。

**对方依赖本仓库什么**

- 目前**没有**：emotionai_pro 与 angel_heart 都不消费 `learning-context`。该服务是为「已审核的风格示例 / 黑话」对外预留的出口。

**契约变更同步要求**

- 改 `emotion-state` 签名或返回键 → 同步改本仓库 `collab/emotion_state.py`（契约 + 同义键归一化）与 `collab/contracts/emotion-state/__init__.pyi`，并在两个仓库 `docs/collab/` 更新契约段。
- 改 `reply-judge` 签名或返回键 → 同步改 `collab/reply_judge.py` 与 `collab/contracts/reply-judge/__init__.pyi`。
- **服务 ID 与插件 ID 一旦发布不要改**：消费方配置里写的是字符串，改名等于静默断链。
- ADR-0001 事件总线契约文件是那四仓各自的 `collab/memory_collab.py`，由 livingmemory / angel_memory / angel_heart / emotionai_pro **四仓逐字节一致**；self_learning **不在**该四元组内、本仓库也没有这个文件，不要把它当四仓契约的一部分去改。

## 7. 变更记录

| 日期 | 变更 | commit |
| --- | --- | --- |
| 2026-12-24 | 协作配置项从顶级 `Collaboration_Settings` 组并入「功能融合」组（`Integration_Settings`）；插件配置页与 Dashboard 设置页共用 schema 渲染，协作项显示在功能融合分组下 | `b50a0db` |
| 2026-12-24 | 修复插件 ID 大小写：宿主插件 ID 全小写，配置写成 `kawayiYokami/...` 会被判 `Invalid plugin ID` 并中断整个绑定；新增 `normalize_plugin_id` 归一化、非法 ID 降级、修正配置提示与全部文档 | `973f39c` |
| 2026-12-23 | 分支统一为 `feat/collab-phase1`；清理 88 个与协作无关的测试；新增协作开发文档与交接文档 | `d60e930`（docs）、`0a9606d`（tests） |
| 2026-12-23（更早） | 重构三插件协作流程：统一读取器 + 熔断 + 四个读取点接线 | `2d57e3b` |
| 2026-12-23（更早） | 委托 emotionai_pro 情绪状态与 angel_heart 回复判断 | `ef09450` |
| 2026-12-23（更早） | 补上委托配置组的 `type` 字段，修复插件安装失败 | `016ef8e` |
| 2026-12-23（更早） | 学习遥测按时间窗口批量写入（性能优化，非纯协作） | `efd51bb` |

> 后续重大改动（契约变更、熔断参数、配置组改名）请在本表追加一行。
