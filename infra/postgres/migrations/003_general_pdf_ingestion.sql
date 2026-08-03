-- 为通用 PDF 入库补充可观察的阶段与跳过状态。
ALTER TABLE ingestion_runs
ADD COLUMN IF NOT EXISTS stage TEXT NOT NULL DEFAULT 'pending';

ALTER TABLE ingestion_runs
ADD COLUMN IF NOT EXISTS details JSONB NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE ingestion_runs
DROP CONSTRAINT IF EXISTS ingestion_runs_status_check;

ALTER TABLE ingestion_runs
ADD CONSTRAINT ingestion_runs_status_check
CHECK (status IN ('pending', 'running', 'succeeded', 'failed', 'skipped'));

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'ingestion_runs_stage_check'
    ) THEN
        ALTER TABLE ingestion_runs
        ADD CONSTRAINT ingestion_runs_stage_check
        CHECK (
            stage IN (
                'pending',
                'validating',
                'parsing',
                'chunking',
                'persisting',
                'embedding',
                'succeeded',
                'failed',
                'skipped'
            )
        );
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ingestion_runs_document_started_idx
ON ingestion_runs (document_id, started_at DESC);
