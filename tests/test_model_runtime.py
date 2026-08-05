import asyncio

from pydantic_ai.exceptions import UnexpectedModelBehavior

from backend.app.model_runtime import run_with_transient_retry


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
