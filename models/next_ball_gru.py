"""Experiment: does a neural network that reads the ball sequence beat the simple methods?

    pip install torch
    python -m models.next_ball_gru

A GRU reads the last 24 balls in order and keeps a short memory of them. It also
learns a small vector (embedding) for each batter and bowler.
"""

import numpy as np
import torch
from torch import nn

from .next_ball import OUTCOMES, load_balls

WINDOW, NONE = 24, len(OUTCOMES)  # NONE marks "no ball yet"


class NextBall(nn.Module):
    def __init__(self, n_players: int):
        super().__init__()
        self.outcome = nn.Embedding(NONE + 1, 8)
        self.player = nn.Embedding(n_players, 12)
        self.gru = nn.GRU(8, 32, batch_first=True)
        self.over = nn.Embedding(20, 8)
        self.out = nn.Sequential(nn.Dropout(0.3), nn.Linear(32 + 24 + 8 + 3, 48), nn.ReLU(),
                                 nn.Linear(48, len(OUTCOMES)))

    def forward(self, history, players, over, numbers):
        _, memory = self.gru(self.outcome(history))
        return self.out(torch.cat([memory[-1], self.player(players).flatten(1), self.over(over), numbers], 1))


def to_tensors(df, player_index):
    outcome = df["outcome"].to_numpy()
    position = df.groupby(["match_id", "innings"]).cumcount().to_numpy()
    history = np.full((len(df), WINDOW), NONE)
    for back in range(1, WINDOW + 1):
        has = np.flatnonzero(position >= back)
        history[has, WINDOW - back] = outcome[has - back]
    # Player 0 means "not seen in training".
    players = np.stack([df[c].map(player_index).fillna(0).astype(int) for c in ("batter_id", "bowler_id")], 1)
    numbers = np.stack([df["innings"] - 1.5, df["wickets_lost"] / 5 - 0.5,
                        np.log1p(df["batter_balls"]) / 2 - 1], 1).astype("float32")
    return [torch.tensor(x) for x in (history, players, df["over"].to_numpy(), numbers)], torch.tensor(outcome)


def main() -> None:
    torch.manual_seed(0)
    balls = load_balls()
    train = balls[balls.date < "2023"].reset_index(drop=True)
    valid = balls[(balls.date >= "2023") & (balls.date < "2025")].reset_index(drop=True)
    ids = sorted(set(train.batter_id) | set(train.bowler_id))
    index = {p: i for i, p in enumerate(ids, start=1)}
    x, y = to_tensors(train, index)
    vx, vy = to_tensors(valid, index)

    model = NextBall(len(ids) + 1)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=0.05)
    loss_fn = nn.CrossEntropyLoss()
    for epoch in range(1, 7):
        model.train()
        for batch in torch.randperm(len(y)).split(1024):
            opt.zero_grad()
            loss_fn(model(*[t[batch] for t in x]), y[batch]).backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            print(f"epoch {epoch}: log loss on 2023-24 = {loss_fn(model(*vx), vy):.4f}", flush=True)


if __name__ == "__main__":
    main()
