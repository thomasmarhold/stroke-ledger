# app.py
# The website. Each function below makes one page, and the line starting with @app.route
# says which address opens it. The pages themselves are in the templates folder.
# Run:  python3 app.py   then open http://127.0.0.1:5001
from datetime import date

from flask import Flask, abort, redirect, render_template, request, url_for

import courses
import online_courses
import rounds
import stats
import strokes_gained
from checks import check_holes, check_round, check_tee, check_tee_holes, to_whole_number
from database import create_tables

APP_NAME = "Stroke Ledger"
TEE_COLORS = ["Black", "Blue", "White", "Gold", "Red", "Green", "Silver"]

app = Flask(__name__)


# Every page gets these two, for the header and the footer
@app.context_processor
def add_to_every_page():
    return {"app_name": APP_NAME, "course_attribution": online_courses.CREDIT}


# HELPERS

def find_or_404(item):
    '''Show the "not found" page if the thing in the address does not exist.'''
    if item is None:
        abort(404)
    return item


def blank_if_none(value):
    if value is None:
        return ""
    return value


def read_hole_boxes(form, columns):
    '''Read the 18 rows of boxes on a scorecard form, like score_1 to score_18.'''
    rows = []
    for number in range(1, 19):
        row = {"hole_number": number}
        for column in columns:
            row[column] = form.get(f"{column}_{number}")
        rows.append(row)
    return rows


def fill_hole_boxes(form, holes, columns):
    '''The opposite: put saved holes into the boxes.'''
    for hole in holes:
        for column in columns:
            form[f"{column}_{hole['hole_number']}"] = blank_if_none(hole[column])


def fill_from_tee(form, tee_set_id, columns):
    '''Fill in a tee's scorecard. Pars that look made up are left blank.'''
    holes = courses.get_tee_holes(tee_set_id)
    fill_hole_boxes(form, holes, columns)
    for number in courses.check_scorecard(holes)["bad_pars"]:
        form[f"par_{number}"] = ""


def get_warning(tee):
    '''The message shown when a scorecard is incomplete, or None.'''
    if len(tee["check"]["problems"]) == 0:
        return None
    return ("You're on the right course. Its full scorecard just isn't in the online "
            "database yet: " + " and ".join(tee["check"]["problems"]) + ".")


def refresh_course(course):
    '''Get the newest scorecard for an online course. If that fails, we use our saved copy.'''
    if course["source"] == courses.ONLINE and course["external_id"] is not None:
        online_courses.import_course(course["external_id"])


def choose_tee(course_id, tees):
    '''The tee in the address (?tee_set_id=5), or the default one.'''
    tee_set_id = to_whole_number(request.args.get("tee_set_id"))
    if tee_set_id is None:
        return courses.pick_default_tee(course_id, tees)
    for tee in tees:
        if tee["tee_set_id"] == tee_set_id:
            return tee
    abort(404)


# ROUNDS

@app.route("/")
def index():
    return render_template("index.html", rounds=rounds.get_rounds())


@app.route("/rounds/new")
def new_round():
    course_id = to_whole_number(request.args.get("course_id"))
    if course_id is None:
        return show_search("round")

    course = find_or_404(courses.get_course(course_id))
    if request.args.get("fresh") != "1":
        refresh_course(course)
    tee = choose_tee(course_id, courses.get_playable_tees(course_id))

    form = {"round_date": date.today().isoformat()}
    if tee is not None:
        fill_from_tee(form, tee["tee_set_id"], ["par", "yardage"])
    return show_scorecard_form(course, tee, form)


@app.route("/rounds/new", methods=["POST"])
def save_new_round():
    course = courses.get_course(request.form.get("course_id"))
    if course is None:
        return show_search("round", ["Choose a course before entering scores."]), 400
    return save_scorecard_form(course)


@app.route("/rounds/<int:round_id>")
def round_detail(round_id):
    golf_round = find_or_404(rounds.get_round(round_id))
    holes = rounds.get_holes(round_id)

    # Add each hole's handicap from the tee that was played
    handicaps = {}
    for tee_hole in courses.get_tee_holes(golf_round["tee_set_id"]):
        handicaps[tee_hole["hole_number"]] = tee_hole["handicap"]
    front = []
    back = []
    has_stats = False
    for hole in holes:
        hole["handicap"] = handicaps.get(hole["hole_number"])
        if hole["hole_number"] <= 9:
            front.append(hole)
        else:
            back.append(hole)
        if hole["putts"] is not None or hole["fairway"] is not None:
            has_stats = True

    totals, hole_counts, skipped = strokes_gained.add_up_strokes_gained(holes)
    return render_template(
        "round_detail.html", round=golf_round, holes=holes, has_stats=has_stats,
        front=stats.add_up_holes(front), back=stats.add_up_holes(back), total=stats.add_up_holes(holes),
        quick_stats=stats.get_round_stats(holes),
        categories=strokes_gained.CATEGORIES, strokes_gained=totals, skipped=skipped
    )


