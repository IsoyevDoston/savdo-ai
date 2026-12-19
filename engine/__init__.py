"""Savdo AI haggle engine package."""

from .flow import FlowResult, ScriptedSeller, run_flow
from .gemini_writer import GeminiWriter, detect_language, extract_prices, validate_wording
from .haggle import (
    HaggleEngine,
    SimulatedSeller,
    State,
    TERMINAL_STATES,
    detect_lang,
    fmt,
    parse_price,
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
    "fmt",
    "parse_price",
    "run_flow",
    "run_haggle",
    "GeminiWriter",
    "detect_language",
    "extract_prices",
    "validate_wording",
]
