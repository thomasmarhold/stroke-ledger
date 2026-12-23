# courses.py
# Courses, their tees, and their scorecards.
import math

from database import get_all, get_one, save, save_many

ONLINE = "OpenGolfAPI"      # where a scorecard came from
MANUAL = "Manual"
PAR_ONLY_TEE = "Scorecard (par only)"


# COURSES

def get_course(course_id):
    return get_one("SELECT * FROM courses WHERE course_id = ?", (course_id,))


def find_course(course_name):
    return get_one("SELECT * FROM courses WHERE course_name = ?", (course_name,))


def find_online_course(external_id):
    '''Find a saved course by the ID that OpenGolfAPI gave it.'''
    return get_one("SELECT * FROM courses WHERE source = ? AND external_id = ?", (ONLINE, external_id))


def add_course(course_name, location, source=MANUAL, external_id=None):
    '''Add a course and return its ID. If we already have it, just return its ID.'''
    course = get_one(
        "SELECT * FROM courses WHERE course_name = ? AND location = ?", (course_name, location)
    )
    if course is None:
        return save(
            "INSERT INTO courses (course_name, location, source, external_id) VALUES (?, ?, ?, ?)",
            (course_name, location, source, external_id)
        )
    if external_id is not None and course["external_id"] is None:
        save("UPDATE courses SET source = ?, external_id = ? WHERE course_id = ?",
             (source, external_id, course["course_id"]))
    return course["course_id"]


def search_saved_courses(query, state=""):
    '''Find saved courses. Every word typed must be in the name or location.'''
    matches = []
    for course in get_all("SELECT * FROM courses ORDER BY course_name"):
        text = f"{course['course_name']} {course['location']}".lower()
        found = True
        for word in query.lower().split():
            if word not in text:
                found = False
        if state != "" and not text.endswith(", " + state.lower()):
            found = False
        if found:
            matches.append(course)
    return matches


def get_recent_courses():
    '''The last 8 courses played, newest first.'''
    return get_all(
        """SELECT courses.* FROM courses
        JOIN rounds ON rounds.course_id = courses.course_id
        GROUP BY courses.course_id
        ORDER BY MAX(rounds.round_date) DESC, MAX(rounds.round_id) DESC
        LIMIT 8"""
    )


# TEES

def get_tee(tee_set_id):
    return get_one("SELECT * FROM tee_sets WHERE tee_set_id = ?", (tee_set_id,))


def get_tee_holes(tee_set_id):
    return get_all("SELECT * FROM tee_holes WHERE tee_set_id = ? ORDER BY hole_number", (tee_set_id,))


def get_tees(course_id):
    '''Every tee at a course, longest first, with its holes and a quality check.'''
    tees = get_all("SELECT * FROM tee_sets WHERE course_id = ?", (course_id,))
    for tee in tees:
        tee["holes"] = get_tee_holes(tee["tee_set_id"])
        tee["check"] = check_scorecard(tee["holes"])
        tee["yards"] = 0
        for hole in tee["holes"]:
            if hole["yardage"] is not None:
                tee["yards"] += hole["yardage"]
    return sorted(tees, key=lambda tee: tee["yards"], reverse=True)


def get_playable_tees(course_id):
    '''The tees to show as buttons. The par-only one is a last resort.'''
    all_tees = get_tees(course_id)
    tees = []
    for tee in all_tees:
        if tee["tee_name"] != PAR_ONLY_TEE:
            tees.append(tee)
    if len(tees) == 0:
        return all_tees
    return tees