@app.route("/rounds/<int:round_id>/edit")
def edit_round(round_id):
    golf_round = find_or_404(rounds.get_round(round_id))
    course = courses.get_course(golf_round["course_id"])

    form = {"golfer_name": golf_round["golfer_name"], "round_date": golf_round["round_date"]}
    fill_hole_boxes(form, rounds.get_holes(round_id),
                    ["par", "yardage", "score", "putts", "first_putt_feet", "fairway"])

    tee = courses.get_tee(golf_round["tee_set_id"])
    if request.args.get("tee_set_id"):
        # A different tee was picked: new pars and yardages, same scores
        tee = courses.get_tee(to_whole_number(request.args["tee_set_id"]))
        if tee is None or tee["course_id"] != course["course_id"]:
            abort(404)
        fill_from_tee(form, tee["tee_set_id"], ["par", "yardage"])
    return show_scorecard_form(course, tee, form, [], golf_round)


@app.route("/rounds/<int:round_id>/edit", methods=["POST"])
def save_edited_round(round_id):
    golf_round = find_or_404(rounds.get_round(round_id))
    return save_scorecard_form(courses.get_course(golf_round["course_id"]), golf_round)


@app.route("/rounds/<int:round_id>/delete", methods=["POST"])
def delete_round(round_id):
    find_or_404(rounds.get_round(round_id))
    rounds.delete_round(round_id)
    return redirect(url_for("index"))


def save_scorecard_form(course, old_round=None):
    '''Check the scorecard form, then save it as a new round or update the old one.'''
    form = request.form
    tee_set_id = to_whole_number(form.get("tee_set_id"))
    old_round_id = None
    if old_round is not None:
        old_round_id = old_round["round_id"]

    round_row = {
        "golfer_name": form.get("golfer_name"),
        "course_id": course["course_id"],
        "round_date": form.get("round_date")
    }
    hole_rows = read_hole_boxes(form, ["par", "yardage", "score", "putts", "first_putt_feet", "fairway"])
    round_info, round_errors = check_round(round_row, tee_set_id, old_round_id)
    holes, hole_errors = check_holes(hole_rows)
    errors = round_errors + hole_errors
    if len(errors) > 0:
        return show_scorecard_form(course, courses.get_tee(tee_set_id), form, errors, old_round), 400

    if old_round is None:
        round_id = rounds.save_round(round_info, holes, [])
    else:
        round_id = old_round_id
        rounds.update_round(round_id, round_info, holes)
    return redirect(url_for("round_detail", round_id=round_id))


def show_scorecard_form(course, tee, form, errors=[], old_round=None):
    '''The page where scores are typed in. Used for new rounds and for editing.'''
    tees = courses.get_playable_tees(course["course_id"])
    handicaps = {}
    warning = None

    # Every tee's numbers go to the page, so the tee buttons can switch without reloading
    tee_data = {}
    for one_tee in tees:
        hole_data = {}
        for hole in one_tee["holes"]:
            par = hole["par"]
            if hole["hole_number"] in one_tee["check"]["bad_pars"]:
                par = None
            hole_data[hole["hole_number"]] = {
                "par": par, "yardage": hole["yardage"], "handicap": hole["handicap"]
            }
        tee_data[one_tee["tee_set_id"]] = {
            "rating": one_tee["course_rating"], "slope": one_tee["slope_rating"],
            "gender": one_tee["gender"], "warning": get_warning(one_tee), "holes": hole_data,
            "fix_url": url_for("fix_tees", course_id=course["course_id"], tee_set_id=one_tee["tee_set_id"])
        }
        if tee is not None and one_tee["tee_set_id"] == tee["tee_set_id"]:
            warning = get_warning(one_tee)
            for hole in one_tee["holes"]:
                handicaps[hole["hole_number"]] = hole["handicap"]

    return render_template(
        "round_form.html", course=course, tee=tee, tees=tees, tee_data=tee_data, form=form,
        errors=errors, warning=warning, handicaps=handicaps,
        golfers=rounds.get_golfers(), old_round=old_round
    )


