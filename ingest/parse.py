"""Turn one Cricsheet match (a dict) into rows for each table. No database here."""

from .names import clean_city, clean_team, clean_venue

EXTRA_TYPES = ("wides", "noballs", "byes", "legbyes", "penalty")


def parse_match(match_id: str, data: dict, competition_type: str = "IPL") -> dict[str, list[dict]]:
    info = data["info"]
    people = info["registry"]["people"]  # name in this file -> permanent id
    teams = [clean_team(t) for t in info["teams"]]
    outcome = info["outcome"]
    # A tie settled by a super over has result "tie" plus an "eliminator".
    winner = outcome.get("winner") or outcome.get("eliminator")

    rows = {
        "matches": [{
            "match_id": match_id,
            "competition_type": competition_type,
            "season": str(info["season"]),
            "date": info["dates"][0],
            "venue": clean_venue(info["venue"]),
            "city": clean_city(info.get("city")),
            "team_a": teams[0],
            "team_b": teams[1],
            "toss_winner": clean_team(info["toss"]["winner"]),
            "toss_decision": info["toss"]["decision"],
            "winner": clean_team(winner) if winner else None,
            "result": outcome.get("result", "win"),
            "method": outcome.get("method"),
            "team_owner_id": None,
        }],
        "players": [{"player_id": pid, "name": name} for name, pid in people.items()],
        "innings": [], "deliveries": [], "wickets": [],
    }

    for inn_no, inn in enumerate(data.get("innings", []), start=1):
        batting = clean_team(inn["team"])
        target = inn.get("target", {})
        rows["innings"].append({
            "match_id": match_id,
            "innings": inn_no,
            "batting_team": batting,
            "bowling_team": teams[1] if batting == teams[0] else teams[0],
            "is_super_over": int(inn.get("super_over", False)),
            "target_runs": target.get("runs"),
            "target_overs": target.get("overs"),
            "penalty_runs": sum(inn.get("penalty_runs", {}).values()),
        })
        for over in inn.get("overs", []):
            for ball_no, d in enumerate(over["deliveries"], start=1):
                key = {"match_id": match_id, "innings": inn_no,
                       "over": over["over"], "ball": ball_no}
                extras = d.get("extras", {})
                rows["deliveries"].append({
                    **key,
                    "batter_id": people[d["batter"]],
                    "non_striker_id": people[d["non_striker"]],
                    "bowler_id": people[d["bowler"]],
                    "runs_batter": d["runs"]["batter"],
                    "non_boundary": int(d["runs"].get("non_boundary", False)),
                    "extras": d["runs"]["extras"],
                    **{t: extras.get(t, 0) for t in EXTRA_TYPES},
                })
                for n, w in enumerate(d.get("wickets", []), start=1):
                    rows["wickets"].append({
                        **key, "wicket_no": n,
                        "player_out_id": people[w["player_out"]],
                        "wicket_type": w["kind"],
                    })
    return rows
