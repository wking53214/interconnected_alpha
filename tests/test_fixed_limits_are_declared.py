"""The ten fixed limits of the single-vital and syndrome detectors are declared parameters, and the detectors use what is declared.

Before this, ``critical_o2``, ``hypothermia`` and the three syndrome detectors compared against numbers written into ``detectors.py``,
so the pack's declaration did not show every limit it applied. Values and reasons are unchanged (the golden digest holds that).
"""
import dataclasses

import pytest

from alpha.core import PackRegistry, PackValidationError, pack_problems
from alpha.packs.pediatric_vitals import PediatricVitalsPack, VitalsObservation

FIXED = {
    "critical_o2_below": 88.0,
    "hypothermia_temp_below": 35.0,
    "septic_shock_o2_below": 92.0,
    "septic_shock_hr_above": 140,
    "septic_shock_rr_above": 35,
    "septic_shock_temp_above": 38.5,
    "respiratory_distress_o2_below": 90.0,
    "respiratory_distress_rr_above": 45,
    "hypovolemic_shock_hr_above": 150,
    "hypovolemic_shock_o2_below": 88.0,
}


def changed(**values):
    """A pack that declares other values for the named parameters."""

    class Changed(PediatricVitalsPack):
        def parameters(self):
            return tuple(dataclasses.replace(p, value=values[p.name]) if p.name in values else p for p in super().parameters())

    return Changed()


def present(pack, key, *vitals):
    registry = PackRegistry()
    registry.register(pack)
    keys = registry.observe(pack.NAME, VitalsObservation(*vitals, None))
    return {k.name: k.present for k in keys.all_keys()}[key]


def test_every_fixed_limit_is_declared_with_its_value_and_says_it_is_unapproved():
    by_name = {p.name: p for p in PediatricVitalsPack().parameters()}
    assert {name: by_name[name].value for name in FIXED if name in by_name} == FIXED
    for name in FIXED:
        assert by_name[name].approved_by.lower().startswith("unapproved")
        assert "not independently clinically validated" in by_name[name].justification
        assert by_name[name].minimum <= by_name[name].value <= by_name[name].maximum


# (parameter, the value declared instead, the Key, a reading whose answer that change flips: heart rate, oxygen, breathing, temperature)
FLIPS = [
    ("critical_o2_below", 85.0, "critical_o2", (100, 86.0, 20, 37.0)),
    ("hypothermia_temp_below", 34.0, "hypothermia", (100, 98.0, 20, 34.5)),
    ("septic_shock_o2_below", 91.0, "septic_shock", (145, 91.5, 40, 39.0)),
    ("septic_shock_hr_above", 150, "septic_shock", (145, 91.0, 40, 39.0)),
    ("septic_shock_rr_above", 42, "septic_shock", (145, 91.0, 40, 39.0)),
    ("septic_shock_temp_above", 39.5, "septic_shock", (145, 91.0, 40, 39.0)),
    ("respiratory_distress_o2_below", 89.0, "respiratory_distress", (100, 89.5, 50, 37.0)),
    ("respiratory_distress_rr_above", 55, "respiratory_distress", (100, 89.0, 50, 37.0)),
    ("hypovolemic_shock_hr_above", 160, "hypovolemic_shock", (155, 87.0, 20, 37.0)),
    ("hypovolemic_shock_o2_below", 86.0, "hypovolemic_shock", (155, 87.0, 20, 37.0)),
]


@pytest.mark.parametrize("name, value, key, vitals", FLIPS, ids=[f[0] for f in FLIPS])
def test_the_detector_uses_the_declared_limit(name, value, key, vitals):
    assert present(PediatricVitalsPack(), key, *vitals) is True
    assert present(changed(**{name: value}), key, *vitals) is False


def test_the_reason_states_the_limit_that_was_used():
    registry = PackRegistry()
    registry.register(changed(critical_o2_below=85.5, hypothermia_temp_below=34.0))
    keys = registry.observe("pediatric_vitals", VitalsObservation(100, 98.0, 20, 37.0, None))
    reasons = {k.name: k.reason for k in keys.all_keys()}
    assert reasons["critical_o2"] == "O2 98.0% >= 85.5%"
    assert reasons["hypothermia"] == "Temp 37.0 < 34.0"


def test_warning_o2_excludes_by_the_declared_critical_limit():
    # oxygen 86: below the warning limit for an unknown age (91); critical at 88, only a warning once the critical limit is 85
    assert present(PediatricVitalsPack(), "warning_o2", 100, 86.0, 20, 37.0) is False
    assert present(changed(critical_o2_below=85.0), "warning_o2", 100, 86.0, 20, 37.0) is True


def test_a_critical_oxygen_limit_not_below_every_warning_limit_is_refused():
    problems = pack_problems(changed(critical_o2_below=90.0))  # neonatal and infant warn below 90
    assert any("critical_o2_below" in p and "neonatal_o2_low" in p for p in problems), problems
    with pytest.raises(PackValidationError):
        PackRegistry().register(changed(critical_o2_below=90.0))


def test_the_fixed_limits_used_are_the_copies_the_registry_validated():
    """A pack that declares the real limits at registration and another limit afterwards is observed with the registered one."""

    class Drifting(PediatricVitalsPack):
        calls = 0

        def parameters(self):
            type(self).calls += 1
            declared = super().parameters()
            if type(self).calls == 1:
                return declared
            return tuple(dataclasses.replace(p, value=85.0) if p.name == "critical_o2_below" else p for p in declared)

    assert present(Drifting(), "critical_o2", 100, 86.0, 20, 37.0) is True
