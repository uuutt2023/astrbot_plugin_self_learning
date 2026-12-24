# Self Learning · 协作开发文档（DEVELOPMENT）

> 适用分支：`feat/collab-phase1`（由原 `feat/collab-emotion-angel` 统一而来）。
> 状态标记：**已实现** / **待实现** / **未验证** / **未发现**。

## 1. 仓库定位与职责

Self Learning 是**学习与上下文注入的中枢**，在三插件协作里是唯一的**消费方**：
它自己维护学习链路，把「情绪/好感度读取」委托给 emotionai_pro，把「是否接话」委托给 angel_heart，
同时通过 `learning-context` 服务把已审核的风格示例与黑话对外暴露。

| 角色 | 协作机制 | 状态 |
| --- | --- | --- |
| 消费方 | `ctx.service.require()` 读 `emotion-state` / `reply-judge` | 已实现 |
| 提供方 | `@service_contract("learning-context")`（`service_protocol.py:15`） | 已实现 |
| 功能融合方 | `core/feature_delegation.py`：LivingMemory / Group Chat Plus / LivingHello 的「检测即跳过」 | 已实现（**与插件服务契约无关**） |

**本仓库负责**

- 消息采集、表达模式学习、黑话挖掘、批量学习、审查链路。
- `on_llm_request` 阶段的上下文注入：社交关系、好感度、情绪、黑话、记忆/知识、few-shot、临时人格增量。
- 情绪/好感度与回复判断的**读取编排**（是否走协作方由配置决定）。

**本仓库不做**

- 不持有情绪/好感度的权威状态（委托给 emotionai_pro 后由它持有）。
- 不实现「是否接话」的业务判定（委托给 angel_heart）。
- 不 import 或读取协作方的内部模块与数据文件；一切经由 AstrBot 进程内服务。
- 代理插件服务不是本插件的职责。

## 2. 分支与上游关系

| 项目 | 值 |
| --- | --- |
| 当前协作分支 | `feat/collab-phase1` |
| 分支起点 | 原 `feat/collab-emotion-angel`（重命名而来，提交历史未改写） |
| 上游 remote | `upstream` = `NickCharlie/astrbot_plugin_self_learning` |
| 上游默认分支 | `main`（`d1bdaa8` = 6.0.1，**已包含在本分支历史中**，当前不落后） |
| 相对 `upstream/main` 的独有提交 | 8 个（含 1 个「合并上游」的 merge 提交） |
| 相对 `upstream/Dev` 的差异 | `Dev` 停在 2026-06-20（`eea8e9d`）：本分支领先 24 个、落后 726 个 —— `Dev` 是历史分支，不作为同步基线 |
| 相对 fork `origin/main`（5.0.5，`59e29a0`） | 领先 23 个提交 |

| commit | 说明 | 是否纯协作 |
| --- | --- | --- |
| `ef09450` | feat(collab): 委托 emotionai_pro 情绪状态与 angel_heart 回复判断 | 是 |
| `ce49530` | merge: 同步上游 6.0.1，并把协作委托调用点适配到新结构 | 是（合并上游 + 适配） |
| `efd51bb` | perf(learning): 学习遥测按时间窗口批量写入，降低消息高峰的 CPU 峰值 | **否**（性能优化，但作用于情绪学习闸门这条协作链路的热点） |
| `016ef8e` | fix(config): 补上委托配置组的 type 字段，修复插件安装失败 | 是（协作配置组修复） |
| `275a45a` | docs(delegation): 委托契约与提供方对齐，更正插件 ID 示例 | 是 |
| `2d57e3b` | feat(collaboration): 重构三插件协作流程，统一读取器与熔断 | 是 |
| `0a9606d` | chore(tests): 清理与三插件协作无关的测试文件，只保留协作必需用例 | 是 |
| `d60e930` | docs(collab): 记录统一协作分支 feat/collab-phase1 与协作方锚点 | 是 |

唯一混入的非纯协作为 `efd51bb`（性能优化），改动范围在 `services/state/emotion_learning_gate.py` 与
`services/learning/learning_throttle.py`，与情绪链路相关但不属于协作契约本身。

