import pytest

from baseline_sports.classify import classify


# Each of these is in a real report.
@pytest.mark.parametrize(("injury", "type_", "expected"), [
    ("Left Calf", "Strain", "Injury"),
    ("Right ACL", "Repair / Surgery", "Injury"),
    ("NA", "Surgical Recovery", "Injury"),
    ("NA", "Concussion", "Injury"),
    ("Right Lower Leg", "Infection", "Injury"),
    ("Right Lung", "Pneumothorax", "Injury"),
    ("Head", "Laceration", "Injury"),
    ("NA", "Post-Traumatic Headache", "Injury"),
    ("NA", "Flu-Like Symptoms", "Illness"),
    ("Illness", "NA", "Illness"),
    ("Non-covid", "Ilness", "Illness"),
    ("NA", "Infuenza", "Illness"),
    # A body part that is also printed with illnesses does not make it an injury.
    ("Head", "Cold", "Illness"),
    ("Chest", "Illness", "Illness"),
    ("Stomach", "Virus", "Illness"),
    # Looking after an illness does not either.
    ("Illness", "Reconditioning", "Illness"),
    ("NA", "Post Appendectomy Surgery Recovery", "Illness"),
    # A blood clot is an illness, though a limb is named.
    ("Right Shoulder", "Deep Vein Thrombosis", "Illness"),
    # Both: the injury counts.
    ("Left Ankle", "Sprain/Illness", "Injury"),
    ("NA", "Illness; Right Knee Injury Management", "Injury"),
    # Neither: the reason stays as printed.
    ("NA", "Family Reasons", "Injury/Illness"),
    ("NA", "NA", "Injury/Illness"),
])
def test_classify(injury, type_, expected):
    assert classify(injury, type_) == expected
