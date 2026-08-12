from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic_ai.exceptions import AgentRunError, UsageLimitExceeded

from backend.app.controlled_macro_agent import answer_single_fact_question
from backend.app.controlled_risk_agent import answer_macro_risk_question
from backend.app.grounded_macro_agent import answer_grounded_question
from backend.app.research_harness import (
    ResearchHarness,
    ResearchHarnessContractError,
    ResearchHandlers,
)
from backend.app.fact_audit import FactAuditCode, FactAuditError
from backend.app.schemas import ChatRequest, ChatResponse
from backend.app.services.query_planner import (
    ReportSelectionRequiredError,
)
from backend.app.version_comparison import (
    answer_global_growth_version_comparison,
)
from backend.app.services.global_growth_errors import (
    GlobalGrowthEvidenceUnavailableError,
)
import psycopg
from psycopg_pool import PoolTimeout
from backend.app.services.report_search import DatabaseSettings, ReportSearchService
from backend.app.services.database_pool import (
    close_database_connection_pool,
    get_database_connection_pool,
)
from backend.app.schemas import ReportCatalogItem, ReportCatalogResponse
from backend.app.services.model_status import (
    EmbeddingModelInitializationError,
    get_embedding_model_status,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Start one lazy shared pool and close it cleanly on process shutdown."""

    get_database_connection_pool(DatabaseSettings())
    try:
        yield
    finally:
        close_database_connection_pool()


app = FastAPI(
    title="Global Macro Research Assistant",
    version="0.1.0",
    description="基于公开、可追溯宏观资料的全球宏观研究助手。",
    lifespan=lifespan,
)

# 前端开发服务器与后端运行在不同端口时，浏览器会执行同源策略检查。
# 这里只放行本机 Next.js 开发地址；生产环境应替换为实际前端域名。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

@app.get("/api/v1/health")
async def health_check() -> dict[str, str]:
    """确认后端服务是否正常运行。"""
    model_status = get_embedding_model_status()
    return {
        "status": "ok",
        "service": "global-macro-research-assistant",
        "embedding_model": model_status["status"] or "unknown",
    }

@app.get("/api/v1/health/ready")
async def readiness_check() -> dict[str, str]:
    """
    检查研究服务是否已就绪。

    与 /health 不同：这里会实际连接 PostgreSQL 并执行 SELECT 1。
    """
    try:
        settings = DatabaseSettings()

        with get_database_connection_pool(settings).connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1;")
                cursor.fetchone()

    except (psycopg.OperationalError, PoolTimeout) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "research_database_unavailable",
                "message": (
                    "研究数据库暂不可用。请确认 Docker Desktop 已启动，"
                    "并运行 docker compose up -d。"
                ),
            },
        ) from exc

    model_status = get_embedding_model_status()

    if model_status["status"] == "failed":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "embedding_model_unavailable",
                "message": (
                    "本地检索模型加载失败。请检查 CUDA、显存和模型缓存后重试。"
                ),
            },
        )

    return {
        "status": "ok" if model_status["status"] == "ready" else "degraded",
        "service": "global-macro-research-assistant",
        "database": "ok",
        "embedding_model": model_status["status"] or "unknown",
    }


@app.get("/api/v1/reports", response_model=ReportCatalogResponse)
async def list_reports() -> ReportCatalogResponse:
    """返回数据库中的实时报告目录，供前端展示和后续筛选使用。"""
    try:
        reports = ReportSearchService(DatabaseSettings()).list_reports()
    except (psycopg.OperationalError, PoolTimeout) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "research_database_unavailable",
                "message": "研究数据库暂不可用，请确认 Docker PostgreSQL 已启动。",
            },
        ) from exc

    return ReportCatalogResponse(
        report_count=len(reports),
        reports=[
            ReportCatalogItem(
                id=report.id,
                institution=report.institution,
                report_series=report.report_series,
                title=report.title,
                report_version=report.report_version,
                published_on=report.published_on,
                source_url=report.source_url,
                chunk_count=report.chunk_count,
            )
            for report in reports
        ],
    )

@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """调用宏观研究 Agent 回答问题。"""
    try:
        harness = ResearchHarness(
            ResearchHandlers(
                comparison=answer_global_growth_version_comparison,
                risk=answer_macro_risk_question,
                single_fact=answer_single_fact_question,
                grounded=answer_grounded_question,
            )
        )
        return await harness.run(request.question)
    except EmbeddingModelInitializationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "embedding_model_unavailable",
                "message": (
                    "本地检索模型加载失败。请检查 CUDA、显存和模型缓存后重试。"
                ),
            },
        ) from exc
    except ReportSelectionRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "report_selection_required",
                "message": str(exc),
            },
        ) from exc
    except GlobalGrowthEvidenceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "comparison_evidence_unavailable",
                "message": (
                    "没有检索到足以完成版本比较的确定性增长预测表格，"
                    "请检查报告版本或稍后重试。"
                ),
            },
        ) from exc
    except (psycopg.OperationalError, PoolTimeout) as exc:
        # 数据库是 RAG 检索的必要依赖。连接失败时，
        # 返回稳定、可供前端识别的错误，而不暴露数据库堆栈。
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "research_database_unavailable",
                "message": (
                    "研究数据库暂不可用。请确认 Docker Desktop 已启动，"
                    "并运行 docker compose up -d 后重试。"
                ),
            },
        ) from exc     
    except UsageLimitExceeded as exc:
        # 不把 Agent 内部异常、堆栈或预算细节暴露给最终用户。
        # 503 表示当前服务无法在既定资源预算内完成这次研究请求。
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "agent_budget_exceeded",
                "message":"本次研究步骤超过系统预算。请缩小问题范围后重试。",
            },
        ) from exc
    except ResearchHarnessContractError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "agent_output_contract_violation",
                "message": "研究模型返回的结构不符合系统契约，请稍后重试。",
            },
        ) from exc
    except FactAuditError as exc:
        status_code = (
            status.HTTP_422_UNPROCESSABLE_ENTITY
            if exc.code
            in {
                FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE,
                FactAuditCode.RISK_EVIDENCE_UNAVAILABLE,
            }
            else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        messages = {
            FactAuditCode.EVIDENCE_FACT_MISMATCH: (
                "检索证据与确定性事实不一致，系统已停止生成该回答。"
            ),
            FactAuditCode.COMPARISON_EVIDENCE_INCOMPLETE: (
                "没有足够且一致的证据完成版本比较，请检查报告版本后重试。"
            ),
            FactAuditCode.RISK_EVIDENCE_UNAVAILABLE: (
                "没有足够且一致的证据完成宏观风险分析，请缩小报告范围后重试。"
            ),
        }
        raise HTTPException(
            status_code=status_code,
            detail={"code": exc.code.value, "message": messages[exc.code]},
        ) from exc
    except AgentRunError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "model_service_unavailable",
                "message": "研究模型暂时不可用，请稍后重试。",
            },
        ) from exc
