# Step 7: club mode

Goal: a captain uploads scorecards and gets form, suggestions and a report to share.

## 1. How it works

Create a team -> get a secret key -> upload CSV files -> read the report. Try `club/sample/batting.csv` and `bowling.csv`.

| Decision | Why |
|---|---|
| A separate database file | The LLM's SQL tool cannot open it, so no question can reach a team's data |
| Every query filters by `team_id` from the key | A team never chooses the id itself |
| Only a hash of the key is stored | A stolen database does not reveal keys |
| Uploading the same match again replaces it | Totals are never doubled |
| "Too little data" below 3 innings or 6 overs | One good day is not form |
| No win probability | That model learned from IPL matches |
| Names shown as plain text | A name with code in it cannot run in the page |

## 2. Limits to tell a captain

Scorecards hold totals, not every ball. So the app can say who scores most, but not who does well *as an opener* or *in
last overs*. The report says this itself.

## 3. The FDE part: try it with one real captain

A forward deployed engineer solves a customer's real problem, so this step matters most for FDE jobs. Only you can do it.

Ask **before** showing the app:
1. How do you choose your batting order today?
2. What do you wish you knew before a match?
3. Where do your scorecards live now?

Then watch them use it without helping. Write down where they stop. Change one thing because of it, and record it here:

| What they said or did | What I changed |
|---|---|
| | |

## 4. Interview questions

**How do you keep customers' data apart?** The key decides the team, every query filters by it, a test checks that one team
cannot see another, and the LLM has no route to that database.

**What would you change for many clubs?** Real accounts, PostgreSQL with row-level security, backups, and a way to delete a team.

**How do you deal with messy files?** Check every row, accept nothing if one is wrong, and say which line to fix and how.

**What did a user ask for that changed your design?** Fill this in after your trial. Never invent it.
