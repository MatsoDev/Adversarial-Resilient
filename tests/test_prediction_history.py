"""Filesystem privacy for native and container SQLite history."""

import os
import stat

import pytest
from src.evaluation.prediction_history import PredictionHistory


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permission bits")
def test_history_restricts_permissions_on_create_and_on_read(tmp_path):
    path = tmp_path / "history?#.sqlite3"
    history = PredictionHistory(path)
    assert history.list() == []
    assert not path.exists()

    batch = history.append(
        {
            "model_version": "baseline_v1",
            "preprocessing_id": "0" * 64,
            "feature_schema_sha256": "1" * 64,
            "threshold": 0.5,
            "predictions": [{"label": 0, "score": 0.1}],
        },
        "raw",
    )
    assert stat.S_IMODE(path.stat().st_mode) == 0o600

    path.chmod(0o640)
    assert PredictionHistory(path).list() == [batch]
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.skipif(os.name != "posix", reason="POSIX symlinks")
def test_history_rejects_symlink_without_chmod(tmp_path):
    target = tmp_path / "target.sqlite3"
    target.write_bytes(b"")
    target.chmod(0o644)
    link = tmp_path / "link.sqlite3"
    link.symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        PredictionHistory(link).list()
    assert stat.S_IMODE(target.stat().st_mode) == 0o644


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permission bits")
def test_history_fails_closed_when_chmod_lacks_follow_symlinks(tmp_path, monkeypatch):
    path = tmp_path / "history.sqlite3"
    history = PredictionHistory(path)
    history.append(
        {
            "model_version": "baseline_v1",
            "preprocessing_id": "0" * 64,
            "feature_schema_sha256": "1" * 64,
            "threshold": 0.5,
            "predictions": [{"label": 0, "score": 0.1}],
        },
        "raw",
    )
    path.chmod(0o640)
    monkeypatch.setattr(os, "supports_follow_symlinks", set())
    monkeypatch.delattr(os, "fchmod", raising=False)
    with pytest.raises(ValueError, match="follow_symlinks=False"):
        history.list()
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
