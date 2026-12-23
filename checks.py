# checks.py
# Checks everything a person or the internet gives us before it is saved.
# Each check adds a message to a list of errors, so every problem is shown at once.
import pandas as pd

from database import get_one
from courses import find_course, get_course, get_tee

SHOT_TYPES = ["Drive", "Approach", "Chip", "Putt", "Penalty"]
START_LIES = ["Tee", "Fairway", "Rough", "Sand", "Recovery", "Green"]
END_LIES = ["Fairway", "Rough", "Sand", "Recovery", "Green", "Hole", "Penalty Area", "Out of Bounds"]
FAIRWAY_RESULTS = ["Hit", "Left", "Right"]


# SMALL HELPERS

def clean(value):
    '''Strip text, and turn anything blank (including blank Excel cells) into None.'''
    if value is None or pd.isna(value):
        return None
    if isinstance(value, str):
        value = value.strip()
        if value == "":
            return None
    return value


def to_number(value):
    '''Return a number, or None if it is not one.'''
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def to_whole_number(value):
    '''Return a whole number, or None if it is not one. "4" and 4.0 both give 4.'''
    number = to_number(value)
    if number is None or number % 1 != 0:
        return None
    return int(number)


def to_date(value):
    '''Return a date as text like 2026-07-04, or None if it is not a date.'''
    if value is None:
        return None
    try:
        return pd.to_datetime(value).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return None


def in_range(number, low, high):
    return number is not None and low <= number <= high


# CHECKING A ROUND

def check_round(row, tee_set_id=None, editing_round_id=None):
    '''Check who played, where, and when. Returns (round_info, errors).'''
    errors = []
    golfer_name = clean(row.get("golfer_name"))
    round_date = to_date(clean(row.get("round_date")))

    # The web page sends a course ID. The Excel file has the course name.
    if row.get("course_id") is not None:
        course = get_course(row["course_id"])
    else:
        course = find_course(clean(row.get("course_name")))

    if golfer_name is None:
        errors.append("Round: golfer_name is required.")
    if course is None:
        errors.append(f"Round: course '{row.get('course_name')}' was not found.")
    if round_date is None:
        errors.append("Round: round_date must be a date (YYYY-MM-DD).")

    if tee_set_id is not None:
        tee = get_tee(tee_set_id)
        if tee is None or course is None or tee["course_id"] != course["course_id"]:
            errors.append("Round: those tees are not at this course.")

    if len(errors) > 0:
        return None, errors

    golfer_name = str(golfer_name)
    duplicate = get_one(
        """SELECT rounds.round_id FROM rounds
        JOIN golfers ON rounds.golfer_id = golfers.golfer_id
        WHERE golfer_name = ? AND course_id = ? AND round_date = ?""",
        (golfer_name, course["course_id"], round_date)
    )
    if duplicate is not None and duplicate["round_id"] != editing_round_id:
        errors.append(f"Round: {golfer_name} already has a round at this course on {round_date}.")

    round_info = {
        "golfer_name": golfer_name,
        "course_id": course["course_id"],
        "round_date": round_date,
        "tee_set_id": tee_set_id
    }
    return round_info, errors


def check_putts_and_fairway(row, hole, label):
    '''Check the optional stats and add them to the hole. Returns a list of errors.'''
    errors = []
    putts_typed = clean(row.get("putts"))
    feet_typed = clean(row.get("first_putt_feet"))
    fairway = clean(row.get("fairway"))

    putts = to_whole_number(putts_typed)
    if putts_typed is not None:
        if putts is None or putts < 0:
            errors.append(f"{label}: putts must be a whole number of 0 or more.")
        elif hole["score"] is not None and putts >= hole["score"]:
            errors.append(f"{label}: {putts} putts is too many for a score of {hole['score']}.")

    feet = to_number(feet_typed)
    if feet_typed is not None:
        if feet is None or feet <= 0:
            errors.append(f"{label}: first putt distance must be a number of feet above 0.")
        elif putts is None or putts == 0:
            errors.append(f"{label}: enter how many putts you took to go with the first putt distance.")

    if hole["par"] == 3:
        fairway = None          # there is no fairway to hit on a par 3
    if fairway is not None:
        fairway = str(fairway).title()
        if fairway not in FAIRWAY_RESULTS:
            errors.append(f"{label}: fairway must be Hit, Left, Right, or blank.")

    hole["putts"] = putts
    hole["first_putt_feet"] = feet
    hole["fairway"] = fairway
    return errors


def check_holes(rows):
    '''Check each hole of a round. Returns (holes, errors).'''
    holes = []
    errors = []
    numbers_used = []

    for row in rows:
        # No score means the hole was not played (like the back 9 of a 9-hole round)
        if clean(row.get("score")) is None:
            continue

        number = to_whole_number(row.get("hole_number"))
        label = f"Hole {number}"
        if not in_range(number, 1, 18):
            errors.append("Holes: hole_number must be 1 to 18.")
            continue
        if number in numbers_used:
            errors.append(f"{label}: this hole is listed twice.")
            continue
        numbers_used.append(number)

        hole = {
            "hole_number": number,
            "par": to_whole_number(row.get("par")),
            "score": to_whole_number(row.get("score")),
            "yardage": to_whole_number(row.get("yardage"))
        }
        if not in_range(hole["par"], 3, 5):
            errors.append(f"{label}: par must be 3, 4, or 5.")
        if hole["score"] is None or hole["score"] < 1:
            errors.append(f"{label}: score must be a whole number of at least 1.")
        if clean(row.get("yardage")) is not None and (hole["yardage"] is None or hole["yardage"] < 1):
            errors.append(f"{label}: yardage must be a positive whole number or blank.")

        errors.extend(check_putts_and_fairway(row, hole, label))
        holes.append(hole)

    if len(holes) == 0:
        errors.append("Holes: enter par and score for at least one hole.")
    return holes, errors


