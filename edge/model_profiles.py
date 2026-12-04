"""Checkpoint pins and calibration inputs for supported Edge model versions."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_V2 = "registry-v2"
PACKAGE_A = "package-a"
PACKAGE_A_MANIFEST_SHA = "f005b3ea4e2440186bce4218c537b12f3b54fe734631c56a90c2378748aedf2f"
PACKAGE_A_MODEL_SOURCE_SHA = "520b615aa342b0a328b70de8ccffa141dbe13ad9b973bc4d2caf449a9d0afa14"

PACKAGES = {
    REGISTRY_V2: ROOT / "ml/artifacts/week3/mitdb-week3-sv2-fp32-20261001-v1",
    PACKAGE_A: ROOT / "ml/data/package-a/m1-v4-package-a-20261105-v1",
}
CHECKPOINT_SHAS = {
    REGISTRY_V2: "9b8be076356e8d42d1d8cb1a8b42fa33a3997f16a5b797e2541ee79392141f90",
    PACKAGE_A: "fcf3f8469f0671871aa1a9bafe0aea5053d10ccd2b7f8b60f015738454171e2c",
}
# Source folder, DS1 split, and sample count for the offline batch.
BATCH_CALIBRATION = {REGISTRY_V2: ("golden", "val", 20), PACKAGE_A: ("calibration", "train", 1000)}
