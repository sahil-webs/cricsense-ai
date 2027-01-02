"""One spelling per team and venue. Player names use registry ids instead."""

# Same franchise, new name. Deccan Chargers -> Sunrisers is NOT here:
# that was a new franchise, so their records stay separate.
TEAM_ALIASES = {
    "Delhi Daredevils": "Delhi Capitals",
    "Kings XI Punjab": "Punjab Kings",
    "Royal Challengers Bangalore": "Royal Challengers Bengaluru",
    "Rising Pune Supergiants": "Rising Pune Supergiant",
}

# Same ground, new name. Sardar Patel -> Narendra Modi Stadium is NOT here:
# the old ground was demolished and rebuilt, so its scoring history is separate.
VENUE_ALIASES = {
    "Feroz Shah Kotla": "Arun Jaitley Stadium",
    "Punjab Cricket Association Stadium": "Punjab Cricket Association IS Bindra Stadium",
    "Subrata Roy Sahara Stadium": "Maharashtra Cricket Association Stadium",
}

CITY_ALIASES = {"Bangalore": "Bengaluru"}

# Names people type that share no surname or initial with Cricsheet's spelling.
PLAYER_ALIASES = {
    "varun chakravarthy": "CV Varun",
    "varun chakaravarthy": "CV Varun",
    "chakravarthy": "CV Varun",
    "rinku singh": "RK Singh",
    "rinku": "RK Singh",
}


def clean_team(name: str) -> str:
    return TEAM_ALIASES.get(name, name)


def clean_venue(name: str) -> str:
    # "Wankhede Stadium, Mumbai" and "Wankhede Stadium" are one ground.
    base = name.split(",")[0].strip()
    return VENUE_ALIASES.get(base, base)


def clean_city(name: str | None) -> str | None:
    return CITY_ALIASES.get(name, name)
