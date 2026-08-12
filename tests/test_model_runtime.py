import asyncio

from pydantic_ai.exceptions import UnexpectedModelBehavior

from backend.app.model_runtime import (
    ModelRequestTimeoutError,
    run_with_transient_retry,
)


def test_model_runtime_retries_transient_failure_once() -> None:
    attempts = 0

    async def operation() -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise UnexpectedModelBehavior("transient output failure")
        return "ok"

    result = asyncio.run(
        run_with_transient_retry(
            operation,
            retry_delay_seconds=0,
        )
    )

    assert result == "ok"
    assert attempts == 2


def test_model_runtime_preserves_final_model_failure() -> None:
    async def operation() -> str:
        raise UnexpectedModelBehavior("persistent output failure")

    try:
        asyncio.run(
            run_with_transient_retry(
                operation,
                retry_delay_seconds=0,
            )
        )
    except UnexpectedModelBehavior as exc:
        assert str(exc) == "persistent output failure"
    else:
        raise AssertionError("模型失败耗尽重试后必须继续抛出原始异常。")


def test_model_runtime_retries_timeout_then_raises_stable_error() -> None:
    """卡住的模型请求必须有上限，且只按配置次数重试。"""

    attempts = 0

    async def operation() -> str:
        nonlocal attempts
        attempts += 1
        await asyncio.Event().wait()
        raise AssertionError("等待的操作不应自行结束。")

    try:
        asyncio.run(
            run_with_transient_retry(
                operation,
                max_attempts=2,
                retry_delay_seconds=0,
                timeout_seconds=0.01,
            )
        )
    except ModelRequestTimeoutError as exc:
        assert exc.timeout_seconds == 0.01
    else:
        raise AssertionError("超时耗尽重试后必须抛出稳定的模型错误。")

    assert attempts == 2
