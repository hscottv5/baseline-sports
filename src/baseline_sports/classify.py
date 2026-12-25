"""Decide from its keywords whether an Injury/Illness row is an injury or an illness.

The reports print one reason, Injury/Illness, for both. The words after it say which one it is:
'Left Calf; Strain' is an injury and 'NA; Flu-Like Symptoms' is an illness.

Used by `baseline load`, through transform.py. To teach it a new word, add it to a list below.
"""

import re

from .body_parts import BODY_PARTS
from .terms import TERMS

INJURY = "Injury"
ILLNESS = "Illness"
# What the reports print. A row keeps it if none of the keywords are in its text.
UNSORTED = "Injury/Illness"

# Parts of the body that are also printed with an illness, as in 'Head; Cold' or 'Chest; Illness'.
SHARED_PARTS = {"Illness", "Head", "Torso"}
# Terms that say how something is treated or feels, but not whether it is an injury.
SHARED_TERMS = {
    r"(?:non-)?surg(?:ery|ical)(?: (?:procedure|repair|recovery))?", r"procedure",
    r"return to competition reconditioning", r"reconditioning", r"rehab\w*",
    r"(?:injury )?recovery", r"(?:injury |load )?(?:management|maintenance)",
    r"pain(?: syndrome)?", r"discomfort", r"infection", r"personal reasons",
}

# Blood clots. They are printed with a limb ('Right Calf; Deep Vein Thrombosis'), so they are looked
# for before the limbs are.
CLOT_WORDS = [r"thrombosis", r"blood clots?"]
# Words that are only used for an injury, and body parts that are hurt but do not fall ill.
INJURY_WORDS = [
    r"injury", r"concussion", r"(?:post-?)? ?traumatic", r"bruised", r"cramp(?:s|ing)?",
    r"facemask",
    *(term for term in TERMS if term not in SHARED_TERMS),
    *(words.pattern for part, words in BODY_PARTS if part not in SHARED_PARTS),
]
# Words that are used for an illness. The first line has the misspellings of illness and influenza.
ILLNESS_WORDS = [
    r"il+ness", r"in?fl?uenza", r"flu", r"covid", r"virus", r"viral", r"cold", r"fever", r"sick",
    r"gastro\w*", r"gi", r"g/i", r"stomach", r"nausea", r"food poisoning", r"dehydration",
    r"respiratory", r"congestion", r"asthma", r"strep", r"pharyngitis", r"tonsil\w*",
    r"bronchitis", r"pneumonia", r"sinusitis", r"migraine", r"headache", r"ache", r"vertigo",
    r"infection", r"allerg\w*", r"skin", r"sty", r"append\w*", r"medical",
    r"health and safety protocols",
    r"dental", r"tooth", r"wisdom", r"root canal", r"oral",
]
# What is left once the illnesses are out: 'Head; Post-surgery', 'Core; Recovery'.
OTHER_INJURY_WORDS = [
    *(term for term in TERMS if term in SHARED_TERMS - {"personal reasons"}),
    r"pneumothorax",
    *(words.pattern for part, words in BODY_PARTS if part in SHARED_PARTS - {"Illness"}),
]


# Turn a list of keywords into one search that finds any of them as a whole word.
def any_of(words):
    return re.compile(rf"\b(?:{'|'.join(words)})\b", re.IGNORECASE)


# The rules, in order. The first one with a keyword in the text decides, so a row that names both
# ('Left Ankle; Sprain/Illness') is an injury.
RULES = [
    (any_of(CLOT_WORDS), ILLNESS),
    (any_of(INJURY_WORDS), INJURY),
    (any_of(ILLNESS_WORDS), ILLNESS),
    (any_of(OTHER_INJURY_WORDS), INJURY),
]


# Classify one row. This is the function transform.py calls.
def classify(injury, type_):
    """('Left Calf', 'Strain') -> 'Injury'. ('NA', 'Flu-Like Symptoms') -> 'Illness'."""
    text = f"{injury} {type_}"
    return next((category for words, category in RULES if words.search(text)), UNSORTED)
