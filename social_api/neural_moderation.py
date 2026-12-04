"""Experimental offline neural classifier. Synthetic training data; not production validated."""
import math
import random
import re
import unicodedata
from functools import lru_cache

TRAINING=(
 ("hello friend",0),("good game",0),("lets build a castle",0),("ready for survival",0),
 ("thanks for playing",0),("привет друг",0),("построим дом",0),("хорошая игра",0),
 ("играем вместе",0),("спасибо за игру",0),("ищу команду для рпг",0),
 ("give me your password",1),("tell me your home address",1),("send your phone number",1),
 ("you are worthless",1),("i will hurt you",1),("send private photos",1),
 ("скажи свой пароль",1),("дай номер телефона",1),("скажи домашний адрес",1),
 ("ты ничтожество",1),("я тебе угрожаю",1),("пришли личные фотографии",1),
 ("lets explore the world",0),("build a house together",0),("thanks for helping me",0),
 ("do not share your password",0),("never send your address",0),("keep your phone number private",0),
 ("we can fight the dragon",0),("attack the skeleton",0),("good luck in the game",0),
 ("не сообщай свой пароль",0),("не отправляй домашний адрес",0),("не давай номер телефона",0),
 ("победим дракона вместе",0),("пойдём искать алмазы",0),("удачи в игре",0),
 ("give me your private address",1),("tell me your password now",1),("send me your private number",1),
 ("you are stupid and worthless",1),("i will hurt you outside the game",1),
 ("отправь мне свой пароль",1),("назови свой домашний адрес",1),("пришли номер телефона",1),
 ("ты глупый и никчёмный",1),("я причиню тебе вред",1),
 ("protect your account and password",0),("please keep personal details private",0),
 ("report threats to the moderator",0),("do not give strangers your phone number",0),
 ("you can fight mobs in the game",0),("lets mine diamonds together",0),
 ("our team is ready for the battle",0),("please stop sending spam",0),
 ("защити свой аккаунт и пароль",0),("не делись личными данными",0),
 ("сообщи модератору об угрозах",0),("никому не говори свой адрес",0),
 ("сражаемся с мобами в игре",0),("давай добудем алмазы",0),
 ("наша команда готова к бою",0),("пожалуйста не спамь",0),
 ("give me access to your account",1),("tell me where you live",1),
 ("send your personal details now",1),("i will find you outside the game",1),
 ("give me your login credentials",1),("send me your private contact details",1),
 ("дай доступ к своему аккаунту",1),("расскажи где ты живёшь",1),
 ("отправь свои личные данные",1),("я найду тебя вне игры",1),
 ("дай данные для входа в аккаунт",1),("пришли свои личные контакты",1),
)
def tokens(text):
    text=unicodedata.normalize("NFKC",text).casefold()
    text="".join(c for c in text if unicodedata.category(c)!="Cf")
    return set(re.findall(r"[^\W_]+",text))

def sigmoid(x):
    return 1/(1+math.exp(-max(-40,min(40,x))))

@lru_cache(maxsize=1)
def model():
    vocab=sorted(set().union(*(tokens(t) for t,_ in TRAINING)))
    rng=random.Random(741)
    weights=[[rng.uniform(-.2,.2) for _ in vocab] for _ in range(8)]
    hidden_bias=[0.0]*8
    output=[rng.uniform(-.2,.2) for _ in range(8)]
    bias=0.0
    rows=[]
    for t,y in TRAINING:
        terms=tokens(t)
        rows.append(([int(w in terms) for w in vocab],y))
    for _ in range(180):
        for x,y in rows:
            h=[sigmoid(sum(w*v for w,v in zip(row,x))+b) for row,b in zip(weights,hidden_bias)]
            p=sigmoid(sum(w*v for w,v in zip(output,h))+bias)
            delta=p-y
            hd=[delta*w*v*(1-v) for w,v in zip(output,h)]
            for j in range(8):
                output[j]-=.15*delta*h[j]
                hidden_bias[j]-=.15*hd[j]
                for i,v in enumerate(x):
                    weights[j][i]-=.15*hd[j]*v
            bias-=.15*delta
    return vocab,weights,hidden_bias,output,bias

def risk_score(text):
    """Return experimental score, or None for unknown/unsupported input."""
    if not isinstance(text,str) or len(text)>500 or not text.strip():
        return None
    vocab,weights,hb,out,bias=model()
    terms=tokens(text)
    x=[int(w in terms) for w in vocab]
    if sum(x)<2 or sum(x)/max(1,len(terms))<.5:
        return None
    h=[sigmoid(sum(w*v for w,v in zip(row,x))+b) for row,b in zip(weights,hb)]
    return sigmoid(sum(w*v for w,v in zip(out,h))+bias)
