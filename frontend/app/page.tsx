"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import styles from "./page.module.css";

type Citation = {
  source_id: string;
  title: string;
  url: string;
  page_start: number | null;
  page_end: number | null;
  excerpt: string;
};

type ChatResponse = {
  answer: string;
  citations: Citation[];
  confidence: number;
  mode: "demo" | "grounded";
  comparison: GlobalGrowthComparison | null;
  risk_analysis: MacroRiskAnalysis | null;
  disclaimer: string;
};

type ResponseKind = "fact" | "comparison" | "risk";

type GlobalGrowthComparison = {
  forecast_year: number;
  older_report_version: string;
  older_value_percent: number;
  newer_report_version: string;
  newer_value_percent: number;
  change_percentage_points: number;
};

type MacroRiskItem = {
  category: string;
  risk: string;
  mechanism: string;
  potential_impact: string;
  source_ids: string[];
};

type MacroRiskAnalysis = {
  risks: MacroRiskItem[];
};

type ChatMessage =
  | { id: string; role: "user"; content: string }
  | { id: string; role: "assistant"; response: ChatResponse };

type RequestError = {
  code: string | null;
  message: string;
};

type EmbeddingModelStatus =
  | "not_loaded"
  | "loading"
  | "ready"
  | "failed"
  | "unknown";

type ReportCatalogItem = {
  id: number;
  institution: string;
  report_series: string;
  title: string;
  report_version: string;
  published_on: string | null;
  source_url: string;
  chunk_count: number;
};

type ReportCatalogResponse = {
  report_count: number;
  reports: ReportCatalogItem[];
};

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

const suggestions = [
  {
    label: "查询 2026-06 全球增长预测",
    question:
      "World Bank Global Economic Prospects 2026-06 版本的全球 GDP 增长预测是多少？",
  },
  {
    label: "比较两版全球增长预测",
    question:
      "比较 World Bank Global Economic Prospects 2026-01 和 2026-06 两版对 2026 年全球 GDP 增长的预测。",
  },
  {
    label: "了解 2026-06 主要风险",
    question:
      "World Bank Global Economic Prospects 2026-06 版本报告中提到的主要宏观风险是什么？",
  },
];

const loadingStages = [
  "检索报告证据",
  "校验引用与数值",
  "组织研究回答",
];

function renderAnswer(text: string) {
  return text.split(/(\*\*[^*]+\*\*)/).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={`${part}-${index}`}>{part.slice(2, -2)}</strong>;
    }

    return part;
  });
}

function getRequestError(detail: unknown): RequestError {
  if (typeof detail === "string") {
    return { code: null, message: detail };
  }

  if (
    detail &&
    typeof detail === "object" &&
    "message" in detail &&
    typeof detail.message === "string"
  ) {
    return {
      code:
        "code" in detail && typeof detail.code === "string"
          ? detail.code
          : null,
      message: detail.message,
    };
  }

  return {
    code: null,
    message: "暂时无法完成这次研究请求，请稍后重试。",
  };
}

function getResponseKind(response: ChatResponse): {
  kind: ResponseKind;
  label: string;
} {
  if (response.comparison) {
    return { kind: "comparison", label: "版本比较" };
  }

  if (response.risk_analysis) {
    return { kind: "risk", label: "宏观风险" };
  }

  return { kind: "fact", label: "单一事实" };
}

function formatChange(change: number): string {
  if (change > 0) {
    return `+${change.toFixed(1)} 个百分点`;
  }

  if (change < 0) {
    return `${change.toFixed(1)} 个百分点`;
  }

  return "0.0 个百分点";
}

function ComparisonCard({ comparison }: { comparison: GlobalGrowthComparison }) {
  const direction = comparison.change_percentage_points < 0 ? "下调" : comparison.change_percentage_points > 0 ? "上调" : "持平";

  return (
    <section className={styles.comparisonCard} aria-label="全球增长预测版本比较">
      <div className={styles.comparisonValue}>
        <span>{comparison.older_report_version} 版</span>
        <strong>{comparison.older_value_percent.toFixed(1)}%</strong>
      </div>
      <span className={styles.arrow} aria-hidden="true">→</span>
      <div className={styles.comparisonValue}>
        <span>{comparison.newer_report_version} 版</span>
        <strong>{comparison.newer_value_percent.toFixed(1)}%</strong>
      </div>
      <div className={styles.delta}>
        <span>{comparison.forecast_year} 年预测变化</span>
        <strong data-direction={direction}>{direction} {formatChange(comparison.change_percentage_points)}</strong>
      </div>
    </section>
  );
}

