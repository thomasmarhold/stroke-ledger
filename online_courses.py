# online_courses.py
# Finds courses on OpenGolfAPI (a free website with course data) and saves them.
import json
import os

import requests

from checks import check_tee, check_tee_holes
from courses import (ONLINE, MANUAL, PAR_ONLY_TEE, add_course, delete_tee, find_online_course,
                     get_tees, save_tee, share_pars)
from database import FOLDER, get_one

API_URL = "https://api.opengolfapi.org/api/v1"
CREDIT = "© OpenStreetMap contributors (ODbL 1.0) via OpenGolfAPI"
CONNECTION_MESSAGE = ("Could not reach OpenGolfAPI. Check your internet connection. "
                      "If that is fine, the daily limit may be used up, so try again tomorrow.")

with open(os.path.join(FOLDER, "data", "us_states.json")) as file:
    US_STATES = json.load(file)


def fetch(path, options={}):
    '''Ask OpenGolfAPI for data. Returns a dictionary, or None if it did not work.'''
    headers = {"User-Agent": "golf-analytics-portfolio-project"}
    try:
        response = requests.get(API_URL + path, params=options, headers=headers, timeout=10)
        if response.status_code != 200:
            return None
        return response.json()
    except (requests.RequestException, ValueError):
        return None


# SEARCHING

def summarize(course):
    '''Keep only the parts of an online course that the search page needs.'''
    return {
        "external_id": course["id"],
        "course_name": course.get("course_name") or course.get("name"),
        "location": get_location(course),
        "state": course.get("state") or ""
    }


def get_location(course):
    parts = []
    for key in ["city", "state"]:
        if course.get(key):
            parts.append(course[key].strip())
    if len(parts) == 0:
        return "Unknown location"
    return ", ".join(parts)


def get_courses_in_state(state):
    '''Every course in a state, A to Z. The website sends 500 at a time.'''
    courses = []
    for offset in range(0, 5000, 500):
        data = fetch(f"/courses/state/{state}", {"limit": 500, "offset": offset})
        if data is None:
            return None
        for course in data["courses"]:
            courses.append(summarize(course))
        if len(data["courses"]) < 500:
            break
    return sorted(courses, key=lambda course: course["course_name"].lower())


def search_online_courses(query, state=""):
    '''Search by name, by state, or both. Returns None if the website is down.'''
    words = query.lower().split()
    if len(words) == 0:
        return get_courses_in_state(state)

    # The website only matches exact phrases, so "mercer west" misses
    # "Mercer Oaks West". Searching the longest word too finds those.
    phrase = " ".join(words)
    searches = [phrase]
    longest_word = max(words, key=len)
    if longest_word != phrase:
        searches.append(longest_word)

    exact_matches = []
    other_matches = []
    ids_seen = []
    for search in searches:
        options = {"q": search, "limit": 100}
        if state != "":
            options["state"] = state
        data = fetch("/courses/search", options)
        if data is None:
            return None

        for online_course in data["courses"]:
            course = summarize(online_course)
            name = course["course_name"].lower()
            text = name + " " + course["location"].lower()
            if course["external_id"] in ids_seen:
                continue
            if state != "" and course["state"] != state:
                continue
            if not all(word in text for word in words):
                continue
            ids_seen.append(course["external_id"])
            if phrase in name:
                exact_matches.append(course)
            else:
                other_matches.append(course)

    exact_matches.sort(key=lambda course: course["course_name"].lower())
    other_matches.sort(key=lambda course: course["course_name"].lower())
    return exact_matches + other_matches


# SAVING A COURSE

def get_hole_rows(data, color):
    '''Pull one tee's scorecard out of the online data.'''
    rows = []
    for hole in data["holes_data"]:
        yardages = hole.get("yardages") or {}
        rows.append({
            "hole_number": hole.get("number"),
            "par": hole.get("par"),
            "yardage": yardages.get(color),
            "handicap": hole.get("handicap_index")
        })
    return rows


def read_online_tees(data, course_name, location):
    '''Check every tee in the online data. Returns (list of (tee, holes), errors).'''
    scorecards = []
    all_errors = []
    online_tees = data.get("tees") or []

    names = []
    for online_tee in online_tees:
        names.append(online_tee.get("tee_name") or online_tee.get("tee_color") or "Tee")

    for online_tee, name in zip(online_tees, names):
        # Some courses have Red tees for men and for women, so add the gender to the name
        if names.count(name) > 1 and online_tee.get("gender"):
            name = f"{name} ({online_tee['gender']})"
        color = (online_tee.get("tee_color") or name).lower()

        tee, errors = check_tee(course_name, location, name,
                                online_tee.get("course_rating"), online_tee.get("slope"))
        holes, hole_errors = check_tee_holes(get_hole_rows(data, color))
        tee["tee_color"] = color
        tee["gender"] = online_tee.get("gender")
        scorecards.append((tee, holes))
        for error in errors + hole_errors:
            all_errors.append(f"{name} tees: {error}")

    # No tees online, but we can still save the par of each hole
    if len(online_tees) == 0:
        tee, errors = check_tee(course_name, location, PAR_ONLY_TEE, None, None)
        holes, hole_errors = check_tee_holes(get_hole_rows(data, ""))
        scorecards.append((tee, holes))
        all_errors = errors + hole_errors
    return scorecards, all_errors


def import_course(external_id):
    '''Download a course and save it. Returns (course_id, error message).

    This runs every time an online course is opened, so our copy stays up to date.
    Tees the golfer fixed by hand are never changed.
    '''
    data = fetch("/courses/" + external_id)
    if data is None:
        return None, CONNECTION_MESSAGE

    saved = find_online_course(external_id)
    if saved is None:
        course_name = data.get("course_name") or data.get("name")
        location = get_location(data)
    else:
        course_name = saved["course_name"]
        location = saved["location"]

    # Check everything first, so a bad scorecard saves nothing
    scorecards = []
    if data.get("holes_data"):
        scorecards, errors = read_online_tees(data, course_name, location)
        if len(errors) > 0:
            return None, f"The online scorecard for {course_name} has problems: {' '.join(errors)}"

    course_id = add_course(course_name, location, ONLINE, external_id)
    fixed_by_hand = []
    for tee in get_tees(course_id):
        if tee["source"] == MANUAL:
            fixed_by_hand.append(tee["tee_name"].lower())
    for tee, holes in scorecards:
        if tee["tee_name"].lower() not in fixed_by_hand:
            save_tee(course_id, tee, holes, ONLINE)

    if data.get("tees"):
        remove_par_only_tee(course_id)
    share_pars(course_id)
    return course_id, None


def remove_par_only_tee(course_id):
    '''Once a course has real tees, the par-only one is not needed (unless a round used it).'''
    for tee in get_tees(course_id):
        used = get_one("SELECT * FROM rounds WHERE tee_set_id = ?", (tee["tee_set_id"],))
        if tee["tee_name"] == PAR_ONLY_TEE and used is None:
            delete_tee(tee["tee_set_id"])


if __name__ == "__main__":
    results = search_online_courses("mercer oaks", "NJ")
    if results is None:
        print(CONNECTION_MESSAGE)
    else:
        for course in results:
            print(course["course_name"], "-", course["location"])
