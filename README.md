# NFL draft order if eliminated teams played for picks

A thought experiment: what would the last 15 NFL drafts have looked like if
draft order rewarded winning after elimination instead of losing?

**Page:** https://austinbrian.github.io/anti-tank/

## The rule

- Once a team is mathematically eliminated from the playoffs, it earns
  3 points per win and 1 per tie for the rest of the season.
- Most points picks first.
- Ties go to the team with more post-elimination games, then to the worse
  record (then weaker schedule).
- Playoff teams keep their real slots.

## How it's computed

`scripts/build.py` pulls game results and draft picks from
[nflverse](https://github.com/nflverse/nflverse-data) and writes
`data/draft.json`, which `index.html` loads.

Elimination is solved exactly with a small integer program per team and game
day: a team is out on the first day when no combination of remaining results
lets it finish tied or better, on win percentage, for its division or a
wild-card spot. NFL tiebreakers are not modeled, so the official elimination
date is occasionally a week earlier. Only games on days after elimination score.

The player shown at each slot is whoever was really taken at that pick number,
along with the team that really made the pick. Where that team is not the one
that earned the slot, the pick was traded (possibly more than once).
Real results are held fixed, though teams would obviously have played those
games differently under this rule.

## Rebuild

```
pip install -r requirements.txt
python scripts/build.py
```

The `Rebuild data` workflow does the same each May, or on demand.
