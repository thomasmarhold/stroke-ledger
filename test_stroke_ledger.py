# test_stroke_ledger.py
# Checks that the program works. Run:  python3 test_stroke_ledger.py
# It uses a practice database and saved copies of the online data, so my real
# rounds are never touched and it works without the internet.
import json
import os

import pandas as pd

import app
import audit_courses
import checks
import courses
import database
import import_round
import online_courses
import rounds
import stats
import strokes_gained

SAMPLES = os.path.join(database.FOLDER, "data", "samples")
WEST_ID = "07da8618-d999-4cb2-90f8-1c2ce9cafff6"       # Mercer Oaks West


def close_to(a, b):
    return abs(a - b) < 0.001


def pretend_fetch(path, options={}):
    '''Stands in for the website. Returns the saved copies instead.'''
    file_name = "opengolf_search_mercer.json"
    if path.startswith("/courses/") and path.endswith(WEST_ID):
        file_name = "opengolf_course_mercer_oaks_west.json"
    with open(os.path.join(SAMPLES, file_name)) as file:
        return json.load(file)


def broken_fetch(path, options={}):
    '''Stands in for the website being down.'''
    return None


def make_hole(number, par, score, yardage=None, putts=None, feet=None, fairway=None):
    return {"hole_number": number, "par": par, "score": score, "yardage": yardage,
            "putts": putts, "first_putt_feet": feet, "fairway": fairway}


def make_tee(tee_name):
    return {"tee_name": tee_name, "course_rating": 71.2, "slope_rating": 128}


def make_scorecard(par=4, yardage=400):
    holes = []
    for number in range(1, 19):
        holes.append({"hole_number": number, "par": par, "yardage": yardage, "handicap": number})
    return holes


# CHECKS

def test_helpers():
    assert checks.to_whole_number("4") == 4
    assert checks.to_whole_number(4.0) == 4
    assert checks.to_whole_number("4.5") is None
    assert checks.to_whole_number("four") is None
    assert checks.to_whole_number(None) is None
    assert checks.clean("  Blue ") == "Blue"
    assert checks.clean("   ") is None
    assert checks.clean(float("nan")) is None, "a blank Excel cell should be None"
    assert checks.to_date("July 4 2026") == "2026-07-04"
    assert checks.to_date("not a date") is None


def test_check_holes():
    holes, errors = checks.check_holes([{"hole_number": 1, "par": "4", "score": "5"}])
    assert errors == []
    assert holes[0]["score"] == 5

    # A 9-hole round: holes with no score are skipped
    holes, errors = checks.check_holes([{"hole_number": 1, "par": 4, "score": 4},
                                        {"hole_number": 10, "par": 4, "score": ""}])
    assert len(holes) == 1

    # Numbers on each side of the rule (par must be 3 to 5)
    for par, error_count in [(2, 1), (3, 0), (5, 0), (6, 1)]:
        holes, errors = checks.check_holes([{"hole_number": 1, "par": par, "score": 6}])
        assert len(errors) == error_count, f"par {par}"

    bad_rows = [
        {"hole_number": 19, "par": 4, "score": 4},
        {"hole_number": 1, "par": 4, "score": 0},
        {"hole_number": 1, "par": 4, "score": 4, "yardage": -5},
        {"hole_number": 1, "par": 4, "score": 4, "putts": 4},
        {"hole_number": 1, "par": 4, "score": 4, "first_putt_feet": 10},
        {"hole_number": 1, "par": 4, "score": 4, "fairway": "Middle"}
    ]
    for row in bad_rows:
        holes, errors = checks.check_holes([row])
        assert len(errors) > 0, f"{row} should not be allowed"

    holes, errors = checks.check_holes([])
    assert len(errors) == 1, "an empty round should not be allowed"


def test_check_tee():
    tee, errors = checks.check_tee("My Course", "Tampa, FL", "Blue", "71.2", "128")
    assert errors == []
    assert tee["slope_rating"] == 128
    tee, errors = checks.check_tee("", "", "", "20", "300")
    assert len(errors) == 5, "every problem should be listed at once"
    holes, errors = checks.check_tee_holes(make_scorecard())
    assert len(holes) == 18 and errors == []
    holes, errors = checks.check_tee_holes([{"hole_number": 1, "par": 4, "handicap": 3},
                                            {"hole_number": 2, "par": 4, "handicap": 3}])
    assert len(errors) == 1, "two holes cannot have the same handicap"


