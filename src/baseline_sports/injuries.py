"""Follow one injury from start to finish across the reports.

The reports have no injury number, and they change their wording along the way: 'Left Knee' can
become 'Left ACL' a week later. So each listing is reduced to a side and a body part, and a
listing continues an earlier injury of the same player when the body part matches and the player
was not off the list for more than MAX_GAP of the team's games in between.

An injury also gets one description, picked from everything the reports called it: see describe.
If the same body part and side is hurt again later that season, it is marked as recurrent and linked
to the first one: see link_recurrences.

Used by `baseline ids`. db.assign_ids calls assign once for each player.
"""

import re
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from .body_parts import BODY_PARTS
from .seasons import season_of
from .terms import find_side
from .transform import NA

# Team games a player can go unlisted before the same body part counts as a new injury. About ten
# days. Games are counted, not days, so the All-Star break does not end an injury.
MAX_GAP = 5
# The report's reasons that count as an injury. Every other reason gets NA for its injury ID.
INJURY_REASONS = {"Injury", "Illness", "Injury/Illness", "Concussion Protocol"}
# For an injury whose body part is not given, and the parts that have no left or right.
UNSPECIFIED = "Unspecified"
NO_SIDE = {"Illness", "Head", "Neck", "Back", "Torso", UNSPECIFIED}
# Two of these are not one problem coming back: a second cold, or two injuries nobody named.
NEVER_RECURRENT = {"Illness", UNSPECIFIED}
# Types that say how a player is being looked after, but not what is wrong. 'Surgery Recovery' does
# say, so it is not one of these.
VAGUE = re.compile(r"(?:NA|(?:injury|load|management|maintenance|recovery|rehab\w*|reconditioning|"
                   r"return to competition|[\s/,;-])+)", re.IGNORECASE)


# One injury from start to finish: a row of the injury table.
@dataclass
class Injury:
    injury_id: str
    player_id: str
    side: str
    part: str
    first_date: date
    last_date: date
    games_listed: int = 0
    # What each listing called it: (is it vague, the side it gave, the description).
    listed: list = field(default_factory=list)
    # The first injury like this one in the same season. None if this is the first.
    parent_id: str | None = None

    # Pick one side and one description for the whole injury.
    def describe(self):
        """Return (side, description), using the description the most games were listed under.

        'Injury Management' and the like are used only if nothing better was ever printed. Capital
        letters are ignored when counting, and the latest wins a tie.
        """
        # Put the injury's side in front of a description that was printed without one.
        listed = [(vague, side, text if find_side(text) else f"{self.side} {text}".strip())
                  for vague, side, text in self.listed if text != NA]
        if not listed:
            return self.side or NA, NA
        # False sorts before True, so this keeps the vague ones only if they are all vague.
        best = min(vague for vague, _, _ in listed)
        listed = [(side, text) for vague, side, text in reversed(listed) if vague == best]
        # Counter keeps the order it saw things in, so the latest comes first in a tie.
        words = Counter(text.lower() for _, text in listed).most_common(1)[0][0]
        same = [(side, text) for side, text in listed if text.lower() == words]
        side, text = Counter(same).most_common(1)[0][0]
        # The back, head and torso are followed without a side, but 'Left Eye Contusion' has one.
        return self.side or side, text

    # Is a new listing the same kind of injury as this one?
    def fits(self, side, part):
        """A listing without a side continues either side."""
        return part == self.part and (side == self.side or not side or not self.side)

    # The columns in table order, for the INSERT in db.assign_ids.
    def values(self):
        return (self.injury_id, self.player_id, self.part, *self.describe(), self.first_date,
                self.last_date, self.games_listed, self.parent_id is not None, self.parent_id)


# Work out the side and body part from the text of one listing.
def side_and_part(reason, injury, type_, side):
    """('Injury', 'ACL', 'Surgery', 'Left') -> ('Left', 'Knee'). None if not an injury."""
    # Not an injury. A concussion protocol listing has no text, but the part is known.
    if reason not in INJURY_REASONS:
        return None
    if reason == "Concussion Protocol":
        return "", "Head"
    # Usually the injury says it. If not, the type may: 'NA; Non-Covid Illness'.
    for text in (injury, type_):
        # Find every body part in the text, with where it starts, and use the first.
        found = [(match.start(), order, part) for order, (part, words) in enumerate(BODY_PARTS)
                 if (match := words.search(text))]
        if found:
            part = min(found)[2]
            # A row without a side may still have one next to the part: 'General; Right Knee'.
            side = find_side(text) if side == NA else side
            return ("" if part in NO_SIDE else side), part
    # An injury, but no body part was recognized.
    return "", UNSPECIFIED


# Find the injuries that came back, and link each one to the first.
def link_recurrences(injuries):
    """Set parent_id on one player's injuries, given in date order.

    Same means the same body part and side, whatever the type, because the reports often reword one
    injury. An injury belongs to the season it started in, so every season begins again with no
    parents.
    """
    firsts = {}
    for injury in injuries:
        if injury.part in NEVER_RECURRENT:
            continue
        side, _ = injury.describe()
        # What must match. check.py and dbt/tests compare the same columns, so change them together.
        same = (season_of(injury.first_date), injury.part, side)
        # setdefault stores the first one, and returns it for every later one.
        first = firsts.setdefault(same, injury)
        if first is not injury:
            injury.parent_id = first.injury_id


# Group one player's rows into injuries, and give each row its IDs.
def assign(player_id, rows, team_days):
    """Group one player's listings into injuries.

    rows: (game_date, team, reason, injury, type, side, injury_details), in any order.
    team_days: team -> sorted dates it played with a report filed.
    Return the injuries, and one (injury_id, occurrence_id) for each row, in the order given.
    """
    # Every row starts with NA for both IDs. first_seen holds each injury's first date per season.
    injuries, ids, first_seen = [], [(NA, NA)] * len(rows), {}
    # Go through the listings in date order, and remember where each one was.
    for index in sorted(range(len(rows)), key=lambda i: rows[i][:2]):
        day, team, *text, details = rows[index]
        # What is injured? Rows that are not injuries keep NA.
        found = side_and_part(*text)
        if found is None:
            continue
        days = team_days.get(team, [])

        # Team games between the injury's last listing and this one, not counting either.
        def games_since(injury, day=day, days=days):
            return bisect_left(days, day) - bisect_right(days, injury.last_date)

        # Continue the most recent injury that fits, or start a new one.
        injury = next((old for old in reversed(injuries)
                       if old.fits(*found) and games_since(old) <= MAX_GAP), None)
        if injury is None:
            # The injury ID is the player ID and the first date.
            injury = Injury(f"{player_id}-{day:%Y%m%d}", player_id, *found, day, day)
            injuries.append(injury)
        # A side that was missing at first can turn up later.
        injury.side = injury.side or found[0]
        # Stretch the injury to include this listing.
        injury.last_date = day
        injury.games_listed += 1
        # Keep what it was called, for describe. A concussion protocol listing has no other text.
        reason, _, type_, side = text
        if details == NA and reason == "Concussion Protocol":
            details = reason
        injury.listed.append((bool(VAGUE.fullmatch(type_)), side, details))
        # occurrence_id: the first date in this season. An injury that runs into a new season gets
        # a new one there.
        started = first_seen.setdefault((injury.injury_id, season_of(day)), day)
        ids[index] = (injury.injury_id, started.isoformat())
    link_recurrences(injuries)
    return injuries, ids
