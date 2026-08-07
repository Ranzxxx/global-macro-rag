# Open Source Readiness

本文档记录项目从个人本地作品走向可复现开源版本前的状态。它不是法律意见，也不代表外部报告资料可以自由再分发。

状态更新时间：2026-08-07。

## 当前结论

核心 RAG 链路、当前 9 份报告的批量入库验证、15 条小型评测、前端研究工作台和基础开发文档已经形成可审查的第一版。`v0.1.0` 已打 tag、发布 GitHub Release，仓库已公开；它仍然是学习和技术验证版本，不是生产级研究服务。

## 已完成

- [x] `main` 与 `origin/main` 已同步，核心功能和前端研究体验已合并到主线；
- [x] 根目录 README、贡献指南、安全说明和环境变量示例已补齐；
- [x] 前端 README 已替换为项目专用的运行和职责说明；
- [x] 当前 9 份报告、4062 个 chunk 和 4062 个 embedding 已完成本地验证；
- [x] `scripts/verify_corpus_ingestion.py --repeat 2` 已验证两轮共 18 次重复检查均安全跳过，数据库快照和 ingestion_runs 审计一致；
- [x] `python -m pytest tests -q` 已通过 `31 passed, 1 skipped`；显式开启 `RUN_INTEGRATION_TESTS=1` 后，数据库集成测试 `1 passed`；
- [x] 前端 `npm run lint` 和 `npm run build` 已通过；
- [x] GitHub Actions 在干净的 Ubuntu/Node 环境完成后端编译、测试和前端 lint/build；
- [x] 15 条评测问题和 9 份报告快照可通过 `--validate-only` 校验；
- [x] 修复后的代表性真实 DeepSeek 单事实、版本比较和宏观风险链路通过 `3/3`。

## `v0.1.0` 发布完成情况

- [x] 选择并添加 MIT License 和版权信息；
- [x] 导出当前 Windows/Python 3.12 Conda 环境，并提供 CI 专用版本固定依赖文件；
- [x] 增加 GitHub Actions，覆盖 Python 测试、编译检查和前端 lint/build；
- [x] 在 `doc/DATA_SOURCES.md` 中明确 9 份报告的官方来源、哈希、下载方式和不可提交 PDF 的原因；
- [x] 用干净 CI 环境验证依赖安装、编译、测试和前端构建；真实 PostgreSQL、DeepSeek 和 9 份报告仍按本地准备流程执行；
- [x] 已创建 `v0.1.0` tag、GitHub Release，并完成公开前后的仓库审计；
- [x] 明确后端 `conversation_id`、真正的多轮上下文不作为本次 `v0.1.0` 必需能力，列入后续版本。

## 当前已知限制

| 范围 | 当前状态 | 影响 |
| --- | --- | --- |
| 后端会话 | `/api/v1/chat` 尚未接收 `conversation_id` | 前端历史不能让 Agent 自动获得多轮上下文 |
| 浏览器历史 | 仅保存在当前 origin 的 `localStorage` | 换浏览器、清理站点数据或换设备后不会同步 |
| 身份与权限 | 尚未实现登录和公共/私有资料隔离 | 不适合多用户私有资料场景 |
| 语料分发 | PDF 不进入 Git，依赖官方来源重新准备 | 全新克隆不能仅靠 Git 文件恢复全部原始语料 |
| Python 依赖 | `environment.yml` 锁定当前 Windows/Python 3.12 Conda 导出；`requirements-ci.txt` 固定 CI 安装集 | 其他操作系统仍需单独验证；模型栈可能需要平台专用 wheel |
| CI | `.github/workflows/ci.yml` 已建立 | CI 不启动 PostgreSQL、不调用 DeepSeek、不执行真实语料评测 |
| 本地课程目录 | `learning/` 保持本地忽略；课程测试在公开克隆中通过 `importorskip` 跳过 | 公共仓库只覆盖产品代码和产品测试，不包含个人课程练习 |
| 许可证 | `LICENSE` 已添加 MIT License，版权署名为 `Ranzxxx` | 项目代码可按 MIT 条款使用；外部报告资料仍需单独确认许可 |

## 发布后的优先顺序

1. 为后端 `conversation_id` 和真正的多轮上下文补齐契约、测试和迁移方案；
2. 重复运行 15 条评测，记录真实 DeepSeek 的稳定通过率；
3. 再推进区域路线、私有资料权限隔离和部署自动化。

## MIT License 的适用范围

MIT License 适用于项目作者拥有版权的源代码和项目文档。仓库中的外部宏观报告、PDF、报告正文、第三方模型或其他受原作者权利保护的资料，不会因为仓库采用 MIT 就自动变成 MIT 许可；这些资料仍按照各自来源的许可、访问条款和再分发限制处理。
