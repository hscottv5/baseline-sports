"""Sort the text of an injury into what is hurt (injury) and what kind it is (type).

The reports are meant to print 'Left Calf; Strain', with the body part before the semicolon and the
kind after it. Many print it all before the semicolon instead: 'Right ACL Repair / Surgery',
'Left Ankle Sprain'. This file moves the words that name a kind of injury or a treatment to type.

Used by `baseline load`, through transform.py.
"""

import re

# Every word or phrase that belongs in type. Longer phrases come before the shorter ones inside
# them, because the first match wins. To move another word, add it here.
TERMS = [
    # Surgery and other treatment
    r"(?:non-)?surg(?:ery|ical)(?: (?:procedure|repair|recovery))?", r"repair", r"arthroscopy",
    r"reconstruction", r"procedure", r"(?:face )?mask", r"splints?", r"brace",
    # Coming back, or being looked after
    r"return to competition reconditioning", r"reconditioning", r"rehab\w*",
    r"(?:injury )?recovery", r"(?:injury |load )?(?:management|maintenance)", r"injury",
    # Tears, breaks, sprains and strains ('spain' is a misprint of sprain)
    r"(?:partially )?torn", r"tear", r"ruptured?",
    r"(?:stress |avulsion )?fracture(?: \(jones fracture\))?",
    r"stress reaction", r"(?:low grade|grade \d)", r"sprain", r"spain", r"strain",
    # Knocks and displaced parts
    r"contusion", r"(?:bone )?bruise", r"laceration", r"abrasion", r"impaction", r"impingement",
    r"subluxation", r"dislocation", r"separation", r"hyperextension", r"herniation", r"stinger",
    r"pointer",
    # Pain and swelling
    r"sore(?:ness)?", r"tightness", r"stiffness", r"spasms?", r"pain(?: syndrome)?", r"discomfort",
    r"swelling", r"effusion", r"(?:boney )?edema", r"inflammation", r"irritation", r"infection",
    # Conditions of a joint or tendon
    r"tendinitis", r"tendonitis", r"tendinopathy", r"tendinosis", r"tenosynovitis", r"fasciitis",
    r"bursitis", r"capsulitis", r"synovitis", r"arthritis",
    # Printed together with a kind: 'Right Wrist Sprain/Personal Reasons'
    r"personal reasons",
]
TERM = rf"(?<![\w-])(?:{'|'.join(TERMS)})(?![\w-])"
# One term, or several joined by a space, slash, comma or dash: 'Repair / Surgery' stays together.
TERM_GROUP = re.compile(rf"{TERM}(?:[\s/,-]+{TERM})*", re.IGNORECASE)
# What can be left dangling at the ends of the injury once the terms are gone.
LEFTOVERS = " /,-&"


# Move the terms from one row's injury to its type. Nothing is dropped, only moved.
def sort_terms(injury, type_):
    """('Right ACL Repair / Surgery', '') -> ('Right ACL', 'Repair / Surgery')"""
    groups = TERM_GROUP.findall(injury)
    if not groups:
        return injury, type_
    # What is left names the body part. A slash before a removed term goes with it.
    injury = " ".join(TERM_GROUP.sub(" ", injury).split()).replace(" /", "/").strip(LEFTOVERS)
    # The terms that were moved come first, then what the report already had as the type.
    moved = ", ".join(groups)
    return injury, f"{moved}; {type_}" if type_ else moved