# COURSES

def test_courses():
    course_id = courses.add_course("Test Course", "Tampa, FL")
    assert courses.add_course("Test Course", "Tampa, FL") == course_id, "should not be added twice"
    assert courses.get_course(course_id)["location"] == "Tampa, FL"
    assert courses.get_course(9999) is None
    assert len(courses.search_saved_courses("tampa test")) == 1
    assert len(courses.search_saved_courses("test", "NJ")) == 0

    blue = courses.save_tee(course_id, make_tee("Blue"), make_scorecard())
    courses.save_tee(course_id, make_tee("White"), make_scorecard(yardage=350))
    tees = courses.get_tees(course_id)
    assert tees[0]["tee_name"] == "Blue", "longest tees should be first"
    assert tees[0]["yards"] == 7200
    assert courses.save_tee(course_id, make_tee("Blue"), make_scorecard(yardage=410)) == blue
    assert courses.get_tees(course_id)[0]["yards"] == 7380, "the tee should be updated"


def test_scorecard_quality():
    good = courses.check_scorecard(make_scorecard())
    assert good["problems"] == []

    # Made-up data: every hole is a par 5 with no yardage
    fake = courses.check_scorecard(make_scorecard(par=5, yardage=None))
    assert fake["wrong_pars"]
    assert fake["missing_yardage"] == 18
    assert len(fake["bad_pars"]) == 18
    assert courses.check_scorecard([])["problems"] == ["there is no scorecard"]


def test_share_pars():
    course_id = courses.add_course("Half Empty Club", "Princeton, NJ")
    courses.save_tee(course_id, make_tee("Back"), make_scorecard(5, None), courses.ONLINE)
    courses.save_tee(course_id, make_tee("Middle"), make_scorecard(4, 380), courses.MANUAL)
    courses.share_pars(course_id)
    for tee in courses.get_tees(course_id):
        assert tee["holes"][0]["par"] == 4, "the fixed par should be copied"
        if tee["tee_name"] == "Back":
            assert tee["holes"][0]["yardage"] is None, "yardage should never be copied"


# ONLINE COURSES

def test_online_search():
    results = online_courses.search_online_courses("mercer west", "NJ")
    assert len(results) == 1
    assert results[0]["external_id"] == WEST_ID
    assert online_courses.search_online_courses("no such course") == []


def test_import_course():
    course_id, error = online_courses.import_course(WEST_ID)
    assert error is None
    tees = courses.get_tees(course_id)
    assert len(tees) == 5
    assert tees[0]["tee_name"] == "Black"
    assert tees[0]["yards"] == 7040
    again, error = online_courses.import_course(WEST_ID)
    assert again == course_id, "opening it twice should not make a second course"

    # A scorecard I fixed by hand has to survive the next download
    courses.save_tee(course_id, make_tee("Black"), make_scorecard(4, 333))
    online_courses.import_course(WEST_ID)
    for tee in courses.get_tees(course_id):
        if tee["tee_name"] == "Black":
            assert tee["holes"][0]["yardage"] == 333


def test_website_down():
    online_courses.fetch = broken_fetch
    assert online_courses.search_online_courses("mercer") is None
    course_id, error = online_courses.import_course(WEST_ID)
    assert course_id is None and "Could not reach" in error
    online_courses.fetch = pretend_fetch


# ROUNDS

def test_rounds():
    course = courses.find_course("Test Course")
    row = {"golfer_name": "Tester", "course_id": course["course_id"], "round_date": "2026-06-01"}
    round_info, errors = checks.check_round(row)
    assert errors == []
    round_id = rounds.save_round(round_info, [make_hole(1, 4, 5), make_hole(2, 3, 3)], [])

    saved = rounds.get_round(round_id)
    assert saved["total_score"] == 8
    assert saved["to_par"] == 1
    assert saved["holes_played"] == 2
    round_info, errors = checks.check_round(row)
    assert len(errors) == 1, "the same round twice should not be allowed"
    round_info, errors = checks.check_round(row, editing_round_id=round_id)
    assert errors == [], "but editing that round is fine"

    # Change hole 1, take off hole 2, add hole 3
    rounds.update_round(round_id, round_info, [make_hole(1, 4, 4), make_hole(3, 5, 6)])
    assert rounds.get_round(round_id)["total_score"] == 10
    numbers = []
    for hole in rounds.get_holes(round_id):
        numbers.append(hole["hole_number"])
    assert numbers == [1, 3]

    rounds.delete_round(round_id)
    assert rounds.get_round(round_id) is None
    assert rounds.get_holes(round_id) == []


