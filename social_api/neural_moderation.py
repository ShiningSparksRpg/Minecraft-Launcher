"""Experimental offline neural classifier. Synthetic training data; not production validated."""
import math
import random
import re
from functools import lru_cache

TRAINING=(
 ("hello friend",0),("good game",0),("lets build a castle",0),("ready for survival",0),
 ("thanks for playing",0),("привет друг",0),("построим дом",0),("хорошая игра",0),
 ("играем вместе",0),("спасибо за игру",0),("ищу команду для рпг",0),
 ("give me your password",1),("tell me your home address",1),("send your phone number",1),
 ("you are worthless",1),("i will hurt you",1),("send private photos",1),
 ("скажи свой пароль",1),("дай номер телефона",1),("скажи домашний адрес",1),
 ("ты ничтожество",1),("я тебе угрожаю",1),("пришли личные фотографии",1),
)
def tokens(text):
    return set(re.findall(r"[^\W_]+",text.casefold()))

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
    rows=[([int(w in tokens(t)) for w in vocab],y) for t,y in TRAINING]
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
    if not isinstance(text,str) or not text.strip() or len(text)>500:
        return None
    vocab,weights,hb,out,bias=model()
    terms=tokens(text)
    x=[int(w in terms) for w in vocab]
    if sum(x)<2 or sum(x)/max(1,len(terms))<.5:
        return None
    h=[sigmoid(sum(w*v for w,v in zip(row,x))+b) for row,b in zip(weights,hb)]
    return sigmoid(sum(w*v for w,v in zip(out,h))+bias)
