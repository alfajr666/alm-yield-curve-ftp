import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from alm_ftp.data import load_inputs  # noqa: E402
from alm_ftp.pipeline import build_summary, run_all  # noqa: E402


@pytest.fixture(scope="session")
def inputs():
    return load_inputs(ROOT / "data" / "processed")


@pytest.fixture(scope="session")
def res(inputs):
    return run_all(inputs)


@pytest.fixture(scope="session")
def summary(res):
    return build_summary(res)


@pytest.fixture(scope="session")
def curve(res):
    return res["curve"]


@pytest.fixture(scope="session")
def tlp_fn(res):
    return res["tlp"]["fn"]
