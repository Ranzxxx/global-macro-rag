# Changelog

## v0.1.0 — 2026-08-07

首个面向公开协作的学习与技术验证版本。

- 稳定全球宏观报告 RAG 核心链路：全文、向量和 RRF 混合检索；
- 固定当前 9 份官方报告语料边界，并验证 4062 个 chunk 与 embedding；
- 完成 15 条自动化评测、真实 DeepSeek 第一轮基线和代表性链路复核；
- 提供前端研究工作台、来源引用、版本比较和本地会话管理；
- 提供 MIT License、Conda 环境导出、CI、贡献指南和安全说明；
- 不在公开仓库分发第三方报告 PDF、逐页文本、chunk、embedding、数据库备份或原始评测输出。

已知限制：后端尚未支持 `conversation_id` 多轮上下文、用户登录和私有资料权限隔离；CI 不启动真实 PostgreSQL、DeepSeek 或完整报告语料。详见 [README](README.md)、[开源准备清单](doc/OPEN_SOURCE_READINESS.md) 和 [资料边界](doc/DATA_SOURCES.md)。