上游 `main` 的 6.0.1（`d1bdaa8`）已通过合并提交 `ce49530` 进入本分支历史，
因此当前**不落后** `upstream/main`；本分支相对它领先 8 个提交。
按协作约定仍**不在本分支上继续同步上游**；需要跟进时先开独立分支 rebase，避免把冲突带进协作提交。

## 3. 架构与关键目录

```text
main.py                                插件入口；on_message / on_llm_request；initialize() 内 attach 委托组件
service_protocol.py                    @service_contract("learning-context") 契约声明
contract/learning-context/__init__.pyi learning-context 类型存根
core/plugin_lifecycle.py               服务装配：创建 ServiceDelegationHost、注入 emotion_delegate
core/feature_delegation.py             功能融合（LivingMemory / GCP / LivingHello 检测即跳过）
services/integration/delegation/       协作消费层（见下表）
collab/emotion_state.py                emotion-state 消费端契约 + 归一化
collab/reply_judge.py                  reply-judge 消费端契约 + 归一化
collab/contracts/<service-id>/         消费端类型存根（可复制给协作方）
services/social/social_context_injector.py  提示词注入读取点
services/commands/handlers.py          /好感度 命令读取点
affection_query.py                     LLM 只读查询工具读取点
webui/services/emotion_board_service.py 情绪面板读取点
_conf_schema.json / config.py          配置（Integration_Settings / 功能融合 组）
tests/                                 保留的协作相关单测 + _removed_tests.md
docs/collaboration.md                  协作拓扑 / 契约 / 时序总览
```

**协作消费层模块职责**（`services/integration/delegation/`）

| 文件 | 职责 |
| --- | --- |
| `base.py` | `ServiceClient`：取句柄、带超时调用、失败计数与熔断冷却 |
| `components.py` | 按配置动态构造 `@requires_services` 组件（插件 ID 来自用户配置，不能在导入期写死） |
| `emotion.py` | 情绪/好感度委托网关 |
| `reply.py` | 回复判断委托网关与 `resolve_should_reply()` |
| `reader.py` | `EmotionStateReader`：委托优先、本地兜底的统一读取器 |
| `status.py` | `collaboration_snapshot()`：协作状态快照（面板与日志用） |
| `host.py` | `ServiceDelegationHost`：读配置、装配组件、状态上报 |

**协作调用链**

```text
消息到达 main.py:on_message
  └─ main.py::_process_affection → _resolve_delegated_engagement
       └─ resolve_should_reply(delegate, ...) → ctx.service.require("...angel_heart", "reply-judge")
            └─ judge_reply(...) → {"should_reply": bool}（无把握时为 {}）

LLM 请求 main.py:on_llm_request
  └─ LLMHookHandler → SocialContextInjector.format_complete_context()
       └─ EmotionStateReader.get_affection() / get_mood()
            └─ ctx.service.require("...emotionai_pro", "emotion-state")
                 └─ get_affection() / get_mood() → 快照
            └─ 不可用时回退本地 database_manager / mood_manager
```

## 4. 三插件协作数据流与时序

```mermaid
sequenceDiagram
    participant U as 用户消息
    participant SL as self_learning
    participant AH as angel_heart
    participant EA as emotionai_pro
    participant LLM as 主模型
    U->>SL: on_message
    SL->>SL: 采集 / 表达学习 / 黑话学习（不受协作影响）
    SL->>AH: judge_reply(group_id, user_id, message, is_group)
    AH-->>SL: {"should_reply": bool} 或 {}
    SL->>SL: 按结论决定是否纳入好感度分析
    U->>SL: on_llm_request
    SL->>EA: get_affection(user_id, group_id=...)
    EA-->>SL: 好感度快照
    SL->>EA: get_mood(group_id=...)
    EA-->>SL: 情绪快照
    SL->>LLM: 注入社交上下文（协作快照 + 本地学习产物）
```