function RiskAnalysisCard({ analysis }: { analysis: MacroRiskAnalysis }) {
  return (
    <section className={styles.riskCard} aria-label="宏观风险分析">
      <div className={styles.riskCardHeading}>
        <span>结构化风险分析</span>
        <span>{analysis.risks.length} 项</span>
      </div>
      <ol className={styles.riskList}>
        {analysis.risks.map((risk, index) => (
          <li className={styles.riskItem} key={`${risk.category}-${index}`}>
            <div className={styles.riskItemHeading}>
              <span className={styles.riskIndex}>{index + 1}</span>
              <strong>{risk.category}</strong>
            </div>
            <p><b>风险：</b>{risk.risk}</p>
            <p><b>传导机制：</b>{risk.mechanism}</p>
            <p><b>潜在影响：</b>{risk.potential_impact}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}

function AssistantMessage({ response }: { response: ChatResponse }) {
  const [activeCitationId, setActiveCitationId] = useState<string | null>(null);
  const sourcesRef = useRef<HTMLDetailsElement>(null);
  const responseKind = getResponseKind(response);

  function focusCitation(sourceId: string) {
    setActiveCitationId(sourceId);
    sourcesRef.current?.setAttribute("open", "");

    window.requestAnimationFrame(() => {
      document
        .getElementById(`citation-${sourceId}`)
        ?.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  }

  return (
    <article className={`${styles.message} ${styles.assistantMessage}`}>
      <div className={styles.assistantHeading}>
        <span className={styles.assistantAvatar} aria-hidden="true">◈</span>
        <span>Global Macro Research Assistant</span>
        <span
          className={styles.responseType}
          data-kind={responseKind.kind}
        >
          {responseKind.label}
        </span>
      </div>

      <div className={styles.answerHeader}>
        <span className={styles.answerLabel}>核心结论</span>
        <span>{response.citations.length} 条可核查证据</span>
      </div>

      <p className={styles.answerText}>{renderAnswer(response.answer)}</p>

      {response.comparison && (
        <ComparisonCard comparison={response.comparison} />
      )}

      {response.risk_analysis && (
        <RiskAnalysisCard analysis={response.risk_analysis} />
      )}

      <div className={styles.answerMeta}>
        <span className={styles.groundedBadge}>
          {response.mode === "grounded"
            ? "已基于报告证据"
            : "课程演示数据"}
        </span>
        <span>置信度 {response.confidence.toFixed(2)}</span>
      </div>

      {response.citations.length > 0 && (
        <div className={styles.evidenceNav} aria-label="证据导航">
          <span className={styles.evidenceLabel}>快速查看证据</span>
          {response.citations.map((citation, index) => (
            <button
              className={styles.evidenceButton}
              aria-pressed={activeCitationId === citation.source_id}
              key={citation.source_id}
              onClick={() => focusCitation(citation.source_id)}
              type="button"
            >
              证据 {index + 1} · 第 {citation.page_start ?? "?"} 页
            </button>
          ))}
        </div>
      )}

      <details className={styles.sources} ref={sourcesRef}>
        <summary>查看来源与证据（{response.citations.length}）</summary>
        <div className={styles.sourceList}>
          {response.citations.map((citation, index) => (
            <a
              className={`${styles.sourceCard} ${
                activeCitationId === citation.source_id
                  ? styles.sourceCardActive
                  : ""
              }`}
              href={citation.url}
              id={`citation-${citation.source_id}`}
              key={citation.source_id}
              rel="noreferrer"
              target="_blank"
            >
              <div className={styles.sourceTopLine}>
                <span className={styles.sourceTitle}>
                  证据 {index + 1} · {citation.title}
                </span>
                <span>
                  第 {citation.page_start ?? "?"}
                  {citation.page_end !== citation.page_start &&
                    `–${citation.page_end ?? "?"}`} 页 ↗
                </span>
              </div>
              <p>{citation.excerpt}</p>
            </a>
          ))}
        </div>
      </details>

      <p className={styles.disclaimer}>{response.disclaimer}</p>
    </article>
  );
}

export default function Home() {
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [loadingStageIndex, setLoadingStageIndex] = useState(0);
  const [requestError, setRequestError] = useState<RequestError | null>(null);
  const [failedQuestion, setFailedQuestion] = useState("");
  const [embeddingModelStatus, setEmbeddingModelStatus] =
    useState<EmbeddingModelStatus>("unknown");
  const [reportCatalog, setReportCatalog] =
    useState<ReportCatalogResponse | null>(null);

  useEffect(() => {
    if (!isLoading) {
      return;
    }

    const stageTimer = window.setInterval(() => {
      setLoadingStageIndex((currentIndex) =>
        (currentIndex + 1) % loadingStages.length,
      );
    }, 1800);

    return () => window.clearInterval(stageTimer);
  }, [isLoading]);

  useEffect(() => {
    async function loadReadiness() {
      try {
        const response = await fetch(`${API_BASE_URL}/api/v1/health/ready`, {
          cache: "no-store",
        });
        const payload = (await response.json()) as {
          embedding_model?: EmbeddingModelStatus;
          detail?: { code?: string };
        };

        if (!response.ok) {
          setEmbeddingModelStatus(
            payload.detail?.code === "embedding_model_unavailable"
              ? "failed"
              : "unknown",
          );
          return;
        }

        setEmbeddingModelStatus(
          payload.embedding_model ?? "not_loaded",
        );
      } catch {
        setEmbeddingModelStatus("unknown");
      }
    }

    async function loadReportCatalog() {
      try {
        const response = await fetch(`${API_BASE_URL}/api/v1/reports`, {
          cache: "no-store",
        });

        if (!response.ok) {
          return;
        }

        const payload = (await response.json()) as ReportCatalogResponse;
        setReportCatalog(payload);
      } catch {
        // 目录读取失败不阻断聊天；下一次定时刷新会继续尝试。
      }
    }

    void loadReadiness();
    void loadReportCatalog();

    const refreshTimer = window.setInterval(() => {
      void loadReportCatalog();
    }, 30_000);

    return () => window.clearInterval(refreshTimer);
  }, []);

  async function sendQuestion(question: string, appendUserMessage: boolean) {
    if (!question || isLoading) {
      return;
    }

    if (appendUserMessage) {
      setMessages((currentMessages) => [
        ...currentMessages,
        { id: crypto.randomUUID(), role: "user", content: question },
      ]);
      setInput("");
    }

    setRequestError(null);
    setFailedQuestion("");
    if (embeddingModelStatus !== "ready") {
      setEmbeddingModelStatus("loading");
    }
    setLoadingStageIndex(0);
    setIsLoading(true);

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });

      const payload = (await response.json()) as ChatResponse & {
        detail?: unknown;
      };

      if (!response.ok) {
        const requestError = getRequestError(payload.detail);
        setRequestError(requestError);
        setFailedQuestion(question);
        if (requestError.code === "embedding_model_unavailable") {
          setEmbeddingModelStatus("failed");
        }
        return;
      }

      setEmbeddingModelStatus("ready");
      setMessages((currentMessages) => [
        ...currentMessages,
        { id: crypto.randomUUID(), role: "assistant", response: payload },
      ]);
    } catch (error) {
      setRequestError({
        code: null,
        message:
          error instanceof Error
            ? error.message
            : "暂时无法完成这次研究请求，请稍后重试。",
      });
      setFailedQuestion(question);
    } finally {
      setIsLoading(false);
    }
  }

  function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void sendQuestion(input.trim(), true);
  }

  function startNewResearch() {
    setInput("");
    setMessages([]);
    setRequestError(null);
    setFailedQuestion("");
  }

  return (
    <div className={styles.page}>
      <aside className={styles.sidebar} aria-label="研究导航">
        <div className={styles.brand}>
          <span className={styles.brandMark} aria-hidden="true">◈</span>
          <span>Global Macro</span>
        </div>

        <button
          className={styles.newResearchButton}
          onClick={startNewResearch}
          type="button"
        >
          <span aria-hidden="true">＋</span>
          新建研究
        </button>

        <section className={styles.sidebarSection}>
          <p className={styles.sidebarLabel}>示例问题</p>
          {suggestions.map((suggestion) => (
            <button
              className={styles.historyItem}
              key={suggestion.question}
              onClick={() => setInput(suggestion.question)}
              title={suggestion.question}
              type="button"
            >
              {suggestion.label}
            </button>
          ))}
        </section>

        <section className={styles.corpusCard}>
          <p className={styles.sidebarLabel}>当前公开语料</p>
          <p className={styles.corpusTitle}>
            {reportCatalog ? `${reportCatalog.report_count} 份报告` : "报告目录"}
          </p>
          <p className={styles.corpusMeta}>
            {reportCatalog
              ? "数据库目录已同步"
              : "正在同步数据库目录…"}
          </p>
          <span className={styles.corpusStatus}>
            {reportCatalog
              ? `${reportCatalog.report_count} 份报告已入库`
              : "报告数量读取中"}
          </span>
        </section>
      </aside>

      <main className={styles.workspace}>
        <header className={styles.header}>
          <div>
            <p className={styles.eyebrow}>RESEARCH ASSISTANT</p>
            <h1>全球宏观研究助手</h1>
          </div>
          <span className={styles.headerStatus}>
            <span
              className={`${styles.statusDot} ${
                embeddingModelStatus === "ready"
                  ? styles.statusReady
                  : styles.statusPending
              }`}
              aria-hidden="true"
            />
            {embeddingModelStatus === "ready"
              ? "检索模型已就绪"
              : embeddingModelStatus === "failed"
                ? "检索模型异常"
                : "检索模型待准备"}
            <span className={styles.headerDivider}>·</span>
            {reportCatalog
              ? `${reportCatalog.report_count} 份报告已入库`
              : "报告目录同步中"}
          </span>
        </header>

        <div className={styles.conversationShell}>
          {messages.length === 0 && (
            <>
              <div className={styles.welcome}>
                <h2>今天想研究什么？</h2>
                <p>基于公开宏观研报回答问题，并提供可核查的页码与原始来源。</p>
              </div>

              <div className={styles.suggestionRow} aria-label="示例问题">
                {suggestions.map((suggestion) => (
                  <button
                    key={suggestion.question}
                    onClick={() => setInput(suggestion.question)}
                    type="button"
                  >
                    {suggestion.label}
                  </button>
                ))}
              </div>
            </>
          )}

          {messages.map((message) => {
            if (message.role === "user") {
              return (
                <article
                  className={`${styles.message} ${styles.userMessage}`}
                  key={message.id}
                >
                  <p>{message.content}</p>
                </article>
              );
            }

            const { response } = message;
            return <AssistantMessage key={message.id} response={response} />;
          })}

          {isLoading && (
            <article
              className={`${styles.message} ${styles.loadingMessage}`}
              aria-live="polite"
            >
              <div className={styles.loadingHeading}>
                <span className={styles.loadingDot} aria-hidden="true" />
                <strong>研究处理中</strong>
                <span>步骤 {loadingStageIndex + 1}/3</span>
              </div>
              <div className={styles.loadingSteps}>
                {loadingStages.map((stage, index) => (
                  <span
                    className={
                      index === loadingStageIndex
                        ? styles.loadingStepActive
                        : index < loadingStageIndex
                          ? styles.loadingStepDone
                          : styles.loadingStep
                    }
                    key={stage}
                  >
                    {index < loadingStageIndex ? "✓ " : ""}{stage}
                  </span>
                ))}
              </div>
              <p>
                {embeddingModelStatus === "loading"
                  ? "正在准备本地检索模型，首次查询可能需要一些时间…"
                  : "系统正在按证据、校验、回答的顺序处理问题…"}
              </p>
            </article>
          )}

          {requestError && (
            <section className={styles.errorMessage} role="alert">
                <p className={styles.errorTitle}>
                  {requestError.code === "research_database_unavailable"
                    ? "研究数据库暂不可用"
                    : requestError.code === "report_selection_required"
                      ? "请先选择具体报告"
                      : requestError.code === "comparison_evidence_unavailable"
                        ? "暂未找到足够的比较证据"
                        : requestError.code === "model_service_unavailable"
                          ? "研究模型暂时不可用"
                    : "本次研究请求未完成"}
                </p>
              <p>{requestError.message}</p>

              {requestError.code === "research_database_unavailable" && (
                <code className={styles.recoveryCommand}>
                  docker compose up -d
                </code>
              )}

              {failedQuestion && (
                <div className={styles.errorActions}>
                  <button
                    className={styles.retryButton}
                    onClick={() => void sendQuestion(failedQuestion, false)}
                    type="button"
                  >
                    重新尝试
                  </button>
                  <button
                    className={styles.restoreQuestionButton}
                    onClick={() => {
                      setInput(failedQuestion);
                      setRequestError(null);
                    }}
                    type="button"
                  >
                    将问题填回输入框
                  </button>
                </div>
              )}
            </section>
          )}
        </div>

        <div className={styles.composerArea}>
          <form className={styles.composer} onSubmit={submitQuestion}>
            <input
              aria-label="输入宏观研究问题"
              disabled={isLoading}
              onChange={(event) => setInput(event.target.value)}
              placeholder="请输入你的宏观研究问题…"
              type="text"
              value={input}
            />
            <button
              aria-label="发送问题"
              disabled={!input.trim() || isLoading}
              type="submit"
            >
              {isLoading ? "…" : "↑"}
            </button>
          </form>
          <p>内容仅供研究参考，不构成投资建议。</p>
        </div>
      </main>
    </div>
  );
}
