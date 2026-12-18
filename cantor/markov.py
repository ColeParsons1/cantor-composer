"""Seeded Markov chains over scale degrees (first or second order).

The chain counts transitions ``context -> next`` where the context is the
previous ``order`` tokens. When a context was never seen during training the
model backs off to a shorter context, down to the unigram distribution, so
generation never dead-ends.
"""

from collections import defaultdict

# Public-domain melodies written as scale degrees (0 = tonic, -3 = dominant
# below). They give the model idiomatic stepwise motion, arpeggios and
# cadential figures.
CORPUS = {
    "ode_to_joy": [2, 2, 3, 4, 4, 3, 2, 1, 0, 0, 1, 2, 2, 1, 1,
                   2, 2, 3, 4, 4, 3, 2, 1, 0, 0, 1, 2, 1, 0, 0,
                   1, 1, 2, 0, 1, 2, 3, 2, 0, 1, 2, 3, 2, 1, 0, 1, -3,
                   2, 2, 3, 4, 4, 3, 2, 1, 0, 0, 1, 2, 1, 0, 0],
    "twinkle": [0, 0, 4, 4, 5, 5, 4, 3, 3, 2, 2, 1, 1, 0,
                4, 4, 3, 3, 2, 2, 1, 4, 4, 3, 3, 2, 2, 1,
                0, 0, 4, 4, 5, 5, 4, 3, 3, 2, 2, 1, 1, 0],
    "frere_jacques": [0, 1, 2, 0, 0, 1, 2, 0, 2, 3, 4, 2, 3, 4,
                      4, 5, 4, 3, 2, 0, 4, 5, 4, 3, 2, 0,
                      0, -3, 0, 0, -3, 0],
    "amazing_grace": [-3, 0, 2, 0, 2, 1, 0, -2, -3, -3, 0, 2, 0, 2, 1, 4,
                      2, 4, 2, 0, -3, -2, 0, 0, -2, -3, -3, 0, 2, 0, 2, 1, 0],
    "lightly_row": [4, 2, 2, 3, 1, 1, 0, 1, 2, 3, 4, 4, 4,
                    4, 2, 2, 3, 1, 1, 0, 2, 4, 4, 2, 2, 2,
                    1, 1, 1, 1, 1, 2, 3, 2, 2, 2, 2, 2, 3, 4,
                    4, 2, 2, 3, 1, 1, 0, 2, 4, 4, 0],
    "scale_figures": [0, 1, 2, 3, 4, 3, 2, 1, 0, 4, 3, 2, 1, 0,
                      0, 2, 4, 7, 6, 5, 4, 2, 0, -1, 0,
                      4, 5, 6, 7, 5, 4, 3, 2, 1, 0],
}


class MarkovChain(object):
    """Order-``n`` Markov model over hashable tokens."""

    def __init__(self, order=1):
        if order not in (1, 2):
            raise ValueError("order must be 1 or 2")
        self.order = order
        # tables[k] maps a k-token context tuple -> {token: count}
        self.tables = [defaultdict(lambda: defaultdict(int))
                       for _ in range(order + 1)]

    def train(self, sequence):
        seq = list(sequence)
        for i, tok in enumerate(seq):
            for k in range(self.order + 1):
                if i - k < 0:
                    continue
                ctx = tuple(seq[i - k:i])
                self.tables[k][ctx][tok] += 1
        return self

    def train_many(self, sequences):
        for s in sequences:
            self.train(s)
        return self

    def distribution(self, history):
        """Return ``{token: weight}`` for the next token after ``history``.

        Uses the longest context seen in training (backing off as needed).
        """
        history = tuple(history)
        for k in range(min(self.order, len(history)), -1, -1):
            ctx = history[len(history) - k:] if k else ()
            table = self.tables[k].get(ctx)
            if table:
                return dict(table)
        return {}

    def choose(self, rng, history, weight_fn=None):
        """Sample the next token; ``weight_fn(token, w)`` may reshape weights.

        Returns ``None`` if every candidate ends up with zero weight.
        """
        dist = self.distribution(history)
        items = sorted(dist.items())  # sorted for seed-stable ordering
        if weight_fn is not None:
            items = [(t, weight_fn(t, w)) for t, w in items]
        items = [(t, w) for t, w in items if w > 0]
        if not items:
            return None
        total = sum(w for _, w in items)
        r = rng.random() * total
        acc = 0.0
        for tok, w in items:
            acc += w
            if r < acc:
                return tok
        return items[-1][0]

    def generate(self, rng, length, start=None):
        out = list(start or [])
        while len(out) < length:
            tok = self.choose(rng, out)
            if tok is None:
                break
            out.append(tok)
        return out


def default_chain(order=2):
    """A chain trained on the built-in public-domain corpus."""
    return MarkovChain(order).train_many(CORPUS.values())
