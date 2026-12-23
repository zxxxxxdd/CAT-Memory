"""Stable surface for the bundled experimental reference-generation engine."""
from pathlib import Path
import sys
ENGINE = Path(__file__).resolve().parent / "engine"
sys.path.insert(0, str(ENGINE))
from memory import Memory, recall, run_many
__all__ = ["Memory", "recall", "run_many"]
