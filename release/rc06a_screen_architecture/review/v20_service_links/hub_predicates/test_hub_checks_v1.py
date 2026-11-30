import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).parent))
import unittest
from hub_checks_v1 import checks, evaluate

class TestControls(unittest.TestCase):
    def test_unique_control_ids(self):
        self.assertEqual(len(checks),20)
        self.assertEqual(len({c.id for c in checks}),20)

def make_test(c, case):
    def test(self):
        if case == 'positive': self.assertEqual(evaluate(c,c.positive)[0],'PASS_SCOPED')
        elif case == 'negative': self.assertEqual(evaluate(c,c.negative)[0],'FAIL')
        else:
            f=dict(c.positive)
            for field in c.fields:
                x=dict(f); x.pop(field,None)
                self.assertEqual(evaluate(c,x)[0],'HOLD',field)
    return test

for c in checks:
    for case in ('positive','negative','missing'):
        setattr(TestControls,f'test_{c.id}_{case}',make_test(c,case))

if __name__=='__main__': unittest.main(verbosity=2)
