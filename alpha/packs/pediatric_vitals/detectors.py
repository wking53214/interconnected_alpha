"""Key detectors: named, single-purpose pattern checks against a VitalsObservation.

Each function here is extracted from a scoring branch that, in the
source, existed only as one `if`/`elif` clause inline in a larger score
accumulator (RiskAdapters.heuristic and RiskAdapters.behavioral_vaccine,
observe_consolidated.py) -- never as a standalone, independently testable,
reusable unit. Extracting them is what makes them usable as named
`zeta.Key` inputs to a Lock, which needs named Keys to combine under
AND/OR/N-of-M, not one opaque accumulated score.

Two groups, extracted from two different source methods with two
different threshold styles -- preserved faithfully, not harmonized:

  - Single-vital, AGE-ADJUSTED detectors, from RiskAdapters.heuristic
    (observe_consolidated.py:292-340): critical_o2, warning_o2,
    tachycardia, bradycardia, tachypnea, fever, hypothermia.

  - Multi-vital, named-syndrome detectors using FIXED absolute
    thresholds (NOT age-adjusted), from RiskAdapters.behavioral_vaccine
    (observe_consolidated.py:517-534): septic_shock,
    respiratory_distress, hypovolemic_shock. The source does not
    age-adjust these three checks; that asymmetry is reproduced here
    exactly, not smoothed over.

Explicitly OUT OF SCOPE (not extracted, and not silently approximated):
  - The BASE_RISK score and BENIGN_PATTERN suppressions in
    behavioral_vaccine (observe_consolidated.py:506-515, 540-549) are
    score-accumulation and score-modulation logic ("reduce the score by
    N because of context Y"), not "is this named condition present"
    checks. They don't fit the Key model and are left to whatever
    governance layer wants that specific scoring behavior.
  - The per-syndrome SEVERITY WEIGHTS the source adds on top of each
    boolean match -- score += 0.40 for septic_shock, += 0.35 for
    respiratory_distress, += 0.35 for hypovolemic_shock
    (observe_consolidated.py:524, 529, 534) -- are also dropped. An
    earlier version of this docstring didn't mention this; adversarial
    review caught the omission. These weights live INSIDE the line
    range claimed as faithfully extracted, so leaving them out silently
    would have been a real misrepresentation, not a minor gap.

On Key.confidence: every detector here always produces confidence=1.0
(zeta.Key's default). This is intentional, not a placeholder -- every
check above is a deterministic threshold or boolean-AND comparison on
the given numbers, with no probabilistic uncertainty in the DETECTION
itself. The source's severity weights above are a different concept
(how much a pattern should count toward an aggregate risk score, a
governance/prioritization question) than detection confidence (how sure
are we this pattern is present, an observation question), and conflating
the two by stuffing severity into `confidence=` would misuse the field.
Neither heuristic's data-completeness confidence (observe_consolidated.py:
333-338) nor behavioral_vaccine's alert-context confidence (:553-554) is
reproduced here either -- both are properties of the SOURCE's overall
risk-fusion output, not of any single named condition, and have no home
in a per-Key model. A caller that needs severity weighting or
data-completeness confidence needs it from a different layer, not from
these detectors.
"""

from zeta import Key

from .thresholds import FIXED_LIMITS, PEDIATRIC_NORMS, get_age_group
from .vitals import VitalsObservation


# --- Single-vital, age-adjusted detectors ---
# (RiskAdapters.heuristic, observe_consolidated.py:292-340)

def _short(limit) -> str:
    """88.0 as "88" and 38.5 as "38.5": how the reasons have always written a limit."""
    return str(int(limit)) if limit == int(limit) else str(limit)


def critical_o2(v: VitalsObservation, limits=FIXED_LIMITS) -> Key:
    below = limits["critical_o2_below"]
    present = v.oxygen_saturation < below
    return Key(
        name="critical_o2",
        present=present,
        reason=f"O2 {v.oxygen_saturation}% " + (f"< {_short(below)}% (critical)" if present else f">= {_short(below)}%"),
    )


def warning_o2(v: VitalsObservation, norms=PEDIATRIC_NORMS, limits=FIXED_LIMITS) -> Key:
    # Source note (observe_consolidated.py:306-311): WARNING_O2 is an
    # `elif` under CRITICAL_O2. This is NOT a vacuous ordering: every
    # age-adjusted o2_low threshold (90/90/91/92/91) is above 88, so
    # "O2 < 88" always also satisfies "O2 < o2_low". Without excluding
    # the critical case explicitly, warning_o2 would also fire whenever
    # critical_o2 does. Reproduced here as an explicit exclusion so the
    # two remain mutually exclusive exactly as in the source.
    thresh = norms[get_age_group(v.age_months)]["o2_low"]
    present = (not critical_o2(v, limits).present) and v.oxygen_saturation < thresh
    return Key(
        name="warning_o2",
        present=present,
        reason=f"O2 {v.oxygen_saturation}% vs age-adjusted threshold {thresh}%",
    )


