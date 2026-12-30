"""The pediatric-vitals domain pack: today's detectors, declared under the ``alpha.core.DomainPack`` contract.

What is declared: every limit the detectors compare against, as 45 bounded parameters. 35 are the age-group threshold table
(``PEDIATRIC_NORMS``). 10 are the limits that do not depend on age (``FIXED_LIMITS``), read by ``critical_o2``, ``hypothermia``
and the three multi-vital syndrome detectors (``septic_shock``, ``respiratory_distress``, ``hypovolemic_shock``).

Approval, stated plainly: nobody has approved these values. Heart rate, respiratory rate and newborn fever limits were re-derived on 2026-11-23
from published references (see ``thresholds.py``); the rest were copied from OBSERVE's ``observe_consolidated.py``. None are
independently clinically validated. The declaration says so in ``approved_by`` and ``justification`` instead of naming an approver, and
``approval_date`` holds the date of this declaration. Replacing that text with a real reviewer is the pack owner's decision.
"""

from typing import Tuple

from zeta import KeySet

from ...core import DomainPack, Parameter
from .detectors import ALL_DETECTORS
from .registry import observe
from .thresholds import AGE_GROUPS, FIXED_LIMITS, PEDIATRIC_NORMS, limits_from, norms_from
from .vitals import VitalsObservation

_DECLARED_ON = "2026-11-13"
_APPROVED_BY = "unapproved: provisional proxies re-derived 2026-11-23 from Fleming 2011, Goldstein 2005 and AAP 2021 (oxygen and other fever limits copied from OBSERVE observe_consolidated.py:113-119); no clinical reviewer has approved these values"
_JUSTIFICATION = (
    "Heart rate, respiratory rate and newborn fever limits re-derived from published references because OBSERVE's low heart-rate limit rose with age; "
    "oxygen and other fever limits unchanged from OBSERVE; not independently clinically validated (see README section 4 before relying on them)."
)

# name of the table column -> (what it limits, minimum, maximum), bounds wide enough for any real reading of that quantity
_COLUMNS = {
    "hr_high": ("heart rate above which tachycardia is present (beats per minute)", 20.0, 300.0),
    "hr_low": ("heart rate below which bradycardia is present (beats per minute)", 20.0, 300.0),
    "rr_high": ("respiratory rate above which tachypnea is present (breaths per minute)", 5.0, 120.0),
    "o2_low": ("oxygen saturation below which warning_o2 is present (percent)", 50.0, 100.0),
    "temp_high": ("temperature above which fever is present (degrees Celsius)", 30.0, 45.0),
}

_FIXED_DECLARED_ON = "2026-12-30"
_FIXED_APPROVED_BY = "unapproved: copied from OBSERVE observe_consolidated.py:292-340 and 517-534; no clinical reviewer has approved these values"
_FIXED_JUSTIFICATION = (
    "Unchanged from OBSERVE; not re-derived from published references and not independently clinically validated "
    "(see README section 4 before relying on them)."
)

# name of a limit that does not depend on age -> (what it limits, minimum, maximum), the same bounds as the column of that quantity
_FIXED = {
    "critical_o2_below": ("oxygen saturation below which critical_o2 is present (percent)", 50.0, 100.0),
    "hypothermia_temp_below": ("temperature below which hypothermia is present (degrees Celsius)", 30.0, 45.0),
    "septic_shock_o2_below": ("septic_shock needs oxygen saturation below this (percent)", 50.0, 100.0),
    "septic_shock_hr_above": ("septic_shock needs heart rate above this (beats per minute)", 20.0, 300.0),
    "septic_shock_rr_above": ("septic_shock needs respiratory rate above this (breaths per minute)", 5.0, 120.0),
    "septic_shock_temp_above": ("septic_shock needs temperature above this (degrees Celsius)", 30.0, 45.0),
    "respiratory_distress_o2_below": ("respiratory_distress needs oxygen saturation below this (percent)", 50.0, 100.0),
    "respiratory_distress_rr_above": ("respiratory_distress needs respiratory rate above this (breaths per minute)", 5.0, 120.0),
    "hypovolemic_shock_hr_above": ("hypovolemic_shock needs heart rate above this (beats per minute)", 20.0, 300.0),
    "hypovolemic_shock_o2_below": ("hypovolemic_shock needs oxygen saturation below this (percent)", 50.0, 100.0),
}