# INSIGHTS

@app.route("/insights")
def insights():
    golfers = rounds.get_golfers()
    golfer_id = to_whole_number(request.args.get("golfer_id"))
    if golfer_id is None and len(golfers) > 0:
        golfer_id = golfers[0]["golfer_id"]
        most_rounds = 0
        for golfer in golfers:
            round_count = len(rounds.get_rounds(golfer["golfer_id"]))
            if round_count > most_rounds:
                most_rounds = round_count
                golfer_id = golfer["golfer_id"]

    golfer_ids = []
    for golfer in golfers:
        golfer_ids.append(golfer["golfer_id"])
    if golfer_id is not None and golfer_id not in golfer_ids:
        abort(404)

    holes = stats.load_holes(golfer_id)
    if len(holes) == 0:
        return render_template("insights.html", golfers=golfers, golfer_id=golfer_id, round_count=0)

    # Only compare 18-hole rounds, or a 9-hole 42 would look like my best round ever
    golfer_rounds = rounds.get_rounds(golfer_id)
    full_rounds = []
    scores = []
    longest_bar = 1
    for golf_round in reversed(golfer_rounds):
        if golf_round["holes_played"] == 18:
            full_rounds.append(golf_round)
            scores.append(golf_round["total_score"])
            longest_bar = max(longest_bar, abs(golf_round["to_par"]))

    all_holes = []
    for golf_round in golfer_rounds:
        all_holes.extend(rounds.get_holes(golf_round["round_id"]))
    totals, hole_counts, skipped = strokes_gained.add_up_strokes_gained(all_holes)

    return render_template(
        "insights.html", golfers=golfers, golfer_id=golfer_id, round_count=len(golfer_rounds),
        full_rounds=full_rounds, scores=scores, longest_bar=longest_bar,
        cost=stats.get_scoring_cost(holes), over_par=int(holes["to_par"].sum()),
        hole_count=len(holes), by_par=stats.get_average_by_par(holes),
        putts_logged=holes["putts"].count(), first_putts_logged=holes["first_putt_feet"].count(),
        categories=strokes_gained.CATEGORIES, strokes_gained=totals, hole_counts=hole_counts
    )


# COURSES

def show_search(mode, errors=[]):
    '''The search page. mode is "round" (pick a course to log) or "course" (just looking).'''
    query = request.args.get("q", "").strip()
    state = request.args.get("state", "").upper()
    if state not in online_courses.US_STATES:
        state = ""
    results = []
    recent = []
    notice = None

    if query == "" and state == "":
        recent = courses.get_recent_courses()
    else:
        online = online_courses.search_online_courses(query, state)
        if online is None:
            notice = "Showing saved courses only. " + online_courses.CONNECTION_MESSAGE
            results = courses.search_saved_courses(query, state)
        else:
            results = online
            for course in courses.search_saved_courses(query, state):
                if course["external_id"] is None:       # typed in by hand
                    results.append(course)
            if query == "":
                results.sort(key=lambda course: course["course_name"].lower())

    return render_template(
        "round_search.html", mode=mode, query=query, state=state, states=online_courses.US_STATES,
        results=results, recent=recent, notice=notice, errors=errors
    )


@app.route("/courses")
def course_search():
    return show_search("course")


@app.route("/courses/open")
def open_course():
    '''Save a course picked from the online results, then go to it.'''
    external_id = request.args.get("external_id", "").strip()
    mode = "round"
    if request.args.get("next") == "course":
        mode = "course"
    if external_id == "":
        return show_search(mode)

    course_id, error = online_courses.import_course(external_id)
    if course_id is None:
        saved = courses.find_online_course(external_id)     # opened before, now offline
        if saved is None:
            return show_search(mode, [error]), 400
        course_id = saved["course_id"]

    # fresh=1 means we just downloaded it, so the next page does not need to
    if mode == "course":
        return redirect(url_for("course_detail", course_id=course_id, fresh=1))
    return redirect(url_for("new_round", course_id=course_id, fresh=1))


@app.route("/courses/<int:course_id>")
def course_detail(course_id):
    course = find_or_404(courses.get_course(course_id))
    if request.args.get("fresh") != "1":
        refresh_course(course)

    tees = courses.get_playable_tees(course_id)
    for tee in tees:
        front = []
        back = []
        for hole in tee["holes"]:
            if hole["hole_number"] in tee["check"]["bad_pars"]:
                hole["par"] = None
            if hole["hole_number"] <= 9:
                front.append(hole)
            else:
                back.append(hole)
        tee["front"] = stats.add_up_holes(front)
        tee["back"] = stats.add_up_holes(back)
        tee["total"] = stats.add_up_holes(tee["holes"])
        tee["warning"] = get_warning(tee)

    return render_template(
        "course_detail.html", course=course, tees=tees, selected=choose_tee(course_id, tees)
    )


