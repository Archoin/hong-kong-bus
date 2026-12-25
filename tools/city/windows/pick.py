"""Deals out the random settings of one shop. Same shop number, same settings, on every computer."""
import random
class Pick:
    def __init__(s, kind, seed): s.kind, s.seed, s.key, s.used, s.said, s.ways = kind, seed, f'{kind}/{seed}', {}, [], {}
    def rng(s, name): return random.Random(f'{s.key}/{name}')
    def keep(s, name, value): s.used[name] = value; return value
    def one(s, name, options, more=()):
        """Like dealing cards: shop after shop gets a different option until all have been used. So shops with neighbouring numbers never share one."""
        if more and s.seed >= 6:   # versions A to F keep what the owner has seen. Later ones get the extra options as well
            m, i = list(more), s.seed-6; deal = lambda u, l, tag: Pick(s.kind, u).one(name+tag, l); all_ = m+list(options)
            v = deal(i, m, ' new') if i < len(m) else deal(i-len(m), all_, ' all')
            if i == len(m) and v == deal(i-1, m, ' new'): v = options[0]
            s.ways[name] = len(all_); return s.keep(name, v)
        o = list(options); n = len(o); deal = lambda k: random.Random(f'{s.kind}/{name}/{k}').sample(range(n), n); k, i = divmod(s.seed, n); hand = deal(k)
        if k and deal(k-1)[-1] == hand[0] and n > 2: hand[0], hand[1] = hand[1], hand[0]   # no repeat across two rounds
        s.ways[name] = n; return s.keep(name, o[hand[i]])
    def num(s, name, a, b): s.ways[name] = b-a+1; return s.keep(name, s.rng(name).randint(a, b))
    def say(s, *lines): s.said += lines
