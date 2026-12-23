# self_learning 测试文件清理清单

本清单记录本仓库在协作分支统一过程中移除的测试文件。文件内容可从 git 历史恢复（协作分支重命名前的提交）。

| 原文件 | 原测试目标 | 移除原因 |
| --- | --- | --- |
| `tests/integration/test_auth_blueprint.py` | Integration tests for Authentication Blueprint | 与三插件协作无关（Integration tests for Authentication Blueprint） |
| `tests/integration/test_config_blueprint.py` | Integration tests for config blueprint routes. | 与三插件协作无关（Integration tests for config blueprint routes.） |
| `tests/integration/test_config_dependency_install.py` | Integration tests for manual dependency installation endpoint. | 与三插件协作无关（Integration tests for manual dependency installation endpoint.） |
| `tests/integration/test_graph_blueprint.py` | Integration tests for dashboard graph routes. | 与三插件协作无关（Integration tests for dashboard graph routes.） |
| `tests/integration/test_hub_blueprint.py` | Integration tests for the Self Learning Hub API. | 与三插件协作无关（Integration tests for the Self Learning Hub API.） |
| `tests/integration/test_jargon_blueprint.py` | Integration tests for jargon dashboard routes. | 与三插件协作无关（Integration tests for jargon dashboard routes.） |
| `tests/integration/test_learning_content_blueprint.py` | Integration tests for learning-content dashboard routes. | 与三插件协作无关（Integration tests for learning-content dashboard routes.） |
| `tests/integration/test_metrics_blueprint.py` | Integration tests for metrics blueprint routes. | 与三插件协作无关（Integration tests for metrics blueprint routes.） |
| `tests/integration/test_metrics_service_endpoints.py` | Integration tests for MetricsService-backed metrics endpoints. | 与三插件协作无关（Integration tests for MetricsService-backed metrics endpoints.） |
| `tests/integration/test_monitoring_health_runtime.py` | 运行监控蓝图：健康检查附带运行态（数据库降级标记）。 | 与三插件协作无关（运行监控蓝图：健康检查附带运行态（数据库降级标记）。） |
| `tests/integration/test_package_imports.py` | Package-path import coverage for AstrBot plugin loading. | 与三插件协作无关（Package-path import coverage for AstrBot plugin loading.） |
| `tests/integration/test_qq_chat_history_integration_routes.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/integration/test_shadow_mode_routes.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/integration/test_webui_static_assets.py` | Regression tests for bundled WebUI frontend assets. | 与三插件协作无关（Regression tests for bundled WebUI frontend assets.） |
| `tests/integration/test_worldbook_integration_routes.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_admin_facade_cleanup.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_auth_service.py` | Unit tests for optional WebUI password authentication. | 与三插件协作无关（Unit tests for optional WebUI password authentication.） |
| `tests/unit/test_bug_report_github_issue.py` | Bug 反馈改为 GitHub issue 预填链接后的回归测试。 | 与三插件协作无关（Bug 反馈改为 GitHub issue 预填链接后的回归测试。） |
| `tests/unit/test_cache_manager.py` | Unit tests for CacheManager | 与三插件协作无关（Unit tests for CacheManager） |
| `tests/unit/test_command_passthrough_rag_cache.py` | Issue #254 / #253 回归测试：命令直接放行与 LightRAG LLM 响应缓存治理 | 与三插件协作无关（Issue #254 / #253 回归测试：命令直接放行与 LightRAG LLM 响应缓存治理） |
| `tests/unit/test_config_service.py` | Unit tests for ConfigService schema-driven settings. | 与三插件协作无关（Unit tests for ConfigService schema-driven settings.） |
| `tests/unit/test_constants.py` | Unit tests for constants module | 与三插件协作无关（Unit tests for constants module） |
| `tests/unit/test_data_management_service.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_database_engine.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_dialog_pair_verifier.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_exceptions.py` | Unit tests for custom exception hierarchy | 与三插件协作无关（Unit tests for custom exception hierarchy） |
| `tests/unit/test_forgetting_manager.py` | 回归测试：三阶段遗忘（ForgettingManager）的周期推进与治理操作。 | 与三插件协作无关（回归测试：三阶段遗忘（ForgettingManager）的周期推进与治理操作。） |
| `tests/unit/test_framework_compat.py` | AstrBot v4.29 plugin Pages→Views 改名的路由前缀门控测试。 | 与三插件协作无关（AstrBot v4.29 plugin Pages→Views 改名的路由前缀门控测试。） |
| `tests/unit/test_framework_llm_adapter.py` | Regression coverage for framework LLM provider lifecycle and role boundaries. | 与三插件协作无关（Regression coverage for framework LLM provider lifecycle and role boundaries.） |
| `tests/unit/test_frontend_builder.py` | frontend_builder 单元测试：产物检测、工具探测、降级路径。 | 与三插件协作无关（frontend_builder 单元测试：产物检测、工具探测、降级路径。） |
| `tests/unit/test_graph_service.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_guardrails_json_parsing.py` | Unit tests for GuardrailsManager JSON parsing / repair (issue #259) | 与三插件协作无关（Unit tests for GuardrailsManager JSON parsing / repair (issue #259)） |
| `tests/unit/test_guardrails_models.py` | Unit tests for Guardrails Pydantic validation models | 与三插件协作无关（Unit tests for Guardrails Pydantic validation models） |
| `tests/unit/test_guardrails_optional_import.py` | Optional Guardrails failures keep local structured validation available. | 与三插件协作无关（Optional Guardrails failures keep local structured validation available.） |
| `tests/unit/test_human_style_learning.py` | Style samples must describe human conversations, not the bot's own output. | 与三插件协作无关（Style samples must describe human conversations, not the bot's own output.） |
| `tests/unit/test_instrumentation_trace.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_interfaces.py` | Unit tests for core interfaces module | 与三插件协作无关（Unit tests for core interfaces module） |
| `tests/unit/test_jargon_import.py` | Unit tests for jargon batch import (keywords + explanations). | 与三插件协作无关（Unit tests for jargon batch import (keywords + explanations).） |
| `tests/unit/test_jargon_learning.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_jargon_query_service.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_jargon_service.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_jargon_statistical_filter_resilience.py` | 黑话统计预筛的健壮性回归：依赖缺失、内存上限、开关语义。 | 与三插件协作无关（黑话统计预筛的健壮性回归：依赖缺失、内存上限、开关语义。） |
| `tests/unit/test_jargon_web_definition.py` | 黑话联网释义补充（jargon_websearch_enabled）回归测试 | 与三插件协作无关（黑话联网释义补充（jargon_websearch_enabled）回归测试） |
| `tests/unit/test_json_utils.py` | Unit tests for JSON utilities module | 与三插件协作无关（Unit tests for JSON utilities module） |
| `tests/unit/test_learning_blacklist_filter.py` | 回归测试：学习黑名单在取数与采集层统一生效（issue #284）。 | 与三插件协作无关（回归测试：学习黑名单在取数与采集层统一生效（issue #284）。） |
| `tests/unit/test_learning_chain_regressions.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_learning_ignore_patterns.py` | Regression tests for user-configurable learning ignore regexes (issue #315). | 与三插件协作无关（Regression tests for user-configurable learning ignore regexes (issue #315).） |
| `tests/unit/test_learning_quality_monitor.py` | Unit tests for LearningQualityMonitor | 与三插件协作无关（Unit tests for LearningQualityMonitor） |
| `tests/unit/test_learning_scheduler.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_learning_scheduling.py` | Automatic scheduling must use the configuration after pending reads finish. | 与三插件协作无关（Automatic scheduling must use the configuration after pending reads finish.） |
| `tests/unit/test_learning_toggle_semantics.py` | Learning switches must gate automatic work without disabling manual work. | 与三插件协作无关（Learning switches must gate automatic work without disabling manual work.） |
| `tests/unit/test_local_guard.py` | 网络层访问守卫（local_guard）与 Hub loopback 限制的单元测试。 | 与三插件协作无关（网络层访问守卫（local_guard）与 Hub loopback 限制的单元测试。） |
| `tests/unit/test_maibot_learning_importer.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_maibot_quality_metrics.py` | MaiBot 增强质量指标的回归测试。 | 与三插件协作无关（MaiBot 增强质量指标的回归测试。） |
| `tests/unit/test_media_placeholder_filter.py` | Regression tests for media placeholder filtering. | 与三插件协作无关（Regression tests for media placeholder filtering.） |
| `tests/unit/test_memory_importance_scale.py` | 记忆库 importance 量纲（0-10 整数）与 create_memory 字段对齐的回归测试。 | 与三插件协作无关（记忆库 importance 量纲（0-10 整数）与 create_memory 字段对齐的回归测试。） |
| `tests/unit/test_metadata.py` | Regression coverage for AstrBot plugin metadata. | 与三插件协作无关（Regression coverage for AstrBot plugin metadata.） |
| `tests/unit/test_page_api_batches_persona.py` | 回归测试：内嵌插件页审查队列「最近学习批次」、人格学习页与表达学习页的桥接路由。 | 与三插件协作无关（回归测试：内嵌插件页审查队列「最近学习批次」、人格学习页与表达学习页的桥接路由。） |
| `tests/unit/test_page_api_container_binding.py` | 回归测试：内嵌插件页在 WebUI 服务容器未绑定时自愈（issue #283）。 | 与三插件协作无关（回归测试：内嵌插件页在 WebUI 服务容器未绑定时自愈（issue #283）。） |
| `tests/unit/test_page_api_dashboard_metrics.py` | 回归测试：内嵌插件页 dashboard 聚合与独立 WebUI 同口径（首页 / AI 巡检 / 运行监控）。 | 与三插件协作无关（回归测试：内嵌插件页 dashboard 聚合与独立 WebUI 同口径（首页 / AI 巡检 / 运行监控）。） |
| `tests/unit/test_page_api_data_bug_report.py` | 回归测试：内嵌插件页设置页「数据管理」与「Bug 反馈」的桥接路由。 | 与三插件协作无关（回归测试：内嵌插件页设置页「数据管理」与「Bug 反馈」的桥接路由。） |
| `tests/unit/test_page_api_jargon_import.py` | 回归测试：内嵌插件页 jargon/action 的 import_jargons 分支（issue #269）。 | 与三插件协作无关（回归测试：内嵌插件页 jargon/action 的 import_jargons 分支（issue #269）。） |
| `tests/unit/test_page_api_shadow_worldbook.py` | 回归测试：内嵌插件页影子模式与世界书导入端点。 | 与三插件协作无关（回归测试：内嵌插件页影子模式与世界书导入端点。） |
| `tests/unit/test_page_api_social_graph.py` | 回归测试：内嵌插件页图谱「社交关系」视图的桥接路由。 | 与三插件协作无关（回归测试：内嵌插件页图谱「社交关系」视图的桥接路由。） |
| `tests/unit/test_patterns.py` | Unit tests for core design patterns module | 与三插件协作无关（Unit tests for core design patterns module） |
| `tests/unit/test_persona_backup_service.py` | Unit tests for WebUI persona backup management service. | 与三插件协作无关（Unit tests for WebUI persona backup management service.） |
| `tests/unit/test_persona_group_origin_mapping.py` | 回归测试：group_id→unified_msg_origin 映射表必须覆盖 PersonaManagerService 内层的 PersonaUpdater（issue #305）。 | 与三插件协作无关（回归测试：group_id→unified_msg_origin 映射表必须覆盖 PersonaManagerService 内层的 PersonaUpdater（issue #305）。） |
| `tests/unit/test_persona_review_service.py` | Unit tests for PersonaReviewService | 与三插件协作无关（Unit tests for PersonaReviewService） |
| `tests/unit/test_persona_selection.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_persona_service.py` | Unit tests for PersonaService | 与三插件协作无关（Unit tests for PersonaService） |
| `tests/unit/test_persona_updater_factory.py` | 回归测试：ComponentFactory 创建的人格更新器必须拿到数据库管理器。 | 与三插件协作无关（回归测试：ComponentFactory 创建的人格更新器必须拿到数据库管理器。） |
| `tests/unit/test_provider_registry_rebind.py` | Regression coverage for AstrBot provider registry cold-start handling. | 与三插件协作无关（Regression coverage for AstrBot provider registry cold-start handling.） |
| `tests/unit/test_qq_chat_history_importer.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_qq_filter.py` | Unit tests for message target filtering defaults. | 与三插件协作无关（Unit tests for message target filtering defaults.） |
| `tests/unit/test_relative_model_imports.py` | 回归测试：services/webui 子包内 models 相对导入的层级必须正确。 | 与三插件协作无关（回归测试：services/webui 子包内 models 相对导入的层级必须正确。） |
| `tests/unit/test_reply_locale.py` | Session-language reply rendering via AstrBot's Context.get_locale(). | 与三插件协作无关（Session-language reply rendering via AstrBot's Context.get_locale().） |
| `tests/unit/test_security_utils.py` | Unit tests for security utilities module | 与三插件协作无关（Unit tests for security utilities module） |
| `tests/unit/test_shadow_mode_service.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_sqlalchemy_db_manager_contract.py` | DomainRouter 人格审查/备份方法的调用契约。 | 与三插件协作无关（DomainRouter 人格审查/备份方法的调用契约。） |
| `tests/unit/test_style_approved_expression_context.py` | Prompt consumers only receive expression samples with an approved review. | 与三插件协作无关（Prompt consumers only receive expression samples with an approved review.） |
| `tests/unit/test_style_context_routing.py` | Persona-side expression extraction must retain original conversation boundaries. | 与三插件协作无关（Persona-side expression extraction must retain original conversation boundaries.） |
| `tests/unit/test_style_learning_statistics.py` | Style counters count saved human expression samples independently of reviews. | 与三插件协作无关（Style counters count saved human expression samples independently of reviews.） |
| `tests/unit/test_style_prompt_security.py` | Style prompts use quoted examples and exclude bot-directed source messages. | 与三插件协作无关（Style prompts use quoted examples and exclude bot-directed source messages.） |
| `tests/unit/test_text_utils.py` | clean_db_text / truncate_for_db 数据库文本安全回归（issue #273）。 | 与三插件协作无关（clean_db_text / truncate_for_db 数据库文本安全回归（issue #273）。） |
| `tests/unit/test_tiered_learning_trigger.py` | Unit tests for TieredLearningTrigger | 与三插件协作无关（Unit tests for TieredLearningTrigger） |
| `tests/unit/test_webui_dependencies.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_webui_manager.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/unit/test_worldbook_importer.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |

合计移除 88 个测试文件。
