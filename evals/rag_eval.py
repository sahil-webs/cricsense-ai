"""Does search find the right article, and does it stay silent when no article fits? Needs no LLM.

    python -m evals.rag_eval

MAX_DISTANCE in rag/search.py was chosen on TUNE only. CHECK was scored afterwards.
"""

import sys

from rag.search import TOP_K, search

TUNE = [
    ("Can you be out lbw if the ball pitches outside leg stump?", "Leg before wicket"),
    ("How many runs do you get for a wide?", "Wide (cricket)"),
    ("What is overstepping?", "No-ball"),
    ("How long does a new batsman have to get to the crease?", "Timed out"),
    ("What happens when a T20 match is tied?", "Super Over"),
    ("How is a target changed when it rains?", "Duckworth–Lewis–Stern method"),
    ("How many fielders are allowed outside the circle early in the innings?", "Powerplay (cricket)"),
    ("How do teams challenge an umpire's decision?", "Decision Review System"),
    ("Who dismisses a batter for leaving the crease and missing the ball?", "Stumped"),
    ("How is net run rate worked out?", "Net run rate"),
    ("What is the capital of France?", None), ("How do I bake bread?", None),
    ("What is the offside rule in football?", None), ("Explain quantum computing", None),
    ("What is the price of an iPhone?", None), ("Who won the tennis final at Wimbledon?", None),
]
CHECK = [
    ("Is a batter out if the bat breaks the stumps while playing a shot?", "Hit wicket"),
    ("Can a batter deliberately block a fielder from taking a catch?", "Obstructing the field"),
    ("Is it out if the ball is caught after hitting the helmet?", "Caught"),
    ("How many balls are in an over?", "Over (cricket)"),
    ("Ball hits the pad and they run a single. Who gets the run?", "Leg bye"),
    ("Runs taken when the ball misses everything", "Bye (cricket)"),
    ("Can an injured player be replaced during a match?", "Substitute (cricket)"),
    ("What does a captain decide after winning the coin flip?", "Toss (cricket)"),
    ("Fielder throws down the stumps while the batters are running", "Run out"),
    ("How many runs if the ball clears the rope without bouncing?", "Boundary (cricket)"),
    ("Can a batter hit the ball a second time to protect the wicket?", "Hit the ball twice"),
    ("What does retired hurt mean?", "Retired (cricket)"),
    ("How do I renew my passport?", None), ("How many players are in a basketball team?", None),
    ("What is the best pasta recipe?", None), ("Write a poem about the sea", None),
    ("How does a car engine work?", None), ("What is the weather tomorrow?", None),
]


def score(items, hybrid: bool = True, show: bool = False) -> tuple[str, float]:
    found = quiet = 0
    for question, source in items:
        titles = [h["title"] for h in search(question, hybrid=hybrid)]
        found += source in titles
        quiet += source is None and not titles
        if show and (source not in titles if source else titles):
            print(f"  MISS {question!r}: wanted {source}, got {list(dict.fromkeys(titles))}")
    asked = sum(s is not None for _, s in items)
    return f"right article {found}/{asked}, silent when nothing fits {quiet}/{len(items) - asked}", found / asked


if __name__ == "__main__":
    print(f"Top {TOP_K} passages")
    for name, items in (("tune", TUNE), ("check", CHECK)):
        print(f"{name}: meaning only   {score(items, hybrid=False)[0]}")
        print(f"{name}: with keywords  {score(items, show=True)[0]}")
    sys.exit(score(CHECK)[1] < 0.8)
