# rounds.py
# Saves, changes, deletes and looks up rounds.
from database import get_all, get_one, save

# The same SELECT is used for one round and for the list of rounds
ROUND_SQL = """
    SELECT rounds.*, golfers.golfer_name, courses.course_name,
        tee_sets.tee_name, tee_sets.tee_color,
        COUNT(holes.hole_id) AS holes_played,
        SUM(holes.par) AS par
    FROM rounds
    JOIN golfers ON rounds.golfer_id = golfers.golfer_id
    JOIN courses ON rounds.course_id = courses.course_id
    LEFT JOIN tee_sets ON rounds.tee_set_id = tee_sets.tee_set_id
    LEFT JOIN holes ON holes.round_id = rounds.round_id
"""


# LOOKING UP

def get_golfers():
    return get_all("SELECT * FROM golfers ORDER BY golfer_name")


def get_rounds(golfer_id=None):
    '''Every round, newest first. Give a golfer_id to get only that golfer's rounds.'''
    all_rounds = get_all(
        ROUND_SQL + "GROUP BY rounds.round_id ORDER BY round_date DESC, rounds.round_id DESC"
    )
    rounds = []
    for golf_round in all_rounds:
        if golf_round["par"] is not None:
            golf_round["to_par"] = golf_round["total_score"] - golf_round["par"]
        if golfer_id is None or golf_round["golfer_id"] == golfer_id:
            rounds.append(golf_round)
    return rounds


def get_round(round_id):
    '''One round, or None if it does not exist.'''
    for golf_round in get_rounds():
        if golf_round["round_id"] == round_id:
            return golf_round
    return None


def get_holes(round_id):
    '''The holes of a round. Adds gir (green in regulation), which is worked out:
    on the green with 2 strokes left for par.'''
    holes = get_all("SELECT * FROM holes WHERE round_id = ? ORDER BY hole_number", (round_id,))
    for hole in holes:
        hole["gir"] = None
        if hole["putts"] is not None:
            hole["gir"] = hole["score"] - hole["putts"] <= hole["par"] - 2
    return holes


# SAVING

def add_golfer(golfer_name):
    '''Return the golfer's ID, adding them first if they are new.'''
    golfer = get_one("SELECT * FROM golfers WHERE golfer_name = ?", (golfer_name,))
    if golfer is None:
        return save("INSERT INTO golfers (golfer_name) VALUES (?)", (golfer_name,))
    return golfer["golfer_id"]


def add_club(golfer_id, club_name):
    '''Return the club's ID, adding it to the golfer's bag first if it is new.'''
    club = get_one(
        "SELECT * FROM clubs WHERE golfer_id = ? AND club_name = ?", (golfer_id, club_name)
    )
    if club is None:
        return save("INSERT INTO clubs (golfer_id, club_name) VALUES (?, ?)", (golfer_id, club_name))
    return club["club_id"]


def add_up_score(holes):
    total = 0
    for hole in holes:
        total += hole["score"]
    return total


def add_hole(round_id, hole):
    return save(
        """INSERT INTO holes
        (round_id, hole_number, par, score, yardage, putts, first_putt_feet, fairway)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (round_id, hole["hole_number"], hole["par"], hole["score"], hole["yardage"],
         hole["putts"], hole["first_putt_feet"], hole["fairway"])
    )


def add_shot(hole_id, club_id, shot):
    save(
        """INSERT INTO shots
        (hole_id, shot_number, shot_type, club_id, start_distance, end_distance, start_lie, end_lie)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (hole_id, shot["shot_number"], shot["shot_type"], club_id,
         shot["start_distance"], shot["end_distance"], shot["start_lie"], shot["end_lie"])
    )


def save_round(round_info, holes, shots):
    '''Save a round that has already been checked (see checks.py). Returns its ID.'''
    golfer_id = add_golfer(round_info["golfer_name"])
    round_id = save(
        """INSERT INTO rounds (golfer_id, course_id, round_date, total_score, tee_set_id)
        VALUES (?, ?, ?, ?, ?)""",
        (golfer_id, round_info["course_id"], round_info["round_date"],
         add_up_score(holes), round_info["tee_set_id"])
    )
    try:
        hole_ids = {}
        for hole in holes:
            hole_ids[hole["hole_number"]] = add_hole(round_id, hole)
        for shot in shots:
            club_id = None
            if shot["club"] is not None:
                club_id = add_club(golfer_id, str(shot["club"]))
            add_shot(hole_ids[shot["hole_number"]], club_id, shot)
    except Exception:
        delete_round(round_id)      # do not leave half a round behind
        raise                       # then show the error as usual
    return round_id


def update_round(round_id, round_info, holes):
    '''Save changes to a round. Holes are updated, not replaced, so their shots are kept.'''
    save(
        """UPDATE rounds SET golfer_id = ?, round_date = ?, total_score = ?, tee_set_id = ?
        WHERE round_id = ?""",
        (add_golfer(round_info["golfer_name"]), round_info["round_date"],
         add_up_score(holes), round_info["tee_set_id"], round_id)
    )
    old_holes = {}
    for hole in get_holes(round_id):
        old_holes[hole["hole_number"]] = hole["hole_id"]

    for hole in holes:
        if hole["hole_number"] in old_holes:
            hole_id = old_holes.pop(hole["hole_number"])
            save(
                """UPDATE holes SET par = ?, score = ?, yardage = ?, putts = ?,
                first_putt_feet = ?, fairway = ? WHERE hole_id = ?""",
                (hole["par"], hole["score"], hole["yardage"], hole["putts"],
                 hole["first_putt_feet"], hole["fairway"], hole_id)
            )
        else:
            add_hole(round_id, hole)

    # Whatever is left in old_holes was taken off the scorecard
    for hole_id in old_holes.values():
        delete_hole(hole_id)


# DELETING

def delete_hole(hole_id):
    save("DELETE FROM shots WHERE hole_id = ?", (hole_id,))
    save("DELETE FROM holes WHERE hole_id = ?", (hole_id,))


def delete_round(round_id):
    for hole in get_holes(round_id):
        delete_hole(hole["hole_id"])
    save("DELETE FROM rounds WHERE round_id = ?", (round_id,))


if __name__ == "__main__":
    for golf_round in get_rounds():
        print(golf_round["round_date"], golf_round["course_name"], golf_round["total_score"])
