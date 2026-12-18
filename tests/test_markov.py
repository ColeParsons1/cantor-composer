import random
import unittest

from cantor.markov import CORPUS, MarkovChain, default_chain


class MarkovTests(unittest.TestCase):
    def test_counts_first_order(self):
        m = MarkovChain(1).train([0, 1, 0, 1, 2])
        self.assertEqual(m.distribution([0]), {1: 2})
        self.assertEqual(m.distribution([1]), {0: 1, 2: 1})

    def test_second_order_context(self):
        m = MarkovChain(2).train([0, 1, 2, 0, 1, 3])
        self.assertEqual(m.distribution([0, 1]), {2: 1, 3: 1})
        self.assertEqual(m.distribution([1, 2]), {0: 1})

    def test_backoff_for_unseen_context(self):
        m = MarkovChain(2).train([0, 1, 2])
        self.assertEqual(m.distribution([9, 1]), {2: 1})      # backs off to order 1
        self.assertEqual(m.distribution([9, 9]), {0: 1, 1: 1, 2: 1})  # unigram

    def test_seeded_generation_is_deterministic(self):
        m = default_chain(2)
        a = m.generate(random.Random(5), 40, start=[0])
        b = m.generate(random.Random(5), 40, start=[0])
        c = m.generate(random.Random(6), 40, start=[0])
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(len(a), 40)

    def test_generated_tokens_come_from_corpus(self):
        vocab = set(t for tune in CORPUS.values() for t in tune)
        for order in (1, 2):
            seq = default_chain(order).generate(random.Random(1), 100, start=[0])
            self.assertTrue(set(seq) <= vocab)

    def test_weight_fn_can_forbid_everything(self):
        m = MarkovChain(1).train([0, 1])
        self.assertIsNone(m.choose(random.Random(0), [0], lambda t, w: 0))

    def test_bad_order(self):
        with self.assertRaises(ValueError):
            MarkovChain(3)


if __name__ == "__main__":
    unittest.main()