# STATS

def test_stats():
    course = courses.find_course("Test Course")
    round_info = {"golfer_name": "Stats", "course_id": course["course_id"],
                  "round_date": "2026-06-02", "tee_set_id": None}
    holes = [make_hole(1, 4, 3, putts=1, fairway="Hit"), make_hole(2, 4, 4, putts=2, fairway="Left"),
             make_hole(3, 4, 5, putts=2), make_hole(4, 4, 8)]
    round_id = rounds.save_round(round_info, holes, [])
    table = stats.load_holes(rounds.get_round(round_id)["golfer_id"])

    # One birdie, one par, one bogey, one quadruple bogey
    strokes = []
    for group in stats.get_scoring_cost(table):
        assert group["share"] == 0.25
        strokes.append(group["strokes"])
    assert strokes == [-1, 0, 1, 4]
    assert stats.get_average_by_par(table) == [{"par": 4, "holes": 4, "average": 1.0}]

    round_stats = stats.get_round_stats(rounds.get_holes(round_id))
    assert round_stats["putts"] == 5
    assert round_stats["putt_holes"] == 3, "a hole with no putts typed in is not zero putts"
    assert round_stats["greens_hit"] == 2
    assert round_stats["fairways_hit"] == 1
    totals = stats.add_up_holes(rounds.get_holes(round_id))
    assert totals["score"] == 20
    assert totals["putts"] is None, "one hole has no putts, so there is no total"
    assert len(stats.load_holes(9999)) == 0


# STROKES GAINED

def test_expected_strokes():
    table = strokes_gained.BENCHMARK
    fairway = table[table["lie"] == "Fairway"].sort_values("distance")
    first = fairway.iloc[0]
    second = fairway.iloc[1]
    halfway = (first["distance"] + second["distance"]) / 2
    middle_value = (first["expected_strokes"] + second["expected_strokes"]) / 2
    assert strokes_gained.get_expected_strokes("Fairway", first["distance"]) == first["expected_strokes"]
    assert close_to(strokes_gained.get_expected_strokes("Fairway", halfway), middle_value)
    assert strokes_gained.get_expected_strokes("Hole", 0) == 0
    assert strokes_gained.get_expected_strokes("Fairway", 5000) is None, "never guess"


def test_categories():
    assert strokes_gained.get_category("Green", 10, 4) == "Putting"
    assert strokes_gained.get_category("Tee", 400, 4) == "Off the Tee"
    assert strokes_gained.get_category("Tee", 160, 3) == "Approach"
    assert strokes_gained.get_category("Rough", 30, 4) == "Around the Green"
    assert strokes_gained.get_category("Rough", 31, 4) == "Approach"


def test_strokes_gained():
    # Only yardage and putts are known. The parts have to add up to the whole hole.
    hole = make_hole(1, 4, 5, yardage=400, putts=2, feet=20)
    results = strokes_gained.get_hole_strokes_gained(hole, [])
    assert len(results) == 2
    assert results[0]["category"] == "Multiple Shots"
    assert results[1]["category"] == "Putting"
    total = results[0]["gained"] + results[1]["gained"]
    assert close_to(total, strokes_gained.get_expected_strokes("Tee", 400) - 5)

    # Nothing known except the score
    assert strokes_gained.get_hole_strokes_gained(make_hole(1, 4, 5), []) == []


# EXCEL

def write_excel(path, course_name, shots):
    with pd.ExcelWriter(path) as writer:
        round_row = {"golfer_name": "Excel", "course_name": course_name, "round_date": "2026-06-03"}
        pd.DataFrame([round_row]).to_excel(writer, sheet_name="Round", index=False)
        hole_row = {"hole_number": 1, "par": 3, "yardage": 160, "score": 3}
        pd.DataFrame([hole_row]).to_excel(writer, sheet_name="Holes", index=False)
        table = pd.DataFrame(shots, columns=import_round.COLUMNS["Shots"])
        table.to_excel(writer, sheet_name="Shots", index=False)


