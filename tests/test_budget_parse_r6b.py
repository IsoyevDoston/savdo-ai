"""Round 6 late sweep: generation + year + budget parsing."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from search.normalize import parse_price_text
from search.requests import BuyerRequest


def test_generation_year_budget_parses():
    _usd, uzs = parse_price_text("Malibu 2 2021 250 mln")
    assert uzs == 250_000_000


def test_year_budget_still_parses():
    _usd, uzs = parse_price_text("Malibu 2020 200 mln")
    assert uzs == 200_000_000


def test_spaced_amount_not_mangled():
    _usd, uzs = parse_price_text("2 500 000 so'm")
    assert uzs == 2_500_000


def test_free_text_malibu2_budget():
    req = BuyerRequest.parse_free_text("Malibu 2 2021 250 mln")
    assert req.budget_uzs == 250_000_000
    assert req.year_min == 2021 or req.year_max == 2021
