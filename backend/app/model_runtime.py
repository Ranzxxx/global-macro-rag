"""模型调用的有限重试和运行时边界。"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from pydantic_ai.exceptions import (
    AgentRunError,
    ModelAPIError,
    UnexpectedModelBehavior,
)


T = TypeVar("T")


class ModelRequestTimeoutError(AgentRunError):
    """模型在既定时限内没有完成一次请求。"""

    def __init__(self, timeout_seconds: float) -> None:
        self.timeout_seconds = timeout_seconds
        super().__init__(
            f"模型请求在 {timeout_seconds:g} 秒内未完成。"
        )


async def run_with_transient_retry(
    operation: Callable[[], Awaitable[T]],
    *,
    max_attempts: int = 2,
    retry_delay_seconds: float = 0.25,
    timeout_seconds: float = 60.0,
) -> T:
    """对模型 API、瞬态输出和超时做有限重试。

    不捕获业务异常或资源预算异常；重试耗尽后保留原始异常，交由 API
    层转换为稳定的用户可见错误。
    """
    if max_attempts < 1:
        raise ValueError("max_attempts 必须至少为 1。")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds 必须大于 0。")

    for attempt in range(max_attempts):
        try:
            return await asyncio.wait_for(operation(), timeout=timeout_seconds)
        except asyncio.TimeoutError as exc:
            if attempt == max_attempts - 1:
                raise ModelRequestTimeoutError(timeout_seconds) from exc
        except (ModelAPIError, UnexpectedModelBehavior):
            if attempt == max_attempts - 1:
                raise
        await asyncio.sleep(retry_delay_seconds * (2**attempt))

    raise AssertionError("模型操作循环不应正常结束。")
