# 跨插件协作设计

本文定义 Self Learning 与 emotionai_pro、angel_heart 三者的协作拓扑、服务契约、
调用时序、配置面与降级策略。LivingMemory / Group Chat Plus / LivingHello 的
「检测即跳过」式功能融合不在本文范围，见 [功能融合](integrations.md)。

## 0. 协作分支与仓库锚点

| 项目 | 值 |
|---|---|
| 本仓库协作分支 | `feat/collab-phase1` |
| 本仓库协作提交 | `2d57e3b` feat(collaboration): 重构三插件协作流程，self_learning 作为消费方统一读取情绪与回复判断 |
| 协作方 emotionai_pro | `uuutt2023/astrbot_plugin_emotionai_pro` @ `feat/collab-phase1`（提供 `emotion-state`） |
| 协作方 angel_heart | `uuutt2023/astrbot_plugin_angel_heart` @ `feat/collab-phase1`（提供 `reply-judge`） |
| 宿主版本要求 | AstrBot ≥ 4.30.4（`@service_contract` / `ctx.service` 属 beta 能力） |

三个仓库统一使用 `feat/collab-phase1` 作为协作分支名。分支重命名不改动历史提交；
旧分支 `feat/collab-emotion-angel` 已退役，内容可从 git 历史恢复。

插件 ID 取自各插件 `metadata.yaml` 的 `author/name`。两个协作方 fork 保留上游署名，
所以配置里的 provider 是 `foorgange/astrbot_plugin_emotionai_pro` 与
`kawayiyokami/astrbot_plugin_angel_heart`，不是 GitHub 账号名。

宿主会把 `author/name` **转成小写**生成插件 ID，`requires_services` 也拒绝含大写
字母的 ID（`Invalid plugin ID`）。本插件绑定前会先归一化成小写，照抄全小写最稳。


## 1. 拓扑

```mermaid
flowchart LR
    subgraph 消费方["消费方：Self Learning"]
        SL["学习 / 审查 / 黑话 / few-shot"]
        RD["情绪与好感度读取点 x4"]
        RJ["回复判断调用点"]
    end
    subgraph 提供方["提供方"]
        EA["emotionai_pro<br/>emotion-state"]
        AH["angel_heart<br/>reply-judge"]
    end
    EA -- "get_affection / get_mood<br/>JSON 只读快照" --> RD
    AH -- "judge_reply<br/>JSON 只读判定" --> RJ
    SL --> RD
    SL --> RJ
```

| 角色 | 插件 | 服务 ID | 契约声明 | 类型存根 |
| --- | --- | --- | --- | --- |
| 情绪/好感度提供方 | `foorgange/astrbot_plugin_emotionai_pro` | `emotion-state` | `service_protocol.py` | `contract/emotion-state/__init__.pyi` |
| 回复判断提供方 | `kawayiyokami/astrbot_plugin_angel_heart` | `reply-judge` | `service_protocol.py` | `contract/reply-judge/__init__.pyi` |
| 消费方 | `nickmo, eterultimate/astrbot_plugin_self_learning` | —— | `collab/emotion_state.py`、`collab/reply_judge.py` | `collab/contracts/<service-id>/__init__.pyi` |

宿主的插件 ID 取自 `metadata.yaml` 的 `author/name`。两个协作方 fork 都保留了上游
署名，所以配置里要填 `foorgange/astrbot_plugin_emotionai_pro` 与
`kawayiyokami/astrbot_plugin_angel_heart`，**不是** GitHub 账号名。

### 职责边界

| 能力 | 默认归属 | 协作开启后 |
| --- | --- | --- |
| 消息采集 / 表达学习 / 黑话 / 审查 | Self Learning | 不变 |
| few-shot 与上下文注入 | Self Learning | 不变 |
| 情绪与好感度**读取** | Self Learning 本地库 | emotionai_pro（不可用时回退本地） |
| 「是否接话」**判定** | 宿主与功能融合层 | angel_heart（不可用时回退本地判定） |
| 情绪与好感度的**写入** | Self Learning 本地库 | 仍由本地写入，协作只影响读取口径 |
| 排行榜 / 分布 / 历史等聚合数据 | Self Learning 本地库 | 仍为本地（契约不提供全量聚合） |

## 2. 服务契约

两个服务都由提供方在各自仓库 `initialize()` 中通过
`ctx.service.provide((ContractProtocol, Implementation))` 注册，参数与返回值必须
是 JSON 兼容数据（字符串、数字、布尔、None、列表、字符串键的字典）。

### emotionai_pro —— `emotion-state`

