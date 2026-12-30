"""Assemble detector output directly into a zeta.KeySet."""

from zeta import KeySet

from .detectors import detect_all
from .thresholds import FIXED_LIMITS, PEDIATRIC_NORMS
from .vitals import VitalsObservation


def observe(v: VitalsObservation, norms=PEDIATRIC_NORMS, limits=FIXED_LIMITS) -> KeySet:
    """Run all detectors and return a ready-to-use zeta.KeySet. ``norms`` is the threshold table and ``limits`` the fixed limits (default: the declared ones)."""
    return KeySet(detect_all(v, norms, limits))