def tachycardia(v: VitalsObservation, norms=PEDIATRIC_NORMS) -> Key:
    thresh = norms[get_age_group(v.age_months)]["hr_high"]
    present = v.heart_rate > thresh
    return Key(name="tachycardia", present=present, reason=f"HR {v.heart_rate} vs threshold {thresh}")


def bradycardia(v: VitalsObservation, norms=PEDIATRIC_NORMS) -> Key:
    thresh = norms[get_age_group(v.age_months)]["hr_low"]
    present = v.heart_rate < thresh
    return Key(name="bradycardia", present=present, reason=f"HR {v.heart_rate} vs threshold {thresh}")


def tachypnea(v: VitalsObservation, norms=PEDIATRIC_NORMS) -> Key:
    thresh = norms[get_age_group(v.age_months)]["rr_high"]
    present = v.respiratory_rate > thresh
    return Key(name="tachypnea", present=present, reason=f"RR {v.respiratory_rate} vs threshold {thresh}")


def fever(v: VitalsObservation, norms=PEDIATRIC_NORMS) -> Key:
    thresh = norms[get_age_group(v.age_months)]["temp_high"]
    present = v.temperature > thresh
    return Key(name="fever", present=present, reason=f"Temp {v.temperature} vs threshold {thresh}")


def hypothermia(v: VitalsObservation, limits=FIXED_LIMITS) -> Key:
    below = limits["hypothermia_temp_below"]
    present = v.temperature < below
    return Key(name="hypothermia", present=present, reason=f"Temp {v.temperature} < {float(below)}")


# --- Multi-vital named-syndrome detectors, FIXED absolute thresholds ---
# (RiskAdapters.behavioral_vaccine, observe_consolidated.py:517-534)

def septic_shock(v: VitalsObservation, limits=FIXED_LIMITS) -> Key:
    o2, hr = limits["septic_shock_o2_below"], limits["septic_shock_hr_above"]
    rr, temp = limits["septic_shock_rr_above"], limits["septic_shock_temp_above"]
    present = (
        v.oxygen_saturation < o2
        and v.heart_rate > hr
        and v.respiratory_rate > rr
        and v.temperature > temp
    )
    return Key(
        name="septic_shock",
        present=present,
        reason=(f"O2<{_short(o2)} and HR>{_short(hr)} and RR>{_short(rr)} and temp>{_short(temp)}" if present
                 else "not all septic_shock conditions met"),
    )


def respiratory_distress(v: VitalsObservation, limits=FIXED_LIMITS) -> Key:
    o2, rr = limits["respiratory_distress_o2_below"], limits["respiratory_distress_rr_above"]
    present = v.oxygen_saturation < o2 and v.respiratory_rate > rr
    return Key(
        name="respiratory_distress",
        present=present,
        reason=f"O2<{_short(o2)} and RR>{_short(rr)}" if present else "not all respiratory_distress conditions met",
    )


def hypovolemic_shock(v: VitalsObservation, limits=FIXED_LIMITS) -> Key:
    hr, o2 = limits["hypovolemic_shock_hr_above"], limits["hypovolemic_shock_o2_below"]
    present = v.heart_rate > hr and v.oxygen_saturation < o2
    return Key(
        name="hypovolemic_shock",
        present=present,
        reason=f"HR>{_short(hr)} and O2<{_short(o2)}" if present else "not all hypovolemic_shock conditions met",
    )


ALL_DETECTORS = (
    critical_o2,
    warning_o2,
    tachycardia,
    bradycardia,
    tachypnea,
    fever,
    hypothermia,
    septic_shock,
    respiratory_distress,
    hypovolemic_shock,
)


_USES_NORMS = (tachycardia, bradycardia, tachypnea, fever)


def _arguments(detector, norms, limits):
    """What a detector reads: the age table, the fixed limits, or (warning_o2, which excludes critical_o2) both."""
    if detector is warning_o2:
        return norms, limits
    return (norms,) if detector in _USES_NORMS else (limits,)


def detect_all(v: VitalsObservation, norms=PEDIATRIC_NORMS, limits=FIXED_LIMITS):
    """Run every registered detector and return the resulting Keys. ``norms`` is the threshold table the age-adjusted detectors read and
    ``limits`` the fixed limits the others read.

    Guards against a copy-paste detector bug silently dropping a Key:
    registry.observe() feeds this straight into zeta.KeySet, which
    de-dupes by name with no warning, so two detectors sharing a name
    by accident would silently lose one of them with no error anywhere.
    """
    keys = [detector(v, *_arguments(detector, norms, limits)) for detector in ALL_DETECTORS]
    names = [k.name for k in keys]
    if len(names) != len(set(names)):
        dupes = sorted({n for n in names if names.count(n) > 1})
        raise AssertionError(f"detect_all() produced duplicate Key names: {dupes}")
    return keys
