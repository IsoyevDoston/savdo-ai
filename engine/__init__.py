"""Savdo AI haggle engine package."""

from .flow import FlowResult, ScriptedSeller, run_flow
from .gemini_writer import GeminiWriter, extract_prices, validate_wording
from .humanizer import (
    HUMANIZER_VERSION,
    detect_language,
    humanize_first_message,
    humanize_message,
)
from .haggle import (
    HaggleEngine,
    SimulatedSeller,
    State,
    TERMINAL_STATES,
    detect_lang,
    detect_prepayment_scam,
    fmt,
    parse_price,
    plausible_seller_price,
    run_haggle,
)

__all__ = [
    "FlowResult",
    "HaggleEngine",
    "ScriptedSeller",
    "SimulatedSeller",
    "State",
    "TERMINAL_STATES",
    "detect_lang",
    "detect_prepayment_scam",
    "fmt",
    "parse_price",
    "plausible_seller_price",
    "run_flow",
    "run_haggle",
    "GeminiWriter",
    "detect_language",
    "extract_prices",
    "validate_wording",
    "HUMANIZER_VERSION",
    "humanize_first_message",
    "humanize_message",
]
