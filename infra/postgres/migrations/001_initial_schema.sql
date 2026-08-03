-- ============================================================
-- 001_initial_schema.sql
--
-- 目标：
-- 为全球宏观 RAG 建立第一版数据结构。
--
-- 这份文件不存真实报告内容本身，而是先定义：
-- 1. 一份报告的元数据如何保存；
-- 2. 报告拆成的文本块如何保存；
-- 3. 每次采集/解析任务如何追踪。
-- ============================================================


-- ============================================================
-- 表 1：source_documents
--
-- 一行代表“一份来源文档”。
--
-- 例如：
-- World Bank / Global Economic Prospects / 2026-06 / 完整 PDF
--
-- 这张表解决的问题：
-- 当回答引用一个文本块时，我们能够继续向上追溯：
-- 它属于哪个机构、哪一期报告、原文链接在哪里。
-- ============================================================
CREATE TABLE IF NOT EXISTS source_documents (
    -- 数据库自动生成的内部主键。
    -- GENERATED ALWAYS AS IDENTITY 是 PostgreSQL 推荐的自增写法。
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    -- 来源机构，例如：World Bank、IMF、OECD。
    institution TEXT NOT NULL,

    -- 报告系列，例如：Global Economic Prospects。
    report_series TEXT NOT NULL,

    -- 这份文档的完整标题。
    title TEXT NOT NULL,

    -- 报告版本，不等同于预测年份。
    -- 例如：2026-01、2026-06。
    report_version TEXT NOT NULL,

    -- 报告正式发布日期。
    -- 它必须与 report_version、预测期区分开。
    published_on DATE,

    -- 报告使用的数据截止日。
    -- 某些报告会明确说明“数据截至某日”，没有则允许为空。
    data_cutoff_on DATE,

    -- 官方原文地址，未来前端引用链接会使用它。
    source_url TEXT NOT NULL,

    -- 原始文件下载后计算得到的 SHA-256 哈希值。
    -- 用于确认文件是否变化、避免重复导入。
    content_sha256 TEXT,

    -- 文档的语言代码，例如 en、zh。
    language_code TEXT NOT NULL DEFAULT 'en',

    -- 数据许可、转载限制或其他来源说明。
    license_note TEXT,

    -- 这条记录写入数据库的时间。
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- 同一机构、同一报告系列、同一版本只能导入一次。
    -- 防止重复导入 World Bank GEP 2026-06。
    CONSTRAINT source_documents_version_unique
        UNIQUE (institution, report_series, report_version)
);


-- ============================================================
-- 表 2：document_chunks
--
-- 一行代表一份报告中的“一个可检索文本块”。
--
-- RAG 不应把整本 PDF 直接交给模型。
-- 而是将报告按章节、页码和长度拆成很多 chunk，
-- 检索时只取最相关的少量 chunk。
-- ============================================================
CREATE TABLE IF NOT EXISTS document_chunks (
    -- 文本块自己的内部主键。
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    -- 外键：指出这个文本块属于哪份来源文档。
    -- REFERENCES 表示关联 source_documents.id。
    -- ON DELETE CASCADE 表示删除报告时，也删除其全部文本块。
    document_id BIGINT NOT NULL
        REFERENCES source_documents(id)
        ON DELETE CASCADE,

    -- 文本块在同一份文档中的顺序，从 0 开始。
    -- 例如第一个 chunk 为 0，第二个为 1。
    chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),

    -- 这个文本块对应的起始页码。
    -- 解析器无法确定页码时可为空。
    page_start INTEGER CHECK (page_start >= 1),

    -- 这个文本块对应的结束页码。
    -- 跨页 chunk 可记录两个不同页码。
    -- CHECK 保证结束页不能小于起始页。
    page_end INTEGER CHECK (page_end >= page_start),

    -- 文本块所属的章节标题，例如 “Global Outlook”。
    section_title TEXT,

    -- 真正用于全文检索和向量检索的正文内容。
    content TEXT NOT NULL,

    -- 文本块的 token 数量。
    -- 未来用于控制切块长度、上下文长度和成本。
    token_count INTEGER CHECK (token_count >= 0),

    -- pgvector 的向量列。
    --
    -- 当前暂不写成 vector(1024)：
    -- 必须先实际验证最终嵌入模型的向量维度，
    -- 之后再固定维度并建立向量索引。
    embedding VECTOR,

    -- 文本块写入数据库的时间。
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- 同一份文档中，不允许有两个相同顺序编号的 chunk。
    CONSTRAINT document_chunks_order_unique
        UNIQUE (document_id, chunk_index)
);


-- ============================================================
-- 表 3：ingestion_runs
--
-- 一行代表“一次数据摄取任务”。
--
-- 例如：
-- 下载 GEP PDF → 解析 → 切块 → 写入数据库。
--
-- 即使任务失败，也保留失败原因，便于排查。
-- ============================================================
CREATE TABLE IF NOT EXISTS ingestion_runs (
    -- 本次摄取任务的内部主键。
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    -- 本次任务尝试处理的原始来源地址。
    source_url TEXT NOT NULL,

    -- 任务成功时，关联已经写入的来源文档。
    -- 任务在下载阶段失败时，这个值可以为空。
    document_id BIGINT
        REFERENCES source_documents(id)
        ON DELETE SET NULL,

    -- 任务状态只能取这四种值。
    -- pending：等待执行
    -- running：正在执行
    -- succeeded：执行成功
    -- failed：执行失败
    status TEXT NOT NULL
        CHECK (status IN ('pending', 'running', 'succeeded', 'failed')),

    -- 任务开始时间。
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- 任务结束时间；仍在运行时允许为空。
    finished_at TIMESTAMPTZ,

    -- 下载、PDF 解析或入库失败时保存错误信息。
    error_message TEXT
);


-- ============================================================
-- 索引 1：
-- 加快“根据文档查找它的所有文本块”。
-- 例如展示某份报告的所有 chunk，或删除某份报告时。
-- ============================================================
CREATE INDEX IF NOT EXISTS document_chunks_document_id_idx
    ON document_chunks (document_id);


-- ============================================================
-- 索引 2：
-- 加快“按机构、报告系列和版本定位报告”。
-- 例如：查询 World Bank GEP 的 2026-06 版本。
-- ============================================================
CREATE INDEX IF NOT EXISTS source_documents_series_version_idx
    ON source_documents (institution, report_series, report_version);


-- ============================================================
-- 索引 3：
-- PostgreSQL 内置全文检索索引。
--
-- to_tsvector('english', content) 会将英文正文处理为可检索词项；
-- GIN 索引会加快关键词检索。
--
-- 后续它会与 pgvector 语义检索共同组成混合检索。
-- ============================================================
CREATE INDEX IF NOT EXISTS document_chunks_content_tsv_idx
    ON document_chunks
    USING GIN (to_tsvector('english', content));