| 调用 | 服务 ID | 方法 | 参数 | 返回 | 错误处理 |
| --- | --- | --- | --- | --- | --- |
| 读取好感度 | `emotion-state` | `get_affection` | `user_id: str`、`group_id: str = ""` | dict，归一化后含 `affection_level` / `max_affection` / `intimacy` / `stage` / `source` | `ServiceUnavailableError`、超时、异常、不可识别 → 记日志并回退本地 |
| 读取心情 | `emotion-state` | `get_mood` | `group_id: str = ""` | dict，归一化后含 `type` / `intensity` / `description` / `source` | 同上 |
| 判断是否接话 | `reply-judge` | `judge_reply` | `group_id` / `user_id` / `message` / `is_group`（均仅关键字） | dict，归一化后含 `should_reply` / `reply_strategy` / `reason` / `confidence` | 缺 `should_reply` → 视为无结论，回退本地判断 |
| 读取已审核上下文 | `learning-context`（本仓库提供） | `get_context` | `group_id: str`、`query: str = ""`、`limit: int = 3`（仅关键字） | `{"few_shots": list[str], "jargon": str | None}` | 消费方捕获 `ServiceUnavailableError` 后回退 |

> `reply-judge` 是**可选链路**：上游 6.0.0 起本插件不再拥有「是否回复」的本地决策，
> 因此回复判断委托落在插件仍保留的等价判定上 —— 好感度分析的门控
> （`main.py::_resolve_delegated_engagement`）。明确 @ / 唤醒的消息一律照旧分析。

## 5. 服务契约

### 5.1 作为提供方：`learning-context`（已实现）

- 契约声明：`service_protocol.py:15` `@service_contract("learning-context")`，类 `LearningContextService(Protocol)`。
- 注册：`main.py:345` `self.context.service.provide(...)`（在 `initialize()` 期间调用）。
- 类型存根：`contract/learning-context/__init__.pyi`。
- 返回值 JSON 兼容：`few_shots` 为字符串列表，`jargon` 为字符串或 `None`。

### 5.2 作为消费方

| 依赖服务 | 服务 ID | 调用点 | 回退逻辑 |
| --- | --- | --- | --- |
| emotionai_pro | `emotion-state` | `services/social/social_context_injector.py`、`services/commands/handlers.py`、`affection_query.py`、`webui/services/emotion_board_service.py` | `EmotionStateReader` 统一处理：回退本地数据库 / 情绪管理器 |
| angel_heart | `reply-judge` | `main.py::_resolve_delegated_engagement` | 无结论即视为「不回复」，行为与未开启委托一致 |

> 消费端契约固化在 `collab/emotion_state.py`、`collab/reply_judge.py`：
> 只描述形状并做同义键归一化（如 `favor` / `value` / `score` 都能识别），**不含任何协作方实现**。

## 6. 配置项

配置位置：**原有「功能融合」模块**（`_conf_schema.json` 的 `Integration_Settings` 组）下的协作配置项，
与 LivingMemory / Group Chat Plus / LivingHello 的耦合开关同组展示；**不再单开顶级配置组**。
读取由 `config.py::_read_collaboration_value` 完成（`Integration_Settings` 优先，兼容旧组名 / 旧字段），
字段与 `config.py` 的 `PluginConfig` 同名。

| 配置键 | 类型 | 默认值 | 作用 |
| --- | --- | --- | --- |
| `enable_emotion_delegation` | bool | `false` | 开启后好感度与 Bot 情绪改从 emotionai_pro 的 `emotion-state` 取数（覆盖提示词注入、`/好感度` 命令、好感度只读查询、情绪面板四处读取点） |
| `emotion_service_provider` | string | `""` | emotionai_pro 插件 ID（全小写），格式 `作者/插件名`，例如 `foorgange/astrbot_plugin_emotionai_pro`；留空表示不启用 |
| `emotion_service_id` | string | `emotion-state` | 情绪服务 ID，需为小写 kebab-case |
| `enable_reply_judge_delegation` | bool | `false` | 开启后「是否接话」改由 angel_heart 的 `reply-judge` 判定 |
| `reply_judge_service_provider` | string | `""` | angel_heart 插件 ID（全小写），例如 `kawayiyokami/astrbot_plugin_angel_heart`；留空表示不启用 |
| `reply_judge_service_id` | string | `reply-judge` | 回复判断服务 ID，需为小写 kebab-case |
| `collaboration_fallback_timeout` | int | `3` | 协作调用超时（秒），超时即回退本地 |

