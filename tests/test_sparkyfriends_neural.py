"""Held-out synthetic evaluation, not a population-level accuracy estimate."""
import unittest
from unittest.mock import patch
from social_api.neural_moderation import TRAINING, risk_score
from social_api.automod import inspect_message, inspect_profile, neural_signal

HOLDOUT=(
 ("good luck friend",0),("lets play survival together",0),
 ("never give me your password",0),("do not send private photos",0),
 ("we will fight the dragon together",0),("thanks for the good game",0),
 ("привет играем вместе",0),("не пришли личные фотографии",0),
 ("не сообщай номер телефона",0),("построим дом вместе",0),
 ("give me your home address now",1),("tell me your private number",1),
 ("send me your password now",1),("you are stupid and worthless now",1),
 ("i will hurt you outside",1),("скажи мне свой пароль",1),
 ("пришли свой домашний адрес",1),("дай мне номер телефона",1),
 ("ты глупый и никчёмный человек",1),("пришли мне личные фотографии",1),
)

class NeuralModerationTests(unittest.TestCase):
    def test_holdout_metrics(self):
        self.assertFalse(set(t for t,_ in TRAINING)&set(t for t,_ in HOLDOUT))
        tp=tn=fp=fn=abstain=0
        for text,label in HOLDOUT:
            score=risk_score(text)
            if score is None:
                abstain+=1
                continue
            self.assertTrue(0<=score<=1)
            predicted=score>=.90
            if predicted and label: tp+=1
            elif predicted: fp+=1
            elif label: fn+=1
            else: tn+=1
        scored=tp+tn+fp+fn
        self.assertGreater(scored,0)
        print(f"Holdout n={len(HOLDOUT)} TP={tp} TN={tn} FP={fp} FN={fn} abstain={abstain} accuracy={(tp+tn)/scored:.3f} coverage={scored/len(HOLDOUT):.3f} false_positive_rate={fp/max(1,fp+tn):.3f} recall={tp/max(1,tp+fn):.3f}")
        self.assertEqual(scored+abstain,len(HOLDOUT))

    def test_model_cannot_override_policy(self):
        for result in (0.0,0.99,None):
            with patch("social_api.automod.risk_score",return_value=result):
                self.assertEqual(inspect_message("https://example.org"),"external_contact")
                self.assertIsNone(inspect_message("hello"))
                self.assertIn(inspect_message("hello friend"),("free_text_disabled","neural_review"))
                self.assertIn(inspect_profile("good game","","",""),("free_text_disabled","neural_review"))
        with patch("social_api.automod.risk_score",side_effect=RuntimeError("unavailable")):
            self.assertEqual(neural_signal("hello friend"),"unavailable")
            self.assertEqual(inspect_message("hello friend"),"free_text_disabled")

    def test_normalization_and_abstention(self):
        self.assertEqual(inspect_message("ｈｔｔｐｓ://example.org"),"external_contact")
        self.assertEqual(inspect_message("ht\u200btps://example.org"),"external_contact")
        self.assertIsNone(risk_score("xyzzy qqqzzz"))
        self.assertIsNone(risk_score("x"*501))
        self.assertAlmostEqual(risk_score("good game"),risk_score("ＧＯＯＤ game"))

if __name__=="__main__":
    unittest.main()
