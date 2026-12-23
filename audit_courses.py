# audit_courses.py
# Can the online course data be trusted? This checks a random sample of courses in
# one state and saves the results to a CSV file. My own database is not used.
# Run:  python3 audit_courses.py
import os
import random
import time

import pandas as pd

import online_courses
from courses import check_scorecard
from database import FOLDER

# Shortest and longest believable yardage for each par
NORMAL_YARDS = {3: (70, 300), 4: (200, 560), 5: (380, 700)}


def find_small_problems(online_tee, holes):
    '''Things that look off but do not stop the app from using the scorecard.'''
    problems = []
    total_yards = 0
    odd_holes = []
    handicaps = []
    for hole in holes:
        if hole["handicap"] is not None:
            handicaps.append(hole["handicap"])
        if hole["yardage"] is not None and hole["par"] in NORMAL_YARDS:
            total_yards += hole["yardage"]
            shortest, longest = NORMAL_YARDS[hole["par"]]
            if hole["yardage"] < shortest or hole["yardage"] > longest:
                odd_holes.append(hole["hole_number"])

    listed = online_tee.get("yardage")
    if listed and check_scorecard(holes)["missing_yardage"] == 0 and listed != total_yards:
        problems.append(f"listed total {listed} but holes add to {total_yards}")
    if len(odd_holes) > 0:
        problems.append(f"unusual length for par on holes {odd_holes}")
    if len(handicaps) < len(holes):
        problems.append(f"{len(holes) - len(handicaps)} holes missing handicap")
    elif len(set(handicaps)) < len(handicaps):
        problems.append("repeated hole handicaps")
    if online_tee.get("course_rating") is None or online_tee.get("slope") is None:
        problems.append("no rating/slope")
    return problems


def audit_course(data):
    '''Check every tee of one course. Returns a list of dictionaries, one per tee.'''
    course_name = data.get("course_name") or data.get("name")
    if not data.get("holes_data") or not data.get("tees"):
        return [{"course_name": course_name, "city": data.get("city"), "tee_name": "",
                 "status": "no scorecard", "problems": "no scorecard online"}]

    rows = []
    for online_tee in data["tees"]:
        name = online_tee.get("tee_name") or online_tee.get("tee_color") or "Tee"
        color = (online_tee.get("tee_color") or name).lower()
        holes = online_courses.get_hole_rows(data, color)

        if any(hole["par"] is None for hole in holes):
            big_problems = ["some holes have no par"]
            small_problems = []
        else:
            big_problems = check_scorecard(holes)["problems"]
            small_problems = find_small_problems(online_tee, holes)

        if len(big_problems) > 0:
            status = "incomplete"
        elif len(small_problems) > 0:
            status = "usable, minor issues"
        else:
            status = "complete"
        rows.append({
            "course_name": course_name, "city": data.get("city"), "tee_name": name,
            "status": status, "problems": "; ".join(big_problems + small_problems)
        })
    return rows


def run_audit(state, sample_size):
    '''Audit random courses. Returns a DataFrame, or None if the website is down.'''
    courses = online_courses.get_courses_in_state(state)
    if courses is None:
        return None
    random.seed(7)              # the same "random" courses every time
    random.shuffle(courses)

    rows = []
    for number, course in enumerate(courses[:sample_size], start=1):
        print(f"{number}. {course['course_name']}")
        data = online_courses.fetch("/courses/" + course["external_id"])
        if data is not None:
            rows.extend(audit_course(data))
        time.sleep(0.3)         # do not flood a free website with requests
    return pd.DataFrame(rows)


if __name__ == "__main__":
    state = input("State (like NJ): ").strip().upper()
    count = input("How many courses (up to 200): ").strip()
    if state not in online_courses.US_STATES or not count.isdigit():
        print("Please type a 2-letter state and a whole number.")
    else:
        results = run_audit(state, min(int(count), 200))
        if results is None or len(results) == 0:
            print(online_courses.CONNECTION_MESSAGE)
        else:
            tees = results[results["status"] != "no scorecard"]
            print()
            print("Courses checked:", results["course_name"].nunique())
            print("Courses with no scorecard:", (results["status"] == "no scorecard").sum())
            print("Tees checked:", len(tees))
            print((tees["status"].value_counts(normalize=True) * 100).round(0))
            file_name = f"course_audit_{state}.csv"
            results.to_csv(os.path.join(FOLDER, "data", file_name), index=False)
            print("Details saved to data/" + file_name)