> **默认全部关闭**。关闭时好感度、情绪与回复判断完全走本地逻辑，与未引入协作时行为一致；
> `enable_affection_system`、`include_affection_info`、`include_mood_info` 的语义与效果都不变。

> **升级兼容**：旧配置组 `Cross_Plugin_Delegation_Settings` 与旧字段 `delegation_service_timeout`
> 仍会被读取（`config.py::_read_collaboration_value`），改名不会丢开关状态。

> **provider 填 GitHub 账号名是错的**：宿主插件 ID 取自各插件 `metadata.yaml` 的 `author/name`，
> 两个协作方 fork 都保留上游署名，所以是 `foorgange/...` 与 `kawayiyokami/...`。
>
> **插件 ID 必须全小写**：宿主把 `author/name` 转小写生成插件 ID，`requires_services`
> 会拒绝含大写字母的 ID（`Invalid plugin ID`）。本插件在 `base.py::normalize_plugin_id`
> 里先归一化再绑定，配置里照抄全小写最稳。

> **WebUI / 插件配置页的渲染方式**：AstrBot 原生插件配置页与本插件 Dashboard 设置页
> （`webui/blueprints/config.py` 的 `/config/schema` → `webui/services/config_service.py::_build_group_schema()`）
> **都按 `_conf_schema.json` 驱动渲染**，前端没有任何分组名硬编码（`web_src/` 里搜不到
> `Integration_Settings` / `Collaboration_Settings`）。因此把协作字段放进 `Integration_Settings.items`
> 就会同时出现在两处的「功能融合」分组下 —— 不需要改前端，也不需要重新构建 `web_res/` 静态资源。
>
> **注意：Dashboard 的分组只有一层**（group → fields）。`config_service._build_field_spec()`
> 不支持 `type: object` 的嵌套子分组（会退化成普通文本框渲染），所以协作项只能**平铺**在
> `Integration_Settings.items` 下，不能做成组内子分组。

## 7. 开发环境与运行

- AstrBot 版本：插件间服务 `@service_contract` / `ctx.service` 需要 **AstrBot ≥ 4.30.4**；
  老宿主上委托保持关闭并回退本地逻辑（`components.py` 的 `hasattr` 守卫）。
- 安装：把仓库放进 AstrBot `data/plugins/`，本插件的宿主插件 ID 为
  `nickmo, eterultimate/astrbot_plugin_self_learning`（取自 `metadata.yaml`）。
- 协作验证需要同时安装 emotionai_pro 与 angel_heart，并在本插件配置里填好 provider 与服务 ID。
- 离线测试：`tests/unit/_offline_stubs.py` 提供最小宿主替身，缺 AstrBot / pydantic 时仍可跑一部分用例。

## 8. 测试

保留的测试文件（25 个 .py：5 个基础设施 + 20 个用例文件）：