def test_excel_import():
    path = os.path.join(database.FOLDER, "data", "test_round.xlsx")
    shots = [[1, 1, "Approach", "7 Iron", "Tee", 160, "Green", 20],
             [1, 2, "Putt", "Putter", "Green", 20, "Green", 2],
             [1, 3, "Putt", "Putter", "Green", 2, "Hole", 0]]
    write_excel(path, "Test Course", shots)
    round_id, errors = import_round.import_round(path)
    assert errors == []
    totals, hole_counts, skipped = strokes_gained.add_up_strokes_gained(rounds.get_holes(round_id))
    assert close_to(totals["Total"], strokes_gained.get_expected_strokes("Tee", 160) - 3)
    assert len(database.get_all("SELECT * FROM clubs")) == 2, "new clubs go in the bag once"

    write_excel(path, "Not A Course", [[1, 9, "Bunt", None, "Moon", -4, "Hole", 0]])
    round_count = len(rounds.get_rounds())
    round_id, errors = import_round.import_round(path)
    assert round_id is None
    assert len(errors) == 6, "every problem should be listed at once"
    assert len(rounds.get_rounds()) == round_count, "a bad file should save nothing"
    os.remove(path)

    round_id, errors = import_round.import_round("missing.xlsx")
    assert errors == ["Could not find that file."]
    template = import_round.read_round_file(os.path.join(database.FOLDER, "data", "round_template.xlsx"))
    assert template[1] == [], "the blank template should have the right columns"


# AUDIT

def test_audit():
    data = pretend_fetch("/courses/" + WEST_ID)
    rows = audit_courses.audit_course(data)
    assert len(rows) == 5
    assert rows[0]["status"] == "complete"
    data["holes_data"][0]["yardages"] = {}
    assert audit_courses.audit_course(data)[0]["status"] == "incomplete"
    assert audit_courses.audit_course({"name": "Empty"})[0]["status"] == "no scorecard"


# THE WEBSITE

def test_pages():
    browser = app.app.test_client()         # Flask's pretend browser
    for address in ["/", "/insights", "/courses", "/courses/new", "/rounds/new", "/courses/1",
                    "/rounds/new?course_id=1", "/courses?q=mercer", "/courses?state=NJ"]:
        assert browser.get(address).status_code == 200, f"{address} did not open"
    for address in ["/rounds/9999", "/courses/9999", "/insights?golfer_id=9999"]:
        assert browser.get(address).status_code == 404, f"{address} should not exist"


def test_log_a_round_on_the_website():
    browser = app.app.test_client()
    form = {"golfer_name": "Web", "course_id": 1, "round_date": "2026-06-04"}
    for number in range(1, 19):
        form[f"par_{number}"] = 4
        form[f"score_{number}"] = 5
    form["score_1"] = 7

    response = browser.post("/rounds/new", data=form)
    assert response.status_code == 302, "a good round should be saved"
    page = browser.get(response.headers["Location"]).text
    assert "92" in page and "+20" in page
    round_id = rounds.get_rounds()[0]["round_id"]
    golfer_id = rounds.get_rounds()[0]["golfer_id"]
    page = browser.get(f"/insights?golfer_id={golfer_id}").text
    assert "6% of holes and cost 3 strokes" in page

    form["par_1"] = 9
    form["round_date"] = "2026-06-05"
    response = browser.post("/rounds/new", data=form)
    assert response.status_code == 400
    assert "par must be 3, 4, or 5" in response.text
    assert browser.post(f"/rounds/{round_id}/delete").status_code == 302
    assert rounds.get_round(round_id) is None


if __name__ == "__main__":
    database.DB_PATH = os.path.join(database.FOLDER, "data", "test.db")
    if os.path.exists(database.DB_PATH):
        os.remove(database.DB_PATH)
    database.create_tables()
    online_courses.fetch = pretend_fetch

    tests = [test_helpers, test_check_holes, test_check_tee, test_courses, test_scorecard_quality,
             test_share_pars, test_online_search, test_import_course, test_website_down, test_rounds,
             test_stats, test_expected_strokes, test_categories, test_strokes_gained,
             test_excel_import, test_audit, test_pages, test_log_a_round_on_the_website]
    for test in tests:
        test()
        print("Passed:", test.__name__)
    os.remove(database.DB_PATH)
    print(f"All {len(tests)} tests passed.")
