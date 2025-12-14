from typing import Any, Dict

import types


def test_run_pipeline_normalizes_params_and_calls_component(monkeypatch):
    # Arrange: capture params passed to _run_parallel_scraper
    captured: Dict[str, Any] = {}

    import importlib

    mod = importlib.import_module("src.app.main")

    def fake_run_parallel(params=None):
        nonlocal captured
        captured = params or {}
        return True

    monkeypatch.setattr(mod, "_run_parallel_scraper", fake_run_parallel, raising=True)

    from typer.testing import CliRunner

    runner = CliRunner()
    result = runner.invoke(
        mod.app,
        [
            "run-pipeline",
            "--component",
            "parallel",
            "--param",
            "maxAuthorWorkers=5",
            "--param",
            "enable-arxiv=false",
        ],
    )

    # Assert
    assert result.exit_code == 0, result.output
    assert (
        captured.get("max_author_workers") == "5"
    ), "camelCase should normalize to snake_case"
    assert "enable_arxiv" in captured, "dashed key should normalize to underscore"


def test_run_pipeline_invalid_component_exits_with_error():
    from typer.testing import CliRunner
    import importlib

    mod = importlib.import_module("src.app.main")

    runner = CliRunner()
    result = runner.invoke(mod.app, ["run-pipeline", "--component", "does-not-exist"])
    assert result.exit_code != 0


def test_run_parallel_uses_simple_parallel_scraper(monkeypatch):
    # Arrange a fake SimpleParallelScraper class
    class FakeSPS:
        def __init__(self, cfg):
            self.cfg = cfg

        def fetch_and_store_data(self, query, max_results):
            # Validate some cfg defaults and return a deterministic result
            assert isinstance(self.cfg, dict)
            return {"articles_processed": 0, "articles_stored": 0, "duration_ms": 123}

    import importlib

    mod = importlib.import_module("src.app.main")

    # Inject fake class into module namespace import path used by run_parallel
    fake_module = types.ModuleType("src.scrapers.simple_parallel_scraper")
    fake_module.SimpleParallelScraper = FakeSPS

    monkeypatch.setitem(
        __import__("sys").modules, "src.scrapers.simple_parallel_scraper", fake_module
    )

    from typer.testing import CliRunner

    runner = CliRunner()
    result = runner.invoke(
        mod.app,
        [
            "run-parallel",
            "--query",
            "optogenetics",
            "--max-results",
            "5",
            "--enable-arxiv",
            "--enable-pubmed",
        ],
    )

    assert result.exit_code == 0, result.output
    assert "Parallel scraping completed successfully" in result.output