def check_shots(rows, holes):
    '''Check the optional shots from an Excel file. Returns (shots, errors).'''
    shots = []
    errors = []
    shots_used = []
    scores = {}
    for hole in holes:
        scores[hole["hole_number"]] = hole["score"]

    for row in rows:
        shot = {}
        for column, value in row.items():
            shot[column] = clean(value)
        if all(value is None for value in shot.values()):
            continue

        number = to_whole_number(shot["hole_number"])
        shot_number = to_whole_number(shot["shot_number"])
        label = f"Hole {number} shot {shot_number}"

        if number not in scores:
            errors.append(f"Shots: hole {shot['hole_number']} is not on the Holes sheet.")
            continue
        if shot_number is None or shot_number < 1:
            errors.append(f"Hole {number}: shot_number must be a whole number of at least 1.")
            continue
        if scores[number] is not None:
            if shot_number > scores[number]:
                errors.append(f"{label}: the score on this hole was only {scores[number]}.")
            if shot["end_lie"] == "Hole" and shot_number != scores[number]:
                errors.append(f"{label}: this shot went in but the score was {scores[number]}.")
        if (number, shot_number) in shots_used:
            errors.append(f"{label}: this shot is listed twice.")
        shots_used.append((number, shot_number))

        if shot["shot_type"] not in SHOT_TYPES:
            errors.append(f"{label}: shot_type must be one of {', '.join(SHOT_TYPES)}.")
        if shot["start_lie"] is not None and shot["start_lie"] not in START_LIES:
            errors.append(f"{label}: start_lie must be one of {', '.join(START_LIES)}.")
        if shot["end_lie"] is not None and shot["end_lie"] not in END_LIES:
            errors.append(f"{label}: end_lie must be one of {', '.join(END_LIES)}.")

        for column in ["start_distance", "end_distance"]:
            distance = to_number(shot[column])
            if shot[column] is not None and (distance is None or distance < 0):
                errors.append(f"{label}: {column} must be a number of 0 or more.")
            shot[column] = distance

        shot["hole_number"] = number
        shot["shot_number"] = shot_number
        shots.append(shot)

    return shots, errors


# CHECKING A COURSE SCORECARD

def check_tee(course_name, location, tee_name, rating, slope):
    '''Check the top of a scorecard. Returns (tee, errors).'''
    errors = []
    tee = {
        "course_name": clean(course_name),
        "location": clean(location),
        "tee_name": clean(tee_name),
        "course_rating": to_number(rating),
        "slope_rating": to_whole_number(slope)
    }
    if tee["course_name"] is None:
        errors.append("Course name is required.")
    if tee["location"] is None:
        errors.append("Location is required (e.g. Tampa, FL).")
    if tee["tee_name"] is None:
        errors.append("Tee name is required (e.g. Blue).")
    if clean(rating) is not None and not in_range(tee["course_rating"], 50, 90):
        errors.append("Course rating must be a number from 50 to 90, or blank.")
    if clean(slope) is not None and not in_range(tee["slope_rating"], 55, 155):
        errors.append("Slope rating must be a whole number from 55 to 155, or blank.")
    return tee, errors


def check_tee_holes(rows):
    '''Check each hole of a scorecard. Returns (holes, errors).'''
    holes = []
    errors = []
    handicaps_used = []

    for row in rows:
        par = clean(row.get("par"))
        yardage = clean(row.get("yardage"))
        handicap = clean(row.get("handicap"))
        if par is None and yardage is None and handicap is None:
            continue

        hole = {
            "hole_number": to_whole_number(row.get("hole_number")),
            "par": to_whole_number(par),
            "yardage": to_whole_number(yardage),
            "handicap": to_whole_number(handicap)
        }
        label = f"Hole {row.get('hole_number')}"
        if not in_range(hole["hole_number"], 1, 18):
            errors.append(f"{label}: hole_number must be 1 to 18.")
            continue
        if not in_range(hole["par"], 3, 5):
            errors.append(f"{label}: par must be 3, 4, or 5.")
        if yardage is not None and (hole["yardage"] is None or hole["yardage"] < 1):
            errors.append(f"{label}: yardage must be a positive whole number or blank.")
        if handicap is not None:
            if not in_range(hole["handicap"], 1, 18):
                errors.append(f"{label}: handicap must be 1 to 18 or blank.")
            elif hole["handicap"] in handicaps_used:
                errors.append(f"{label}: handicap {hole['handicap']} is used on more than one hole.")
            handicaps_used.append(hole["handicap"])
        holes.append(hole)

    if len(holes) == 0:
        errors.append("Enter par for at least one hole.")
    return holes, errors


if __name__ == "__main__":
    print(to_whole_number("4"), to_whole_number("four"), to_date("July 4 2026"))