```python
@service_contract("emotion-state")
class EmotionStateService(Protocol):
    async def get_affection(
        self, user_id: str, *, group_id: str = ""
    ) -> dict[str, object]:
        """返回该用户的好感度快照。

        返回键（至少提供 affection_level 与 max_affection）：
            affection_level: int   好感度分值
            max_affection:   int   分值上限
            rank:            str   排名描述（可选）
            intimacy:        int   亲密度（可选）
            stage:           str   关系阶段（可选）
        """

    async def get_mood(self, *, group_id: str = "") -> dict[str, object]:
        """返回 Bot 当前情绪快照。

        返回键：
            type:        str   情绪类别
            intensity:   float 强度 0..1（可选）
            description: str   描述（可选）
        """
```

### angel_heart —— `reply-judge`

```python
@service_contract("reply-judge")
class ReplyJudgeService(Protocol):
    async def judge_reply(
        self, *, group_id: str, user_id: str, message: str, is_group: bool
    ) -> dict[str, object]:
        """判断这条消息是否值得 Bot 回应。

        返回键：
            should_reply:  bool   是否回复
            reply_target:  str    回复目标（可选）
            reply_strategy: str   策略概述（可选）
            reason:        str    判断理由（可选）
            confidence:    float  置信度 0..1（可选）

        没有把握时不返回 should_reply（空字典），调用方据此回退本地判断。
        """
```

### 契约稳定性约定

- 服务 ID 必须是小写 kebab-case（`emotion-state` / `reply-judge`），
  `echo_me` / `EchoMe` 这类 ID 会被宿主拒绝。
- 返回值是**标准化快照**，不是协作方的内部原始结构：消费方只认
  `affection_level` / `max_affection` / `intimacy` / `stage` 与
  `type` / `intensity` / `description`。
- 消费侧对键名做了容错（`favor` / `value` / `score` 等同义键也能识别），
  但建议按上面的键名返回，避免歧义。
- 消费方**不 import 协作方模块，也不读协作方的 JSON 数据文件**；
  一切经由 AstrBot 的进程内服务注册表。

## 3. 配置

配置位置：**「功能融合」模块**（`_conf_schema.json` 的 `Integration_Settings` 组）下的协作配置项，
与 LivingMemory / Group Chat Plus / LivingHello 的耦合开关同组展示；不再单开顶级配置组。
`_conf_schema.json` 仍是单一事实源。

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `enable_emotion_delegation` | `false` | 把情绪与好感度读取委托给 emotionai_pro |
| `emotion_service_provider` | `""` | emotionai_pro 插件 ID，格式 `作者/插件名` |
| `emotion_service_id` | `emotion-state` | 情绪服务 ID（小写 kebab-case） |
| `enable_reply_judge_delegation` | `false` | 把「是否接话」委托给 angel_heart |
| `reply_judge_service_provider` | `""` | angel_heart 插件 ID，格式 `作者/插件名` |
| `reply_judge_service_id` | `reply-judge` | 回复判断服务 ID（小写 kebab-case） |
| `collaboration_fallback_timeout` | `3` | 协作调用超时（秒），超时即回退本地 |

两项委托**默认关闭**。关闭时本插件的好感度、情绪与回复判断完全走本地逻辑，
与未引入协作时行为一致：`enable_affection_system`、`include_affection_info`、
`include_mood_info` 的含义与效果都不变。

开启后 `enable_affection_system` 仍作为「是否启用好感度功能」的总开关，
不再决定数据来源；`include_affection_info` / `include_mood_info` 仍决定
是否把这两类信息注入提示词。

> 兼容：旧配置组 `Cross_Plugin_Delegation_Settings` 与旧字段
> `delegation_service_timeout` 仍会被读取，升级不会丢失开关状态。

## 4. 读取点

所有情绪/好感度读取都经由 `services/integration/delegation/reader.py` 的
`EmotionStateReader`：委托优先、本地兜底，读取器本身不抛异常。

| 读取点 | 位置 | 协作开启后 |
| --- | --- | --- |
| 提示词注入 | `services/social/social_context_injector.py` | 好感度与情绪取协作方快照 |
| `/好感度` 命令 | `services/commands/handlers.py` | 单用户好感度与当前情绪取协作方快照 |
| 好感度只读查询（LLM 工具） | `affection_query.py` | 单用户查询取协作方快照 |
| 情绪面板 | `webui/services/emotion_board_service.py` | 追加 `collaboration` 区块（开关、绑定状态、协作方心情） |
| 好感度分析门控 | `main.py::_process_affection` | 先问 angel_heart 这条消息是否值得回应 |

刻意留在本地的读取点：排行榜、分布、历史趋势、群组总好感度等聚合数据。
协作契约只提供单用户与全局心情查询，聚合统计留在本地可以避免把协作方的
内部结构耦合进本插件。

## 5. 时序

### 场景 A：消息到达 → 学习 → 注入 LLM 请求

