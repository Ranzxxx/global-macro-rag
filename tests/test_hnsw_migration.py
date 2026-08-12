"""Static safeguards for the standalone, non-transactional HNSW migration."""

from scripts.apply_hnsw_index import INDEX_NAME, MIGRATION_PATH, assert_valid_hnsw_index


def test_hnsw_migration_declares_the_required_index_contract() -> None:
    sql = MIGRATION_PATH.read_text(encoding="utf-8").lower()

    assert "create index concurrently if not exists" in sql
    assert INDEX_NAME in sql
    assert "using hnsw" in sql
    assert "vector_cosine_ops" in sql
    assert "where embedding is not null" in sql
    assert "begin" not in sql
    assert "commit" not in sql


def test_invalid_hnsw_index_is_not_silently_accepted() -> None:
    invalid_status = {
        "is_valid": False,
        "is_ready": False,
        "access_method": "hnsw",
        "operator_class": "vector_cosine_ops",
        "predicate": "(embedding IS NOT NULL)",
    }

    try:
        assert_valid_hnsw_index(invalid_status)
    except RuntimeError as exc:
        assert "无效" in str(exc)
    else:
        raise AssertionError("无效索引不应被静默接受。")