def pick_default_tee(course_id, tees):
    '''The tee played most here. If there are no rounds yet, the middle tee.'''
    if len(tees) == 0:
        return None
    most_played = get_all(
        """SELECT tee_set_id FROM rounds
        WHERE course_id = ? AND tee_set_id IS NOT NULL
        GROUP BY tee_set_id
        ORDER BY COUNT(*) DESC, MAX(round_date) DESC""",
        (course_id,)
    )
    for row in most_played:
        for tee in tees:
            if tee["tee_set_id"] == row["tee_set_id"]:
                return tee
    return tees[len(tees) // 2]


def save_tee(course_id, tee, holes, source=MANUAL):
    '''Save a tee and its scorecard. A tee we already have is updated.'''
    saved = get_one(
        "SELECT * FROM tee_sets WHERE course_id = ? AND tee_name = ?", (course_id, tee["tee_name"])
    )
    if saved is None:
        tee_set_id = save(
            "INSERT INTO tee_sets (course_id, tee_name) VALUES (?, ?)", (course_id, tee["tee_name"])
        )
    else:
        tee_set_id = saved["tee_set_id"]

    save(
        """UPDATE tee_sets
        SET course_rating = ?, slope_rating = ?, tee_color = ?, gender = ?, source = ?
        WHERE tee_set_id = ?""",
        (tee["course_rating"], tee["slope_rating"], tee.get("tee_color"), tee.get("gender"),
         source, tee_set_id)
    )
    save_tee_holes(tee_set_id, holes)
    return tee_set_id


def save_tee_holes(tee_set_id, holes):
    '''Save the scorecard. REPLACE swaps out the old row when the hole already exists.'''
    values = []
    for hole in holes:
        values.append((tee_set_id, hole["hole_number"], hole["par"], hole["yardage"], hole["handicap"]))
    save_many(
        """INSERT OR REPLACE INTO tee_holes (tee_set_id, hole_number, par, yardage, handicap)
        VALUES (?, ?, ?, ?, ?)""",
        values
    )


def delete_tee(tee_set_id):
    save("DELETE FROM tee_holes WHERE tee_set_id = ?", (tee_set_id,))
    save("DELETE FROM tee_sets WHERE tee_set_id = ?", (tee_set_id,))


# SCORECARD QUALITY
# The online data is typed in by volunteers, so some scorecards are only half filled in.

def check_scorecard(holes):
    '''Look for signs of a bad scorecard. Returns a dictionary:
    problems: messages to show the golfer (empty if the scorecard is fine)
    missing_yardage: how many holes have no yardage
    wrong_pars: True if the pars cannot be right
    bad_pars: hole numbers where the par is probably made up
    '''
    if len(holes) == 0:
        return {"problems": ["there is no scorecard"], "missing_yardage": 0,
                "wrong_pars": False, "bad_pars": []}

    problems = []
    missing = []
    par_total = 0
    par_fives = 0
    for hole in holes:
        par_total += hole["par"]
        if hole["par"] == 5:
            par_fives += 1
        if hole["yardage"] is None:
            missing.append(hole["hole_number"])

    if len(missing) > 0:
        problems.append(f"{len(missing)} of {len(holes)} holes have no yardage")

    # A real 18-hole par is about 54 to 76, with no more than 6 par 5s
    average_par = par_total / len(holes)
    wrong_pars = average_par < 3 or average_par > 4.25 or par_fives > math.ceil(len(holes) / 3)
    bad_pars = []
    if wrong_pars:
        problems.append(f"the pars add up to {par_total}, which isn't realistic for {len(holes)} holes")
        bad_pars = missing

    return {"problems": problems, "missing_yardage": len(missing),
            "wrong_pars": wrong_pars, "bad_pars": bad_pars}


def get_corrected_tee(course_id):
    '''The newest tee a golfer typed in by hand, because we can trust its pars.'''
    tees = get_all(
        "SELECT * FROM tee_sets WHERE course_id = ? AND source = ? ORDER BY tee_set_id DESC",
        (course_id, MANUAL)
    )
    for tee in tees:
        holes = get_tee_holes(tee["tee_set_id"])
        if len(holes) > 0 and not check_scorecard(holes)["wrong_pars"]:
            return tee
    return None


def share_pars(course_id):
    '''Copy pars and handicaps from a corrected tee to the tees that are missing them.

    Par and handicap are the same from every tee, so the golfer only types them once.
    Yardages are never copied because every tee has its own.
    '''
    corrected = get_corrected_tee(course_id)
    if corrected is None:
        return
    good_holes = {}
    for hole in get_tee_holes(corrected["tee_set_id"]):
        good_holes[hole["hole_number"]] = hole

    for tee in get_tees(course_id):
        if tee["source"] != ONLINE:
            continue

        # Handicaps are copied as a full set, never mixed with the old ones
        missing_handicap = False
        can_copy_handicaps = True
        for hole in tee["holes"]:
            good = good_holes.get(hole["hole_number"])
            if hole["handicap"] is None:
                missing_handicap = True
            if good is None or good["handicap"] is None:
                can_copy_handicaps = False

        for hole in tee["holes"]:
            good = good_holes.get(hole["hole_number"])
            if good is not None and hole["hole_number"] in tee["check"]["bad_pars"]:
                hole["par"] = good["par"]
            if missing_handicap and can_copy_handicaps:
                hole["handicap"] = good["handicap"]
        save_tee_holes(tee["tee_set_id"], tee["holes"])


if __name__ == "__main__":
    for course in get_recent_courses():
        print(course["course_name"], "-", len(get_tees(course["course_id"])), "tees")
