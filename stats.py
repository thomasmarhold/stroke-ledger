# stats.py
# Works out what the scores say. Uses pandas, like the campus cafe notebook.
import pandas as pd

from database import get_all


def load_holes(golfer_id):
    '''Every hole a golfer has played, as a DataFrame.'''
    rows = get_all(
        """SELECT holes.* FROM holes
        JOIN rounds ON holes.round_id = rounds.round_id
        WHERE rounds.golfer_id = ?""",
        (golfer_id,)
    )
    holes = pd.DataFrame(rows)
    if len(holes) > 0:
        holes["to_par"] = holes["score"] - holes["par"]
    return holes


def get_scoring_cost(holes):
    '''Group the holes by result and add up what each group cost against par.'''
    groups = {
        "Birdie or better": holes[holes["to_par"] < 0],
        "Par": holes[holes["to_par"] == 0],
        "Bogey": holes[holes["to_par"] == 1],
        "Double bogey or worse": holes[holes["to_par"] >= 2]
    }
    results = []
    for label, group in groups.items():
        results.append({
            "label": label,
            "holes": len(group),
            "share": len(group) / len(holes),
            "strokes": int(group["to_par"].sum())
        })
    return results


def get_average_by_par(holes):
    '''Average score against par on par 3s, par 4s and par 5s.'''
    results = []
    for par in [3, 4, 5]:
        group = holes[holes["par"] == par]
        if len(group) > 0:
            results.append({"par": par, "holes": len(group), "average": group["to_par"].mean()})
    return results


def get_round_stats(holes):
    '''Putts, greens and fairways for one round. Only counts holes where they were entered.'''
    stats = {"putts": 0, "putt_holes": 0, "greens_hit": 0, "fairways_hit": 0, "fairway_holes": 0}
    for hole in holes:
        if hole["putts"] is not None:
            stats["putt_holes"] += 1
            stats["putts"] += hole["putts"]
            if hole["gir"]:
                stats["greens_hit"] += 1
        if hole["fairway"] is not None:
            stats["fairway_holes"] += 1
            if hole["fairway"] == "Hit":
                stats["fairways_hit"] += 1
    return stats


def add_up_holes(holes):
    '''Totals for the Out, In and Total rows of a scorecard.
    A total is None if any hole is missing that number.'''
    if len(holes) == 0:
        return None
    totals = {"holes": len(holes)}
    for column in ["par", "yardage", "score", "putts"]:
        total = 0
        for hole in holes:
            if hole.get(column) is None:
                total = None
                break
            total += hole[column]
        totals[column] = total
    return totals


if __name__ == "__main__":
    my_holes = load_holes(1)
    for result in get_scoring_cost(my_holes):
        print(result["label"], result["holes"], "holes", result["strokes"], "strokes")
