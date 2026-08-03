from backend.app.services.global_growth_comparison import (
    extract_world_2026_forecast,
)


def test_extract_world_2026_forecast_reads_the_2026f_column() -> None:
    content = (
        "Real GDP 2023 2024 2025e 2026f 2027f "
        "World 2.8 2.9 2.9 2.5 2.8"
    )

    assert extract_world_2026_forecast(content) == 2.5


def test_extract_world_2026_forecast_returns_none_without_forecast_table() -> None:
    assert extract_world_2026_forecast(
        "Global growth could fall to 1.3 percent in 2026."
    ) is None