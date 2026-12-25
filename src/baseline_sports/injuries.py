"""Follow one injury from start to finish across the reports.

The reports have no injury number, and they change their wording along the way: 'Left Knee' can
become 'Left ACL' a week later. So each listing is reduced to a side and a body part, and a
listing continues an earlier injury of the same player when the body part matches and the player
was not off the list for more than MAX_GAP of the team's games in between.

Used by `baseline ids`. db.assign_ids calls assign once for each player.
"""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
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

    # Side and part together, such as "Left Knee".
    @property
    def body_part(self):
        return f"{self.side} {self.part}".strip()

    # Is a new listing the same kind of injury as this one?
    def fits(self, side, part):
        """A listing without a side continues either side."""
        return part == self.part and (side == self.side or not side or not self.side)

    # The columns in table order, for the INSERT in db.assign_ids.
    def values(self):
        return (self.injury_id, self.player_id, self.body_part, self.first_date, self.last_date,
                self.games_listed)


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


# Group one player's rows into injuries, and give each row its IDs.
def assign(player_id, rows, team_days):
    """Group one player's listings into injuries.

    rows: (game_date, team, reason, injury, type, side), in any order.
    team_days: team -> sorted dates it played with a report filed.
    Return the injuries, and one (injury_id, occurrence_id) for each row, in the order given.
    """
    # Every row starts with NA for both IDs. first_seen holds each injury's first date per season.
    injuries, ids, first_seen = [], [(NA, NA)] * len(rows), {}
    # Go through the listings in date order, and remember where each one was.
    for index in sorted(range(len(rows)), key=lambda i: rows[i][:2]):
        day, team, *text = rows[index]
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
        # occurrence_id: the first date in this season. An injury that runs into a new season gets
        # a new one there.
        started = first_seen.setdefault((injury.injury_id, season_of(day)), day)
        ids[index] = (injury.injury_id, started.isoformat())
    return injuries, ids
