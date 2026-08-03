"""进程内记录 BGE-M3 的加载状态。"""

from __future__ import annotations

from threading import Lock
from typing import Literal

EmbeddingModelStatus = Literal[
    "not_loaded",
    "loading",
    "ready",
    "failed",
]

_lock = Lock()
_status: EmbeddingModelStatus = "not_loaded"
_error_type: str | None = None


class EmbeddingModelInitializationError(RuntimeError):
    """BGE-M3 初始化失败，供 API 层转换为稳定的 503。"""


def mark_embedding_model_loading() -> None:
    """标记模型开始初始化。"""
    global _status, _error_type
    with _lock:
        _status = "loading"
        _error_type = None


def mark_embedding_model_ready() -> None:
    """标记模型已可用于向量检索。"""
    global _status, _error_type
    with _lock:
        _status = "ready"
        _error_type = None


def mark_embedding_model_failed(error: BaseException) -> None:
    """记录失败状态，但不把底层异常文本直接暴露给用户。"""
    global _status, _error_type
    with _lock:
        _status = "failed"
        _error_type = type(error).__name__


def get_embedding_model_status() -> dict[str, str | None]:
    """返回可安全用于健康接口的状态快照。"""
    with _lock:
        return {
            "status": _status,
            "error_type": _error_type,
        }


def reset_embedding_model_status_for_test() -> None:
    """仅供测试隔离状态，业务代码不应调用。"""
    global _status, _error_type
    with _lock:
        _status = "not_loaded"
        _error_type = None
