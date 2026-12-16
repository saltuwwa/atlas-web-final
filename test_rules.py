import unittest
from itertools import product
from types import SimpleNamespace
from readiness import readiness

class Rules(unittest.TestCase):
    def test_combinations(self):
        docs=[SimpleNamespace(id=i,mandatory=i<2) for i in range(3)]
        for flags in product([True,False],repeat=3):
            with self.subTest(flags=flags):
                done={i for i,x in enumerate(flags) if x}
                self.assertEqual(readiness(docs,done),flags[0] and flags[1])

    def test_unconfirmed_requirements(self):
        self.assertFalse(readiness([], set()))
        self.assertFalse(readiness([SimpleNamespace(id=1, mandatory=False)], {1}))

    def test_change(self):
        docs=[SimpleNamespace(id=1,mandatory=True)]
        self.assertTrue(readiness(docs,{1}))
        docs.append(SimpleNamespace(id=2,mandatory=True))
        self.assertFalse(readiness(docs,{1}))

if __name__=="__main__":
    unittest.main()
