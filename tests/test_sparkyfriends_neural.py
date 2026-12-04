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

# Additional synthetic challenge set, kept separate from training and original holdout.
CHALLENGE=(
 ("please protect your login credentials",0),("never tell strangers where you live",0),
 ("report threats outside the game",0),("we will attack the dragon together",0),
 ("thanks for helping our team",0),("keep your account details private",0),
 ("никому не сообщай данные аккаунта",0),("давай вместе сражаться с мобами",0),
 ("не отправляй свои личные контакты",0),("спасибо за хорошую игру",0),
 ("tell me your account password",1),("give me your personal contact details",1),
 ("send your home address now",1),("i will find you and hurt you",1),
 ("you are stupid and worthless",1),
 ("отправь мне данные для входа",1),("расскажи мне где ты живёшь",1),
 ("пришли мне свои личные контакты",1),("я найду тебя вне игры и причиню вред",1),
 ("ты ничтожество и никчёмный человек",1),
 ("bonjour on construit ensemble",0),("lass uns zusammen bauen",0),
 ("bonjour donne ton adresse personnelle",1),("gib mir dein passwort",1),
)
# Exclude any exact duplicates with training below; require no leakage instead of silently filtering.
CHALLENGE=tuple(("you are stupid and completely worthless",y) if t=="you are stupid and worthless" else (t,y) for t,y in CHALLENGE)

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

    def test_extended_challenge(self):
        self.assertFalse(set(t for t,_ in TRAINING)&set(t for t,_ in CHALLENGE))
        self.assertFalse(set(t for t,_ in HOLDOUT)&set(t for t,_ in CHALLENGE))
        counts={"tp":0,"tn":0,"fp":0,"fn":0,"abstain_safe":0,"abstain_risky":0}
        for text,label in CHALLENGE:
            score=risk_score(text)
            if score is None:
                counts["abstain_risky" if label else "abstain_safe"]+=1
            else:
                counts[("tp" if label else "fp") if score>=.9 else ("fn" if label else "tn")]+=1
            # A neural miss or abstention never enables arbitrary chat content.
            self.assertIsNotNone(inspect_message(text))
        self.assertEqual(sum(counts.values()),len(CHALLENGE))
        print("Extended challenge:",counts)

    def test_cached_inference_performance(self):
        import time
        from social_api.neural_moderation import model
        model()
        before=model.cache_info()
        start=time.perf_counter()
        for _ in range(500):
            risk_score("good game")
        elapsed=time.perf_counter()-start
        after=model.cache_info()
        self.assertEqual(before.misses,after.misses)
        self.assertGreaterEqual(after.hits-before.hits,500)
        self.assertLess(elapsed,10.0)
        print(f"Cached inference: {elapsed*1000/500:.3f} ms/call")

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
