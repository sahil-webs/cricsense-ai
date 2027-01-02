-- One row per match, player, innings, ball and dismissal.
CREATE TABLE matches (
    match_id         TEXT PRIMARY KEY,       -- Cricsheet file name, e.g. 335982
    competition_type TEXT NOT NULL CHECK (competition_type IN ('IPL', 'club', 'local')),
    season           TEXT NOT NULL,
    date             TEXT NOT NULL,          -- ISO yyyy-mm-dd, so text sorts by time
    venue            TEXT NOT NULL,
    city             TEXT,
    team_a           TEXT NOT NULL,
    team_b           TEXT NOT NULL,
    toss_winner      TEXT,
    toss_decision    TEXT,
    winner           TEXT,                   -- NULL when there was no result
    result           TEXT NOT NULL CHECK (result IN ('win', 'tie', 'no result')),
    method           TEXT,                   -- 'D/L' when rain changed the target
    team_owner_id    TEXT                    -- NULL for public data; used by club mode
);

CREATE TABLE players (
    player_id TEXT PRIMARY KEY,              -- Cricsheet registry id: names are not unique
    name      TEXT NOT NULL
);

CREATE TABLE innings (
    match_id      TEXT NOT NULL REFERENCES matches,
    innings       INTEGER NOT NULL,          -- 1, 2, then 3+ for super overs
    batting_team  TEXT NOT NULL,
    bowling_team  TEXT NOT NULL,
    is_super_over INTEGER NOT NULL,
    target_runs   INTEGER,
    target_overs  REAL,
    penalty_runs  INTEGER NOT NULL DEFAULT 0, -- awarded outside any delivery
    PRIMARY KEY (match_id, innings)
);

CREATE TABLE deliveries (
    match_id       TEXT NOT NULL,
    innings        INTEGER NOT NULL,
    over           INTEGER NOT NULL,         -- starts at 0, as in the source
    ball           INTEGER NOT NULL,         -- order in the over; wides/no-balls count
    batter_id      TEXT NOT NULL REFERENCES players,
    non_striker_id TEXT NOT NULL REFERENCES players,
    bowler_id      TEXT NOT NULL REFERENCES players,
    runs_batter    INTEGER NOT NULL,
    non_boundary   INTEGER NOT NULL,         -- 1 when 4 or 6 was run, not hit over the rope
    extras         INTEGER NOT NULL,         -- total of the five columns below
    wides          INTEGER NOT NULL,
    noballs        INTEGER NOT NULL,
    byes           INTEGER NOT NULL,
    legbyes        INTEGER NOT NULL,
    penalty        INTEGER NOT NULL,
    PRIMARY KEY (match_id, innings, over, ball),
    FOREIGN KEY (match_id, innings) REFERENCES innings
);

-- Separate table because one ball can have more than one dismissal,
-- and the player out is not always the batter on strike.
CREATE TABLE wickets (
    match_id      TEXT NOT NULL,
    innings       INTEGER NOT NULL,
    over          INTEGER NOT NULL,
    ball          INTEGER NOT NULL,
    wicket_no     INTEGER NOT NULL,          -- order within this ball
    player_out_id TEXT NOT NULL REFERENCES players,
    wicket_type   TEXT NOT NULL,
    PRIMARY KEY (match_id, innings, over, ball, wicket_no),
    FOREIGN KEY (match_id, innings, over, ball) REFERENCES deliveries
);

CREATE INDEX idx_deliveries_batter ON deliveries (batter_id, bowler_id);
CREATE INDEX idx_deliveries_bowler ON deliveries (bowler_id);
CREATE INDEX idx_wickets_player    ON wickets (player_out_id);

-- Cricket scoring rules live here once, so no query has to repeat them.
-- Super overs are excluded because they do not count in career stats.
CREATE VIEW ball_facts AS
SELECT d.*,
       m.season, m.date, m.venue, i.batting_team, i.bowling_team,
       d.runs_batter + d.extras                 AS runs_total,
       d.runs_batter = 4 AND NOT d.non_boundary AS four,
       d.runs_batter = 6 AND NOT d.non_boundary AS six,
       d.wides = 0                              AS faced,          -- a no-ball is faced, a wide is not
       d.wides = 0 AND d.noballs = 0            AS legal,
       d.runs_batter + d.wides + d.noballs      AS runs_conceded,  -- byes/leg-byes not charged to bowler
       (SELECT COUNT(*) FROM wickets w
         WHERE w.match_id = d.match_id AND w.innings = d.innings
           AND w.over = d.over AND w.ball = d.ball
           AND w.wicket_type IN ('bowled', 'caught', 'caught and bowled',
                                 'lbw', 'stumped', 'hit wicket')) AS bowler_wickets
FROM deliveries d
JOIN innings i USING (match_id, innings)
JOIN matches m USING (match_id)
WHERE i.is_super_over = 0;
