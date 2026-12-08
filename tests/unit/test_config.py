"""Settings loading and secret handling."""

from __future__ import annotations

from pathlib import Path

import pytest

from cindraleads.config import Settings, find_repo_root, load_yaml, settings
from cindraleads.errors import ConfigError


def test_repo_root_is_the_directory_with_pyproject():
    assert (find_repo_root() / "pyproject.toml").is_file()


def test_defaults_reflect_the_approved_fetch_budget():
    """PLAN.md 2.5, approved: 6 requests per domain per 24h, >= 3s apart."""
    cfg = Settings()
    assert cfg.fetch_budget_per_domain_24h == 6
    assert cfg.fetch_min_interval_seconds == 3.0


def test_daily_cloud_cap_matches_the_budget_guard():
    assert Settings().daily_cloud_usd_cap == 0.50


def test_env_vars_override_defaults(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("FETCH_BUDGET_PER_DOMAIN_24H", "2")
    settings.cache_clear()
    cfg = Settings()
    assert cfg.log_level == "DEBUG"
    assert cfg.fetch_budget_per_domain_24h == 2


def test_secrets_do_not_render_in_repr(monkeypatch: pytest.MonkeyPatch):
    """Second line of defence behind the log redactor: even a stray f-string or a
    traceback that prints Settings must not spill a webhook."""
    webhook = "https://discord.com/api/webhooks/123/SECRETVALUE12345"
    monkeypatch.setenv("DISCORD_WEBHOOK_HOT", webhook)
    settings.cache_clear()
    cfg = Settings()
    assert "SECRETVALUE12345" not in repr(cfg)
    assert "SECRETVALUE12345" not in str(cfg.discord_webhook_hot)
    assert cfg.discord_webhook_hot is not None
    assert cfg.discord_webhook_hot.get_secret_value() == webhook


def test_relative_paths_resolve_against_the_repo_root():
    cfg = Settings()
    assert cfg.resolve(Path("db/migrations")).is_absolute()
    assert cfg.resolve(Path("/tmp/abs")) == Path("/tmp/abs")


def test_load_yaml_reads_a_mapping(tmp_path: Path):
    (tmp_path / "icp.yaml").write_text("primary:\n  - seed saas\nweights:\n  T1_AI_SHIP: 30\n")
    loaded = load_yaml("icp", base=tmp_path)
    assert loaded["weights"]["T1_AI_SHIP"] == 30


def test_load_yaml_rejects_a_missing_file(tmp_path: Path):
    with pytest.raises(ConfigError, match="not found"):
        load_yaml("nope", base=tmp_path)


def test_load_yaml_rejects_a_non_mapping(tmp_path: Path):
    (tmp_path / "bad.yaml").write_text("- just\n- a\n- list\n")
    with pytest.raises(ConfigError, match="mapping"):
        load_yaml("bad", base=tmp_path)


def test_load_yaml_rejects_malformed_yaml(tmp_path: Path):
    (tmp_path / "bad.yaml").write_text("key: [unclosed\n")
    with pytest.raises(ConfigError, match="not valid YAML"):
        load_yaml("bad", base=tmp_path)


def test_empty_yaml_is_an_empty_mapping(tmp_path: Path):
    (tmp_path / "empty.yaml").write_text("")
    assert load_yaml("empty", base=tmp_path) == {}


def test_the_suite_still_fails_on_every_warning():
    """The tempting fix for a configure-time deprecation is to stop erroring on it.

    pytest 9.2.0 turned pytest-asyncio's "asyncio_default_fixture_loop_scope is unset"
    into an INTERNALERROR at collection, because `filterwarnings = ["error"]` promotes
    a configure-time warning the way it promotes any other. Two repairs were available:
    answer the deprecation, or add `ignore::pytest.PytestDeprecationWarning` and move
    on. The second one works, takes one line, and **deletes the mechanism that caught
    the 3.13 `ResourceWarning`** -- three unclosed `Store` connections that only
    surface because an unraisable warning is an error, on the interpreter the Pi
    actually runs.

    So this asserts the list is exactly `["error"]` with no escape hatches, rather than
    asserting the asyncio option is present: if *that* were removed the suite could not
    collect at all, which is its own unmistakable signal and needs no test. What needs a
    test is the quiet repair that leaves 1082 tests green while removing their teeth --
    the same reason `make gate` sends real SIGKILLs and the Critic's no-apply rule is
    checked by hashing `config/*.yaml` rather than by looking for a flag.
    """
    import tomllib  # stdlib from 3.11, which is this project's floor

    pyproject = find_repo_root() / "pyproject.toml"
    config = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    options = config["tool"]["pytest"]["ini_options"]

    assert options["filterwarnings"] == ["error"], (
        "a warning this suite does not fail on is one nobody reads. The 3.13 "
        "ResourceWarning that found three unclosed Store connections was only "
        f"visible because of this line: {options['filterwarnings']}"
    )
    # Explicit, so a future pytest-asyncio default cannot change behaviour under us
    # and cannot break collection again. Any of the valid scopes is a deliberate
    # answer; unset is not.
    assert options["asyncio_default_fixture_loop_scope"] in {
        "function",
        "class",
        "module",
        "package",
        "session",
        "fixture-scope",
    }
