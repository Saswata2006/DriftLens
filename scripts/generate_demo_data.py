"""CLI script to generate reproducible synthetic demo datasets for DriftLens."""

from __future__ import annotations

from pathlib import Path

from backend.app.core.logging import get_logger
from ml.drift_simulator import generate_all_scenarios

logger = get_logger(__name__)


def main() -> None:
    """Generate all Day 1 synthetic loan default datasets under ``data/``."""
    project_root = Path(__file__).resolve().parent.parent
    data_dir = project_root / "data"
    manifest = generate_all_scenarios(
        data_dir,
        include_monitoring_scenarios=True,
        include_slice_scenarios=True,
    )
    logger.info(
        "Demo dataset generation complete",
        extra={
            "context": {
                "data_dir": str(data_dir),
                "scenario_count": len(manifest["scenarios"]),
            }
        },
    )


if __name__ == "__main__":
    main()
