# Contributing

感谢关注 Global Macro Research Assistant。项目目前处于 `v0.1.0` 开源准备阶段，欢迎围绕可复现入库、证据可追溯检索、研究工作台和测试质量提出改进。

## 开始之前

请先阅读：

- [README.md](README.md)：安装、启动、数据和测试；
- [AGENTS.md](AGENTS.md)：仓库级开发协议；
- [doc/ARCHITECTURE.md](doc/ARCHITECTURE.md)：系统边界和数据流；
- [SECURITY.md](SECURITY.md)：密钥、报告资料和安全问题处理。

当前项目依赖 Conda 环境 `global-macro-rag`、Docker PostgreSQL 和前端 npm 依赖。可用 `environment.yml` 重建当前 Windows/Python 3.12 环境；CI 使用 `requirements-ci.txt`。

## 分支与提交

`main` 表示经过验证的稳定主线。建议为每个独立变更创建短分支：

```text
feat/<name>       新功能
fix/<name>        缺陷修复
test/<name>       测试和评测
docs/<name>       文档
refactor/<name>   重构
```

提交使用清晰的 Conventional Commits 风格，例如：

```text
feat: add report catalog endpoint
fix: reject ambiguous report versions
test: cover report identity filters
docs: update open source setup guide
```

提交前检查：

```powershell
git status
git diff
git diff --cached
```

## 修改边界

- 新增 API 时，同时更新 Pydantic schema、后端测试、前端类型/调用逻辑和相关文档；
- 涉及数据库结构时，新增编号迁移，不修改已应用迁移；
- 通过统一 `ingestion.run_pdf_ingestion` 处理报告，不绕过编排器直接写数据库；
- 需要报告证据的回答必须经过受控检索，不能让 Agent 绕过检索自由回答；
- 数值计算、百分点变化和版本比较优先使用确定性代码；
- 不提交 `.env`、API Key、密码、私钥、PDF、模型缓存、数据库备份、构建产物和评测结果；
- 公开报告正文及派生全文数据不能因为来源公开就自动视为可再分发。
- 报告来源、哈希和资料边界必须同步记录在 [doc/DATA_SOURCES.md](doc/DATA_SOURCES.md)。

## 本地验证

按变更范围执行适用检查。核心后端检查：

```powershell
conda activate global-macro-rag
python -m pytest tests -q
python -m compileall backend ingestion scripts
```

前端检查：

```powershell
cd frontend
npm run lint
npm run build
```

涉及真实 PostgreSQL、pgvector、报告或重复入库时，还应说明 Docker 状态并执行：

```powershell
python scripts/verify_corpus_ingestion.py --repeat 2
```

真实数据库检索测试默认跳过；准备好 Docker 和本地语料后，设置 `RUN_INTEGRATION_TESTS=1` 再运行 `tests/test_report_search_integration.py`。

涉及小型评测时，先运行 `--validate-only`，再说明真实模型运行的模型、代码版本、语料快照、结果和外部依赖。普通单元测试不应要求真实 DeepSeek。

## Pull Request 要求

Pull Request 描述至少包含：

1. 修改了什么，以及解决了哪个问题；
2. 运行过哪些命令，结果是什么；
3. 是否影响 API、数据库迁移、报告语料、前端行为或数据权限；
4. 已知限制、未验证部分和后续工作；
5. 若包含报告或外部资料，说明来源和许可边界。

请保持变更范围小而完整。不要在同一个 PR 中混入无关格式化、密钥、PDF 或本地运行状态文件。

## 许可证说明

项目代码采用 [MIT License](LICENSE)。贡献代码时应保留现有版权和许可证文件；MIT License 不会自动授予外部报告 PDF、报告正文或其他第三方资料的再分发权，涉及这些资料时必须单独确认来源许可。
