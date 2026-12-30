"""Behaviour of the CLI and API when code referenced by main.py is missing.

Commit b3e0c02 made main.py depend on modules and settings that are not in
the repository. These tests pin down that every CLI command now either works
or exits with a clear "not available in this build" error instead of an
ImportError/AttributeError, and that serve/daemon/run-once still run.
"""
import logging
from datetime import timedelta

import pytest

from pinterest_automation import main

UNAVAILABLE_ONLY = pytest.mark.skipif(main.scan_available(),
                                      reason="scan code is present in this build")


@pytest.fixture
def db(tmp_path, monkeypatch):
    from pinterest_automation.database import db as dbmod
    f = dbmod.make_session_factory(f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setattr(dbmod, "get_session_factory", lambda: f)
    monkeypatch.setattr(main.settings, "log_dir", tmp_path / "logs")
    monkeypatch.setattr(main.settings, "watch_dir", tmp_path / "watch")
    return f


ALL_COMMANDS = ["scan", "analyze", "schedule", "publish-now", "sync-analytics",
                "report", "run-once", "daemon", "serve", "web2api", "process-csv",
                "export-csv", "retry-failed"]


@pytest.mark.parametrize("cmd", ALL_COMMANDS)
def test_every_subcommand_parses(cmd):
    with pytest.raises(SystemExit) as exc:
        main.run([cmd, "--help"])
    assert exc.value.code == 0


@UNAVAILABLE_ONLY
@pytest.mark.parametrize("cmd", ["scan", "web2api", "process-csv",
                                 "export-csv", "retry-failed"])
def test_missing_feature_commands_exit_clearly(cmd, db, caplog):
    with caplog.at_level(logging.ERROR):
        rc = main.run([cmd])
    assert rc == main.EXIT_UNAVAILABLE
    assert "not available in this build" in caplog.text


@UNAVAILABLE_ONLY
def test_run_once_skips_scan_and_processes_existing_pins(db, monkeypatch, tmp_path, caplog):
    from pinterest_automation.database.db import utcnow
    from pinterest_automation.database.models import Pin
    from pinterest_automation.services import scheduler as sched

    def fake_pub(db_, pin, token=None, boards=None):
        pin.status = "published"
        db_.commit()
        return True

    monkeypatch.setattr(sched, "publish_pin", fake_pub)
    monkeypatch.setattr(sched, "get_boards", lambda token=None: [])
    monkeypatch.setattr(main, "analyze_pending", lambda s, limit=None: 0)

    img = tmp_path / "due.png"
    img.write_bytes(b"x")
    with db() as s:
        s.add(Pin(image_path=str(img), image_hash="due", status="scheduled",
                  title="Due", description="D", board_name="B",
                  scheduled_time=utcnow() - timedelta(minutes=1)))
        s.add(Pin(image_path=str(img), image_hash="ready", status="ready",
                  title="Ready", description="D", board_name="B"))
        s.commit()

    with caplog.at_level(logging.WARNING):
        assert main.run(["run-once"]) == 0
    assert "skipping the scan step" in caplog.text
    with db() as s:
        assert s.query(Pin).filter(Pin.image_hash == "due").one().status == "published"
        assert s.query(Pin).filter(Pin.image_hash == "ready").one().scheduled_time is not None


@UNAVAILABLE_ONLY
def test_run_pipeline_once_requires_scan_by_default(db):
    with pytest.raises(main.FeatureUnavailable):
        main.run_pipeline_once()


@UNAVAILABLE_ONLY
def test_daemon_scheduler_omits_scan_job():
    sched = main.build_pipeline_scheduler()
    ids = {j.id for j in sched.get_jobs()}
    assert "scan" not in ids
    assert "daily-report" in ids


def test_daemon_starts_and_stops(db, monkeypatch):
    def stop(_seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(main.time, "sleep", stop)
    assert main.run(["daemon"]) == 0


def test_serve_starts_without_sidecar(db, monkeypatch):
    import uvicorn
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port: seen.update(app=app, host=host, port=port))
    monkeypatch.delenv("HOST", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    assert main.run(["serve"]) == 0
    assert seen["app"] == "pinterest_automation.dashboard.app:app"


def test_require_does_not_mask_unrelated_missing_import(monkeypatch):
    import importlib

    def boom(name):
        raise ModuleNotFoundError("No module named 'somedep'", name="somedep")

    monkeypatch.setattr(importlib, "import_module", boom)
    with pytest.raises(ModuleNotFoundError):
        main._require("pinterest_automation.processors.csv_pipeline", "x", "f")


@UNAVAILABLE_ONLY
def test_api_pipeline_run_returns_501(db):
    from fastapi.testclient import TestClient

    from pinterest_automation.dashboard.app import app

    r = TestClient(app).post("/api/pipeline/run")
    assert r.status_code == 501
    assert "not available in this build" in r.json()["detail"]


def test_serve_binds_loopback_by_default(db, monkeypatch):
    import uvicorn

    from pinterest_automation.config.settings import Settings
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port: seen.update(host=host, port=port))
    monkeypatch.setattr(main.settings, "host", Settings.model_fields["host"].default)
    monkeypatch.setattr(main.settings, "port", Settings.model_fields["port"].default)
    main.run(["serve"])
    assert seen == {"host": "127.0.0.1", "port": 8000}


def test_serve_host_is_configurable_and_warns_without_key(db, monkeypatch, caplog):
    import uvicorn
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port: seen.update(host=host, port=port))
    monkeypatch.setattr(main.settings, "host", "0.0.0.0")
    monkeypatch.setattr(main.settings, "port", 9001)
    monkeypatch.setattr(main.settings, "api_key", "")
    with caplog.at_level(logging.WARNING):
        main.run(["serve"])
    assert seen == {"host": "0.0.0.0", "port": 9001}
    assert "without API_KEY" in caplog.text


def test_settings_read_host_from_env(monkeypatch):
    from pinterest_automation.config.settings import Settings
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.setenv("PORT", "8123")
    s = Settings(_env_file=None)
    assert (s.host, s.port) == ("0.0.0.0", 8123)