| 文件 | 覆盖场景 |
| --- | --- | --- |
| `tests/unit/test_service_delegation.py` | 契约归一化、关闭回归、委托正常、服务不可用回退、组件声明、配置读取 |
| `tests/unit/test_collaboration_readpoints.py` | 统一读取器、`/好感度` 命令、协作状态快照、熔断、旧配置兼容、禁止直连协作方内部实现 |
| `tests/unit/test_learning_context_service.py` | 本仓库提供的 `learning-context` 服务 |
| `tests/unit/test_social_context_injector.py` | 提示词注入读取点 |
| `tests/unit/test_page_api_emotion.py` | 情绪面板读取点 |
| `tests/unit/test_affection_query.py` | 好感度只读查询读取点 |
| `tests/unit/test_feature_delegation.py` | 功能融合（LivingMemory 委托等）基线 |
| `tests/unit/test_conf_schema_validity.py` | `_conf_schema.json` 结构合法性（宿主加载期会因缺 `type` 直接失败） |
| `tests/unit/test_docs_config_reference.py` | schema 与 `docs/configuration.md` 一致 |
| `tests/unit/test_config.py` | `PluginConfig` 读取协作配置组 |
| `tests/unit/test_integration_service.py` | 功能融合状态 / 面板 |
| `tests/unit/test_remember_livingmemory_delegation.py`、`test_livingmemory_graph_adapter.py` | 记忆委托与 LivingMemory 适配 |
| `tests/unit/test_affection_scope.py`、`test_affection_status_ranking.py` | 好感度作用域与榜单 |
| `tests/unit/test_mood_decay.py`、`test_mood_startup.py` | 本地情绪数据源 |
| `tests/unit/test_emotion_learning_gate.py`、`test_learning_throttle.py` | 情绪学习闸门与学习遥测批量（对应 `efd51bb`） |
| `tests/unit/test_astrbot_public_api_boundary.py` | 只使用 astrbot 公开 API 的边界约束 |
| `tests/conftest.py`、`tests/unit/_offline_stubs.py`、`tests/__init__.py`、`tests/unit/__init__.py`、`tests/integration/__init__.py` | 测试基础设施 |

运行命令：

```bash
python3 -m pytest tests/ -q -o addopts=""
```

> 仓库 `pytest.ini` 的 `addopts` 依赖未安装的 pytest-cov / pytest-asyncio，
> 在精简环境里必须显式 `-o addopts=""`。

**当前实测结果**（沙箱环境，缺 AstrBot / pydantic / sqlalchemy / fastapi）：

- 关键协作用例 `test_service_delegation.py` + `test_collaboration_readpoints.py` +
  `test_conf_schema_validity.py` + `test_docs_config_reference.py` → **44 passed / 2 skipped**
  （2 个跳过项需要 sqlalchemy）。
- 全量 `tests/` → 180 passed / 50 failed / 2 skipped / 5 collection errors，
  失败原因全部是沙箱缺依赖（`sqlalchemy` / `fastapi` / `astrbot`），不是代码缺陷。

已删除的无关测试清单与理由见 `tests/_removed_tests.md`（88 个文件，内容可从 git 历史恢复）。

## 9. 已知限制与待办

| 事项 | 状态 | 说明 |
| --- | --- | --- |
| 协作链路端到端 | **未验证** | 需真实 AstrBot（≥4.30.4）+ 同时安装两个协作方；沙箱无 AstrBot |
| `reply-judge` 只用于好感度分析门控 | **已实现** | 插件本身不再持有「是否回复」决策（上游 6.0.0 起已移除本地回复器） |
| 聚合类数据（排行榜 / 分布 / 历史） | **待实现** | 协作契约只提供单用户与全局心情查询，聚合统计仍在本地 |
| 与上游 `main` 的差异 | **待办** | 已含 6.0.1；后续上游更新建议另开分支同步，不要在协作分支上直接 rebase |
| `emotion-state` 批量接口 | **待确认** | 若消费方需要一次取多个用户的好感度，需协作方新增方法并同步三仓契约 |

风险与注意事项：

- `ctx.service.attach()` 只能在 `Star.initialize()` 期间调用；`main.py::_attach_delegation_services()`
  是同步调用且已包裹 try/except。
- `ServiceClient` 连续失败 3 次进入 30 秒冷却（`base.py` 的 `FAILURE_THRESHOLD` / `COOLDOWN_SECONDS`），
  冷却期内直接回退本地；一次成功即清零。
- 服务 ID 不合规（如 `echo_me`）会被宿主拒绝，配置里必须是小写 kebab-case。
- `_conf_schema.json` 里任何节点缺 `type` 都会让插件**安装失败**（宿主加载期 `KeyError`），
  改 schema 后务必跑 `tests/unit/test_conf_schema_validity.py`。
