"""Shared pytest fixtures for DriftLens Day 1 tests."""

from __future__ import annotations

import os
import secrets

import pandas as pd
import pytest
from backend.app.schemas.data_contract import DataContract, MonitoringMode
from pwdlib import PasswordHash

os.environ["DRIFTLENS_OWNER_USERNAME"] = "driftlens_test_owner"
os.environ["_DRIFTLENS_TEST_PASSWORD"] = secrets.token_urlsafe(24)
os.environ["DRIFTLENS_OWNER_PASSWORD_HASH"] = PasswordHash.recommended().hash(
    os.environ["_DRIFTLENS_TEST_PASSWORD"]
)
os.environ["DRIFTLENS_COOKIE_SECURE"] = "false"


@pytest.fixture
def sample_contract() -> DataContract:
    """Return a standard full-monitoring DataContract for unit tests."""
    return DataContract(
        monitoring_mode=MonitoringMode.FULL,
        record_id_column="record_id",
        numerical_features=["age", "income"],
        categorical_features=["employment_type"],
        probability_column="probability",
        prediction_column="prediction",
        ground_truth_column="actual",
        timestamp_column="timestamp",
        positive_label=1,
        negative_label=0,
    )


@pytest.fixture
def sample_reference_df() -> pd.DataFrame:
    """Return a clean reference DataFrame matching ``sample_contract``."""
    return pd.DataFrame(
        {
            "record_id": ["R-1", "R-2", "R-3", "R-4"],
            "age": [25, 35, 45, 55],
            "income": [40000.0, 60000.0, 80000.0, 100000.0],
            "employment_type": ["full_time", "part_time", "self_employed", "full_time"],
            "probability": [0.15, 0.42, 0.78, 0.25],
            "prediction": [0, 1, 1, 0],
            "actual": [0, 0, 1, 0],
            "timestamp": [
                "2026-01-01T00:00:00+00:00",
                "2026-01-01T00:05:00+00:00",
                "2026-01-01T00:10:00+00:00",
                "2026-01-01T00:15:00+00:00",
            ],
        }
    )
