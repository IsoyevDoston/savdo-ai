"""Shared test setup.

Rate limits are per-IP sliding windows held in module state; reset
them around every test so one test's requests never throttle another.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import web


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    web._reset_rate_limits()
    yield
    web._reset_rate_limits()
