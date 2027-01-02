# Step 1: data and SQL

Goal: turn 1,243 JSON files into a database whose numbers you can trust.

## 1. Do this first, yourself

Your blueprint says to type the core code yourself. Before reading `ingest/`, write this in your own
`scratch.py`, using match `335982` (the first IPL match):

1. Open `335982.json` from the zip with `json.load`. Print `data["info"]`.
2. Print `data["innings"][0]["overs"][0]["deliveries"][0]`. Find the batter, bowler and runs.
3. Loop over every ball, put batter and runs in a list, make a Pandas DataFrame, and total runs per batter.

You are right if BB McCullum has **158** and SC Ganguly has **10**.

## 2. How it works

```
ipl_json.zip -> parse.py (JSON to rows) -> load.py (rows to SQLite) -> check.py
                    uses names.py              uses schema.sql
```

A match file looks like this:

```
info      teams, date, venue, result, and a registry of name -> player id
innings   list of innings
  overs       list of overs
    deliveries    list of balls: batter, bowler, runs, extras, wickets
```

JSON nests things inside each other. A database wants flat rows. So `parse_match` walks down the
nesting and writes one row per ball, adding `match_id`, `innings`, `over` and `ball` so that each row
still knows where it came from. Those four columns together are the **primary key**: no two balls
can share them.

### The tables

| Table | One row is | Why it is separate |
|---|---|---|
| matches | a match | Venue and date are stored once, not on every ball |
| players | a player | Links by id, because two players can share a name |
| innings | an innings | Holds batting team, target and the super over flag |
| deliveries | a ball | The main facts |
| wickets | a dismissal | A ball can have more than one, and the batter facing may not be the one out |

This differs from your blueprint in two places. The blueprint put `wicket_type` on `deliveries`, but
that cannot say **who** was out in a run out. It also had no `innings` table, and step 2 needs the
target. The `documents`, `eval_questions` and club tables will come with the steps that use them.

### The cricket rules that break naive totals

| Rule | What goes wrong without it |
|---|---|
| A wide is not a ball faced; a no-ball is | Strike rate is wrong |
| Byes and leg-byes are not charged to the bowler | Economy is wrong |
| A run out is not the bowler's wicket | Wicket count is too high |
| Super over runs do not count in career stats | Career runs are too high |
| Retired hurt is not out | Average is wrong |

The ball and bowling rules live in one SQL view, `ball_facts`. A **view** is a saved query you can use
like a table. In step 3 the LLM will query this view, so it cannot forget a rule.

### Cleaning names

- **Teams:** Delhi Daredevils became Delhi Capitals, so they are merged. Deccan Chargers and Sunrisers
  Hyderabad are different franchises, so they are not.
- **Venues:** "Wankhede Stadium" and "Wankhede Stadium, Mumbai" are one ground. Feroz Shah Kotla was
  renamed Arun Jaitley Stadium. The Ahmedabad ground was demolished and rebuilt, so it stays as two.

These are judgement calls. Be ready to defend them.

### How we know it is right

1. **Unit tests** use a tiny handmade match where you can work out the answer on paper.
2. **Rules** must hold for all the data. The best one: the source stores the second-innings target
   separately from the balls, so first-innings runs + 1 must equal it.
3. **Outside figures:** 16 published career figures match exactly.

## 3. Bug and surprise log

| Found | Cause | Action |
|---|---|---|
| Match 419155 has 121 legal balls | The source marks a miscounted seven-ball over. The data is right; the rule was too strict | Named exception in `check.py` |
| Delhi, Mohali and Pune grounds appeared twice | Renamed grounds | Added aliases in `names.py` |
| Two players are called Harmeet Singh | Names are not unique | Already handled by using ids |
| Rohit Sharma had 324 sixes, published 323 | A six can be run with overthrows. The source marks it `non_boundary` | Added that column, and `four` and `six` to `ball_facts` |
| "Shaheen Afridi" quietly became Shahid Afridi | Matching on surname and first letter only | Full first names must now be similar |

Add your own rows as you go. Interviewers like these stories.

## 4. Interview questions

**Why a database and not just Pandas?**
The agent needs to answer new questions on demand. SQL is a small, checkable language that an LLM can
write, and the database can be opened read-only. Pandas would mean running LLM-written Python.

**Why SQLite? When would you change it?**
One file, no server, and this data is only about 39 MB. I would move to PostgreSQL when many users write at once
(club uploads), or when I want row-level security to separate teams.

**What is a primary key? A foreign key?**
A primary key identifies one row and blocks duplicates: loading a match twice fails. A foreign key says
a value must exist in another table: a ball cannot point to a player who does not exist.

**Why split the data into several tables?**
This is normalisation: store each fact once, so it cannot disagree with itself. The cost is joins.

**What happens if loading crashes halfway?**
Everything goes in one transaction into a temporary file, which replaces the old database only at the end.
The old database stays usable. The error names the file that failed.

**How did you check data quality?**
The three layers above. Mention the 121-ball innings: a check failed, I investigated, and the data was right.

**How do you stop SQL injection?**
Values are passed with `?`, never joined into the SQL text. The stats command also opens the database
read-only.

**How would you handle new matches each day?**
Today I rebuild everything, which takes about 3 seconds, so incremental loading is not worth the complexity
yet. With more data I would load only new match ids. Corrected old matches would need care.

## 5. How to optimise it

Measure first. For Kohli against Bumrah (159 runs off 108 balls faced, out 5 times):

| Version | Time for one query |
|---|---|
| Without the batter and bowler indexes | 11.6 ms |
| With them | 0.09 ms |

An **index** is like the index of a book: the database jumps to the matching rows and does not read all
295,732. The cost is a bigger file and slower loading.

Next options, only if measurement shows a need:

- **Store totals** per player and season in a summary table. Faster reads, but it must be refreshed.
- **Use DuckDB or Parquet.** They store data by column, which suits totals over many rows.
- **Parse files in parallel.** Pointless at 3 seconds; useful with all of Cricsheet.

## 6. Before step 2

Explain these aloud without looking:

1. Why does `wickets` have its own table?
2. Why does `ball_facts` exist?
3. How do you know Kohli's total is right?

Then write one query yourself: **the 10 batters with the best strike rate who have faced at least 500 balls.**
Use `ball_facts` and `players`.
