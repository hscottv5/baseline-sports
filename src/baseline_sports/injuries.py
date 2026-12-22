"""Follow one injury from start to finish across the reports.

The reports have no injury number, and they change their wording along the way: 'Left Knee' can
become 'Left ACL' a week later. So each listing is reduced to a side and a body part, and a
listing continues an earlier injury of the same player when the body part matches and the player
was not off the list for more than MAX_GAP of the team's games in between.
"""

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import date

from .seasons import season_of
from .transform import NA

# Team games a player can go unlisted before the same body part counts as a new injury. About ten
# days. Games are counted, not days, so the All-Star break does not end an injury.
MAX_GAP = 5
INJURY_REASONS = {"Injury/Illness", "Concussion Protocol"}
UNSPECIFIED = "Unspecified"
NO_SIDE = {"Illness", "Head", "Neck", "Back", "Torso", UNSPECIFIED}

# The part named first in the text wins. If two match at the same place, the first one here wins.
BODY_PARTS = [(part, re.compile(rf"\b(?:{words})\b", re.IGNORECASE)) for part, words in [
    ("Illness", r"illness|non-? ?covid|covid|virus|viral|flu|influenza|gastro\w*|stomach|migraine|"
                r"headache|infection|sinus\w*|strep|pneumonia|bronchitis|food poisoning|"
                r"dehydration|vertigo|respiratory|tonsil\w*|cold|fever|gi|lung|appendi\w*|dental|"
                r"tooth|oral|wisdom|asthma|congestion|pharyngitis"),
    ("Head", r"concussion|head|forehead|face|facial|nasal|nose|jaw|eye\w*|orbital|oribital|mouth|"
             r"lip|chin|ear|cornea\w*|retina\w*|mandib\w*|maxill\w*|cheek\w*|tmj"),
    ("Neck", r"neck|cervic\w*|trapezius|trap"),
    ("Knee", r"knees?|acl|mcl|lcl|pcl|menisc\w*|patell\w*|tibial plateau|"
             r"(?:medial |lateral )?femoral condyle|it band|poplite\w*"),
    ("Achilles", r"achill\w*"),
    ("Calf", r"calf|calves|soleus|gastrocnemius"),
    ("Ankle", r"ankles?|anke|talus|syndesmosis|peroneal|malleol\w*|"
              r"(?:posterior tibialis|tibialis posterior)"),
    ("Toe", r"toes?|hallux|sesamoid\w*|mtp|1st mp"),
    ("Foot", r"foot|feet|mid-?foot|navicular|metatarsal|plantar\w*|heel|lisfranc|calcaneus|"
             r"retrocalcaneal|cuboid|arch|forefoot"),
    ("Lower Leg", r"lower leg|shins?|tibias?|tibial|tibialis anterior|fibulas?|fibular|"
                  r"(?:superior )?tib/fib|leg"),
    ("Hamstring", r"ham ?strings?"),
    ("Groin", r"groin|adductors?|(?:sports )?hernia|pubic|pubis|pubalgia"),
    ("Hip", r"hips?|iliac|ilium|glut\w*|pelvi\w*|labral|psoas|iliopsoas|flexor"),
    ("Thigh", r"quad\w*|thighs?|femur|femoral|rectus femoris|vastus"),
    ("Back", r"(?:mid)?back|lumbar|disc|sciatic\w*|spine|spinal|thoracic|sacr\w*|si|facet|"
             r"tail ?bone|coccyx"),
    ("Shoulder", r"shoulders?|rotator|clavicle|ac|acromioclavicular|scapula\w*|labrum|"
                 r"collarbone|sternoclavicular"),
    ("Elbow", r"elbows?|ucl|olecranon|triceps?"),
    ("Wrist", r"wrists?|scaphoid|radius|ulna\w*|forearm|tfcc|lunate"),
    ("Hand", r"hands?|fingers?|thumbs?|metacarpal|pinky|pinkie|knuckle|pip|dip|digit"),
    ("Arm", r"arm|biceps?|humerus"),
    ("Torso", r"ribs?|rib ?cage|chest|pec\w*|sternum|sternal|obliques?|abdom\w*|intercostal|"
              r"costal|torso|trunk|flank|kidney|spleen|core"),
]]
SIDE = re.compile(r"\b(left|right|bilateral)\b", re.IGNORECASE)


@dataclass
class Injury:
    injury_id: str
    player_id: str
    side: str
    part: str
    first_date: date
    last_date: date
    games_listed: int = 0

    @property
    def body_part(self):
        return f"{self.side} {self.part}".strip()

    def fits(self, side, part):
        """A listing without a side continues either side."""
        return part == self.part and (side == self.side or not side or not self.side)

    def values(self):
        return (self.injury_id, self.player_id, self.body_part, self.first_date, self.last_date,
                self.games_listed)


def side_and_part(reason, body_area, severity):
    """('Injury/Illness', 'Left ACL', 'Surgery') -> ('Left', 'Knee'). None if not an injury."""
    if reason not in INJURY_REASONS:
        return None
    if reason == "Concussion Protocol":
        return "", "Head"
    for text in (body_area, severity):
        found = [(match.start(), order, part) for order, (part, words) in enumerate(BODY_PARTS)
                 if (match := words.search(text))]
        if found:
            part = min(found)[2]
            side = SIDE.search(text)
            return ("" if part in NO_SIDE or not side else side[1].title()), part
    return "", UNSPECIFIED


def assign(player_id, rows, team_days):
    """Group one player's listings into injuries.

    rows: (game_date, team, reason, body_area, severity), in any order.
    team_days: team -> sorted dates it played with a report filed.
    Return the injuries, and one (injury_id, occurrence_id) for each row, in the order given.
    """
    injuries, ids, first_seen = [], [(NA, NA)] * len(rows), {}
    for index in sorted(range(len(rows)), key=lambda i: rows[i][:2]):
        day, team, *text = rows[index]
        found = side_and_part(*text)
        if found is None:
            continue
        days = team_days.get(team, [])

        def games_since(injury, day=day, days=days):
            return bisect_left(days, day) - bisect_right(days, injury.last_date)

        injury = next((old for old in reversed(injuries)
                       if old.fits(*found) and games_since(old) <= MAX_GAP), None)
        if injury is None:
            injury = Injury(f"{player_id}-{day:%Y%m%d}", player_id, *found, day, day)
            injuries.append(injury)
        injury.side = injury.side or found[0]
        injury.last_date = day
        injury.games_listed += 1
        started = first_seen.setdefault((injury.injury_id, season_of(day)), day)
        ids[index] = (injury.injury_id, started.isoformat())
    return injuries, ids
