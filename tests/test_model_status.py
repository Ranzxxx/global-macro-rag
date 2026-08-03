"""BGE-M3 进程内状态机测试。"""

from backend.app.services.model_status import (
    get_embedding_model_status,
    mark_embedding_model_failed,
    mark_embedding_model_loading,
    mark_embedding_model_ready,
    reset_embedding_model_status_for_test,
)


def test_embedding_model_status_transitions_are_explicit() -> None:
    """模型状态应能表达待加载、加载中、就绪和失败。"""
    reset_embedding_model_status_for_test()
    assert get_embedding_model_status()["status"] == "not_loaded"

    mark_embedding_model_loading()
    assert get_embedding_model_status()["status"] == "loading"

    mark_embedding_model_ready()
    assert get_embedding_model_status() == {
        "status": "ready",
        "error_type": None,
    }

    mark_embedding_model_failed(RuntimeError("test failure"))
    assert get_embedding_model_status() == {
        "status": "failed",
        "error_type": "RuntimeError",
    }

    reset_embedding_model_status_for_test()