@app.route("/courses/new")
def new_course():
    form = {}
    course = None
    if request.args.get("course_id"):
        # Adding a tee to a course we have: start with the pars from its longest tee
        course = find_or_404(courses.get_course(to_whole_number(request.args["course_id"])))
        tees = courses.get_tees(course["course_id"])
        if len(tees) > 0:
            fill_hole_boxes(form, tees[0]["holes"], ["par", "handicap"])
    return render_template("course_form.html", form=form, errors=[], course=course, tee_colors=TEE_COLORS)


@app.route("/courses/new", methods=["POST"])
def save_new_course():
    form = request.form
    course = None
    course_name = form.get("course_name")
    location = form.get("location")
    if form.get("course_id"):
        course = find_or_404(courses.get_course(to_whole_number(form["course_id"])))
        course_name = course["course_name"]
        location = course["location"]

    # If a name was typed, use it instead of the color button
    tee_name = form.get("tee_name_other", "").strip() or form.get("tee_name")
    tee, tee_errors = check_tee(course_name, location, tee_name,
                                form.get("course_rating"), form.get("slope_rating"))
    holes, hole_errors = check_tee_holes(read_hole_boxes(form, ["par", "yardage", "handicap"]))
    errors = tee_errors + hole_errors

    if len(errors) == 0:
        course_id = courses.add_course(tee["course_name"], tee["location"])
        for old_tee in courses.get_tees(course_id):
            if old_tee["tee_name"].lower() == tee["tee_name"].lower():
                errors.append(f"{tee['course_name']} already has {tee['tee_name']} tees.")
    if len(errors) > 0:
        return render_template("course_form.html", form=form, errors=errors, course=course,
                               tee_colors=TEE_COLORS), 400

    if tee["tee_name"].title() in TEE_COLORS:
        tee["tee_color"] = tee["tee_name"].lower()
    tee_set_id = courses.save_tee(course_id, tee, holes)
    courses.share_pars(course_id)
    return redirect(url_for("new_round", course_id=course_id, tee_set_id=tee_set_id))


@app.route("/courses/<int:course_id>/tees/<int:tee_set_id>/fix")
def fix_tees(course_id, tee_set_id):
    course = find_or_404(courses.get_course(course_id))
    tee = find_or_404(courses.get_tee(tee_set_id))
    if tee["course_id"] != course_id:
        abort(404)
    form = {
        "course_rating": blank_if_none(tee["course_rating"]),
        "slope_rating": blank_if_none(tee["slope_rating"])
    }
    fill_from_tee(form, tee_set_id, ["par", "yardage", "handicap"])
    corrected = courses.get_corrected_tee(course_id)
    copied_from = None
    if corrected is not None and corrected["tee_set_id"] != tee_set_id:
        copied_from = corrected["tee_name"]
    return render_template("tee_form.html", course=course, tee=tee, form=form, errors=[],
                           copied_from=copied_from)


@app.route("/courses/<int:course_id>/tees/<int:tee_set_id>/fix", methods=["POST"])
def save_fixed_tees(course_id, tee_set_id):
    course = find_or_404(courses.get_course(course_id))
    tee = find_or_404(courses.get_tee(tee_set_id))
    if tee["course_id"] != course_id:
        abort(404)
    form = request.form
    fixed, tee_errors = check_tee(course["course_name"], course["location"], tee["tee_name"],
                                  form.get("course_rating"), form.get("slope_rating"))
    holes, hole_errors = check_tee_holes(read_hole_boxes(form, ["par", "yardage", "handicap"]))
    errors = tee_errors + hole_errors
    if len(errors) > 0:
        return render_template("tee_form.html", course=course, tee=tee, form=form, errors=errors), 400

    tee["course_rating"] = fixed["course_rating"]
    tee["slope_rating"] = fixed["slope_rating"]
    courses.save_tee(course_id, tee, holes)
    courses.share_pars(course_id)
    return redirect(url_for("course_detail", course_id=course_id, tee_set_id=tee_set_id))


# Port 5001 because AirPlay on a Mac already uses 5000
if __name__ == "__main__":
    create_tables()
    app.run(debug=True, port=5001)