```mermaid
sequenceDiagram
    participant U as 用户消息
    participant SL as Self Learning
    participant EA as emotionai_pro
    participant AH as angel_heart
    participant LLM as 主模型
    U->>SL: on_message
    SL->>SL: 采集消息 / 表达学习 / 黑话学习（不受协作影响）
    SL->>AH: judge_reply（仅未开启时跳过）
    AH-->>SL: {"should_reply": bool}
    SL->>SL: 门控好感度分析（未开启时沿用本地判定）
    U->>SL: on_llm_request
    SL->>EA: get_affection / get_mood
    EA-->>SL: 好感度与情绪快照
    SL->>LLM: 注入社交上下文（协作方快照 + 本地学习产物）
```

### 场景 B：angel_heart 自身收到消息 → 秘书决策 → 助理回复

angel_heart 的内部流程完全独立，不受 Self Learning 的协作开关影响。
若它的决策需要情绪数据（例如「当前用户好感度低时降低接话概率」），
可以反向消费 emotionai_pro 的 `emotion-state`：

```python
service = await ctx.service.require(
    plugin_id="foorgange/astrbot_plugin_emotionai_pro",
    service_id="emotion-state",
    timeout=3,
)
snapshot = await service.get_affection(user_id, group_id=group_id)
```

这条侧向路径复用同一份契约，不需要新增服务 ID；本仓库只负责保证契约形状
稳定，不强制 angel_heart 立即接入。

### 场景 C：服务不可用 / 超时

```mermaid
sequenceDiagram
    participant SL as Self Learning
    participant S as 协作方服务
    SL->>S: require / 调用方法
    S--xSL: ServiceUnavailableError / TimeoutError / 异常
    SL->>SL: 记录日志（服务 ID + 插件 ID + 异常摘要）
    SL->>SL: 回退本地逻辑，主链路不受影响
    Note over SL,S: 连续失败达阈值后进入冷却，冷却期内直接回退本地
```

## 6. 降级与熔断

下列情况一律回退本地逻辑，不抛异常、不中断主流程：

- 协作方未安装、未启用或服务 ID 不匹配
- 服务调用超时（默认 3 秒，由 `collaboration_fallback_timeout` 控制）
- 协作方方法抛异常
- 协作方返回的数据无法识别（例如缺少 `should_reply`）

日志形如：

```text
[服务委托] 服务调用超时：service=kawayiyokami/astrbot_plugin_angel_heart:reply-judge method=judge_reply timeout=3.0s
[服务委托] 连续失败 3 次，进入冷却：service=foorgange/astrbot_plugin_emotionai_pro:emotion-state reason=调用超时（3.0s） cooldown=30.0s（冷却期内直接回退本地）
```

熔断：连续失败 3 次后进入 30 秒冷却，冷却期内不再调用协作方，直接回退本地；
任一次调用成功即清零计数并退出冷却。协作状态（开关、提供方、绑定状态、
降级标记、最近错误）通过 `ServiceDelegationHost.status()` 暴露给情绪面板与日志。

## 7. 实现索引

| 文件 | 职责 |
| --- | --- |
| `collab/emotion_state.py` | emotion-state 消费端契约与归一化 |
| `collab/reply_judge.py` | reply-judge 消费端契约与归一化 |
| `collab/contracts/<service-id>/__init__.pyi` | 契约类型存根（可复制给协作方） |
| `services/integration/delegation/base.py` | 句柄获取、带超时调用、熔断 |
| `services/integration/delegation/components.py` | 动态 `@requires_services` 组件 |
| `services/integration/delegation/emotion.py` | 情绪/好感度委托网关 |
| `services/integration/delegation/reply.py` | 回复判断委托网关 |
| `services/integration/delegation/reader.py` | 委托优先、本地兜底的统一读取器 |
| `services/integration/delegation/status.py` | 协作状态快照 |
| `services/integration/delegation/host.py` | 配置解析、组件装配、状态上报 |

## 8. 扩展点

- **反向协作**：Self Learning 对外提供 `learning-context` 服务（已审核风格示例与
  黑话）。emotionai_pro 若要用风格示例校准情绪表达，可消费该服务；
  契约形状见 `contract/learning-context/__init__.pyi`。
- **新增协作方**：在 `collab/` 增加契约模块与 `.pyi` 存根，在
  `services/integration/delegation/` 增加对应委托网关与读取点接线，
  再在 `Integration_Settings` 增加开关即可；宿主侧无需改动。

## 9. 验证

```bash
python -m pytest tests/unit/test_service_delegation.py \
    tests/unit/test_collaboration_readpoints.py \
    tests/unit/test_conf_schema_validity.py -o addopts=""
```

- `test_service_delegation.py`：契约归一化、关闭回归、委托正常、服务不可用回退。
- `test_collaboration_readpoints.py`：统一读取器、`/好感度` 命令、协作状态快照、
  熔断、旧配置兼容、禁止直连协作方内部实现。
- `test_conf_schema_validity.py`：`_conf_schema.json` 结构合法性（宿主加载期会
  因缺 `type` 直接失败）。
