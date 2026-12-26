"""Import original, hash-pinned Sierra modules without altering their bodies."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "tau2"
sys.path.insert(0, str(VENDOR / "src"))

from tau2.domains.airline.data_model import FlightDB  # noqa: E402
from tau2.domains.airline.tools import AirlineTools  # noqa: E402

__all__ = ["FlightDB", "AirlineTools", "ROOT", "VENDOR"]