class PediatricVitalsPack(DomainPack):
    NAME = "pediatric_vitals"
    VERSION = "0.2.0"
    DOMAIN = "clinical"
    KEYS: Tuple[str, ...] = (
        "critical_o2",
        "warning_o2",
        "tachycardia",
        "bradycardia",
        "tachypnea",
        "fever",
        "hypothermia",
        "septic_shock",
        "respiratory_distress",
        "hypovolemic_shock",
    )

    def parameters(self) -> Tuple[Parameter, ...]:
        out = []
        for group, row in PEDIATRIC_NORMS.items():
            for column, value in row.items():
                description, minimum, maximum = _COLUMNS[column]
                out.append(Parameter(
                    name=f"{group}_{column}", value=value, minimum=minimum, maximum=maximum,
                    description=f"{group}: {description}", approved_by=_APPROVED_BY,
                    approval_date=_DECLARED_ON, justification=_JUSTIFICATION,
                ))
        for name, value in FIXED_LIMITS.items():
            description, minimum, maximum = _FIXED[name]
            out.append(Parameter(
                name=name, value=value, minimum=minimum, maximum=maximum, description=description,
                approved_by=_FIXED_APPROVED_BY, approval_date=_FIXED_DECLARED_ON, justification=_FIXED_JUSTIFICATION,
            ))
        return tuple(out)

    def parameter_problems(self, parameters):
        by_name = {p.name: p.value for p in parameters}
        out = [f"{group}_hr_low ({by_name[f'{group}_hr_low']}) is not below {group}_hr_high ({by_name[f'{group}_hr_high']})"
               for group in AGE_GROUPS if not by_name[f"{group}_hr_low"] < by_name[f"{group}_hr_high"]]
        # warning_o2 excludes critical_o2: a critical limit at or above a warning limit would leave that group no warning at all
        critical = by_name["critical_o2_below"]
        return out + [f"critical_o2_below ({critical}) is not below {group}_o2_low ({by_name[f'{group}_o2_low']})"
                      for group in AGE_GROUPS if not critical < by_name[f"{group}_o2_low"]]

    def adopt_parameters(self, parameters):
        """Registration hands over the copies it validated; the threshold table and the fixed limits are built from them, not from a later call to parameters()."""
        self._norms_cache = norms_from(parameters)
        self._limits_cache = limits_from(parameters)

    def _norms(self):
        """The threshold table, built once from this pack's parameters: the values the registry validated are the values used."""
        if not hasattr(self, "_norms_cache"):
            self._norms_cache = norms_from(self.parameters())
        return self._norms_cache

    def _limits(self):
        """The fixed limits, built once from this pack's parameters, in the same way as the threshold table."""
        if not hasattr(self, "_limits_cache"):
            self._limits_cache = limits_from(self.parameters())
        return self._limits_cache

    def observe(self, raw: VitalsObservation) -> KeySet:
        if type(raw) is not VitalsObservation:
            raise TypeError(f"PediatricVitalsPack.observe needs exactly a VitalsObservation, got {type(raw).__name__}")
        # a fresh object: its own validation runs again, so an observation edited after construction is refused here
        raw = VitalsObservation(raw.heart_rate, raw.oxygen_saturation, raw.respiratory_rate, raw.temperature, raw.age_months)
        return observe(raw, self._norms(), self._limits())


__all__ = ["PediatricVitalsPack", "ALL_DETECTORS"]
