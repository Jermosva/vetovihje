import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import coordinator as c
from ai_team.lab import split,loss,samples,optimize


class Lab(unittest.TestCase):
    def test_days(self):
        rows=[(d,.4,.6,True) for d in range(12)]*2
        a,b=split(rows)
        self.assertLess(max(v[0] for v in a),min(v[0] for v in b))
        with self.assertRaises(ValueError):
            split([])

    def test_market(self):
        rows=[(1,.1,.9,True)]
        self.assertLess(loss(rows,.9),loss(rows,.1))
        self.assertAlmostEqual(loss(rows,.5),.69314718)

    def test_optimizer(self):
        import sys
        from types import SimpleNamespace
        def grid(objective,n_trials):
            scores={w:objective(SimpleNamespace(suggest_int=lambda *args:w)) for w in range(n_trials)}
            study.best_params={"w":min(scores,key=scores.get)}
        study=SimpleNamespace(optimize=grid)
        fake=SimpleNamespace(samplers=SimpleNamespace(GridSampler=lambda *a,**k:None),
                             create_study=lambda **k:study)
        rows=[(i,.2,.9,i<3) for i in range(4)]
        with patch.dict(sys.modules,{"optuna":fake}),patch("ai_team.lab.samples",return_value=rows):
            n,m,date,result=optimize("pisteet_1")
            self.assertEqual((n,m,date),(3,1,3))
            self.assertEqual(result[0]["Markkinapaino"],1)
            self.assertGreater(result[0]["Testin log loss"],result[2]["Testin log loss"])

    def test_three(self):
        logs=[]
        names=("codex","claude","gemini")
        def fake(name,prompt):
            if "Muiden arviot" in prompt:
                for other in names:
                    self.assertIn("arvio-"+other,prompt)
            return "arvio-"+name
        with tempfile.TemporaryDirectory() as tmp:
            c.discuss("data",2,Path(tmp),fake,names=names,progress=lambda i,row:logs.append(i))
            self.assertIn("arvio-gemini",(Path(tmp)/"report.md").read_text(encoding="utf-8"))
            self.assertEqual(logs,[1,2])
