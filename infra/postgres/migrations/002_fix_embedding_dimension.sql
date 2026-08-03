-- 已验证 bge-m3 的 dense 向量长度为 1024。
-- 因此固定列维度，避免未来误写入其他模型的向量。
ALTER TABLE document_chunks
ALTER COLUMN embedding TYPE vector(1024)
USING embedding::vector(1024);