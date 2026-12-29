# NFL draft order if eliminated teams played for picks

A thought experiment: what would the last 15 NFL drafts have looked like if
draft order rewarded winning after elimination instead of losing?

**Page:** https://austinbrian.github.io/anti-tank/

## The rule

Once a team is out of the playoff race it earns draft points for winning.
Most points picks first; ties go to the team with more scoring games, then to
the worse record (then weaker schedule). Playoff teams keep their real slots.

The page has two dropdowns and recalculates in the browser:

**When points start**
- *Official elimination* (default): the day after the team is eliminated under
  the NFL's real tiebreakers.
- *Record alone*: the day after it can no longer even tie on win percentage for
  a playoff spot.
- *After week 10*: every team that missed the playoffs scores from week 11 on.

**Points per game**
- *Flat*: 3 for a win, 1 for a tie.
- *Opponent-weighted*: those points times the beaten team's final win
  percentage, so beating a good team is worth more.

## How it's computed

`scripts/build.py` pulls game results and draft picks from
[nflverse](https://github.com/nflverse/nflverse-data) and writes
`data/draft.json`: for each season, every non-playoff team's two elimination
dates and its late-season games (result, opponent, opponent's final record),
plus the real first-round picks. `index.html` does the scoring and ranking.

Elimination on record is solved exactly with a small integer program per team
and game day. Official elimination then walks back from that date: on each
earlier day it looks for a complete set of remaining results that puts the team
in the field under the tiebreakers in `scripts/tiebreak.py` (head-to-head,
division and conference record, common games, strength of victory, strength of
schedule). If several hundred targeted scenarios find none, the team counts as
eliminated. That is a search, not a proof, so an exotic strength-of-victory
path could occasionally be missed. The tiebreaker code reproduces all 15 real
playoff fields.

The player shown at each slot is whoever was really taken at that pick number,
along with the team that really made the pick. Real results are held fixed,
though teams would obviously have played those games differently under this rule.

## Rebuild

```
pip install -r requirements.txt
python scripts/build.py
```

The build takes several minutes. The `Rebuild data` workflow does the same each May, or on demand.
