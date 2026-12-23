# How strokes gained works in this project

Strokes gained compares each shot to what a PGA Tour player would do from the same spot.

    strokes gained = expected strokes before - expected strokes after - strokes used

Example: a Tour player takes about 2 putts from 33 feet. If I two-putt from there, I gained 0.
If I three-putt, I lost 1.

## Where the numbers come from

- Off the green: Mark Broadie, "Assessing Golfer Performance on the PGA TOUR" (2012),
  Interfaces 42(2), Table B.1. It uses Tour shots from 2003 to 2010.
- Putting: PGA Tour "Strokes Gained - Putting 2010 Baseline Probabilities", as reposted on
  TheSandTrap.com in 2011.

Both are in `data/benchmark_pga_tour.csv`. Distances are in feet on the green and yards
everywhere else.

## Rules I followed

- If a distance is between two rows of the table, go part of the way between them.
  150 yards is halfway between 140 and 160, so use the number halfway between those rows.
- If a distance is not covered by the table, skip it and say it was skipped. Never guess.
- Not every shot has to be logged. The yardage gives the tee, and the putts and first putt
  distance give the first putt. Those spots are enough to split putting from the rest.
- If several shots happened between two known spots, they are called "Multiple Shots",
  because there is no way to know which one was good or bad.
- The total only counts holes measured all the way from the tee to the cup.
- A penalty stroke counts against the shot that caused it.

## Categories

| Category | Which shots |
|---|---|
| Off the Tee | Tee shots on par 4s and 5s |
| Approach | More than 30 yards from the hole, plus tee shots on par 3s |
| Around the Green | Off the green, 30 yards or less from the hole |
| Putting | On the green |

The Tour measures "around the green" from the edge of the green. I don't have the edge, so I
measure from the hole.

## What to keep in mind

My numbers will mostly be negative because I'm being compared to Tour players. What matters
is which category is the worst and whether it gets better.
