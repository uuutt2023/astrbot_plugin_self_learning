"""`_conf_schema.json` 合法性回归测试。

宿主 AstrBot 在加载插件时会用 `AstrBotConfig._config_schema_to_default_config()`
把 schema 转成默认配置，该函数对**每一层**的每个节点直接读 `v["type"]`，
并且 `type` 必须是受支持的类型、`object` 必须带 `items`。任何一个节点缺
`type` 都会在插件加载阶段抛 `KeyError: 'type'`，表现为「安装插件失败」。

本测试复刻宿主算法，避免这类问题只在真实安装时才暴露。
"""

import json
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = PACKAGE_ROOT / "_conf_schema.json"

# 与宿主 DEFAULT_VALUE_MAP 保持一致
SUPPORTED_TYPES = {
    "string", "text", "int", "integer", "float",
    "bool", "boolean", "object", "list", "template_list", "dict",
}


def _load_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _collect_problems(schema, path=""):
    """复刻宿主算法，返回所有不合规节点。"""
    problems = []
    for key, node in schema.items():
        node_path = f"{path}.{key}" if path else key
        if not isinstance(node, dict):
            problems.append(f"{node_path}: 节点不是对象")
            continue
        if "type" not in node:
            problems.append(f"{node_path}: 缺少 type 字段（宿主会抛 KeyError）")
            continue
        if node["type"] not in SUPPORTED_TYPES:
            problems.append(f"{node_path}: 不受支持的 type={node['type']}")
            continue
        if node["type"] == "object":
            if "items" not in node:
                problems.append(f"{node_path}: type=object 但缺少 items")
            else:
                problems.extend(_collect_problems(node["items"], node_path))
    return problems


def test_every_schema_node_declares_supported_type():
    """每个分组与配置项都必须声明受支持的 type，否则插件无法加载。"""
    problems = _collect_problems(_load_schema())
    assert not problems, "schema 不合法:\n" + "\n".join(problems)


def test_object_groups_have_items():
    """type=object 的分组必须带 items。"""
    schema = _load_schema()
    missing = [
        name
        for name, node in schema.items()
        if isinstance(node, dict) and node.get("type") == "object" and "items" not in node
    ]
    assert not missing, f"缺少 items 的分组: {missing}"


def test_delegation_group_is_declared_as_object():
    """功能融合分组必须完整声明（协作项也挂在其中，曾因缺 type 导致安装失败）。"""
    group = _load_schema()["Integration_Settings"]
    assert group["type"] == "object"
    assert "items" in group
    for key in (
        "enable_emotion_delegation",
        "emotion_service_provider",
        "emotion_service_id",
        "enable_reply_judge_delegation",
        "reply_judge_service_provider",
        "reply_judge_service_id",
        "collaboration_fallback_timeout",
    ):
        assert key in group["items"], f"缺少配置项 {key}"
        assert "type" in group["items"][key], f"{key} 缺少 type"


def test_throttle_group_is_declared_as_object():
    """学习节流分组同样必须完整声明。"""
    group = _load_schema()["Learning_Throttle_Settings"]
    assert group["type"] == "object"
    for key in (
        "enable_learning_telemetry_batching",
        "learning_batch_window_seconds",
        "learning_batch_max_keys",
        "learning_max_concurrent_tasks",
    ):
        assert key in group["items"], f"缺少配置项 {key}"
        assert "type" in group["items"][key], f"{key} 缺少 type"


def test_i18n_entries_do_not_reference_unknown_keys():
    """i18n 里出现的分组与配置项必须在 schema 中存在，避免面板漂移。"""
    schema = _load_schema()
    for name in ("zh-CN", "en-US"):
        path = PACKAGE_ROOT / ".astrbot-plugin" / "i18n" / f"{name}.json"
        if not path.exists():
            continue
        config_i18n = json.loads(path.read_text(encoding="utf-8")).get("config", {})
        for group_name, group in config_i18n.items():
            assert group_name in schema, f"{name}: i18n 分组 {group_name} 不在 schema 中"
            items = schema[group_name].get("items", {})
            for key in group:
                if key in ("description", "hint"):
                    continue
                assert key in items, f"{name}: i18n 配置项 {group_name}.{key} 不在 schema 中"
