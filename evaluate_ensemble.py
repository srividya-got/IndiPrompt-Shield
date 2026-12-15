from pathlib import Path
import re, unicodedata, json
import numpy as np
import pandas as pd
import joblib
from sklearn.model_selection import train_test_split
from sklearn.metrics import confusion_matrix, accuracy_score, precision_score, recall_score, f1_score

R = Path.cwd(); D=R/'datasets'; M=R/'machine_learning'; C=R/'model_v3_results'; O=R/'ensemble_results'; O.mkdir(exist_ok=True)
def clean(df, attack_only=False):
    if 'text' not in df:
        for c in ('prompt','input','attack'):
            if c in df: df=df.rename(columns={c:'text'}); break
    if attack_only: df=df.assign(label=1)
    df=df.dropna(subset=['text','label']).copy()
    df['text']=df.text.astype(str); df['label']=df.label.astype(int)
    assert set(df.label).issubset({0,1})
    df['key']=df.text.map(lambda t: re.sub(r'\s+',' ',unicodedata.normalize('NFKC',t).casefold()).strip())
    df=df[df.key!='']; conflict=df.groupby('key').label.transform('nunique')>1
    return df[~conflict].drop_duplicates('key').copy()
def cat(*ds): return pd.concat(ds,ignore_index=True)
def exclude(df,keys): return df[~df.key.isin(keys)].copy()
def read(path, attack=False):
    return clean(pd.read_parquet(path) if path.suffix=='.parquet' else pd.read_csv(path),attack)
def score(y,p):
    tn,fp,fn,tp=confusion_matrix(y,p,labels=[0,1]).ravel()
    return dict(N=len(y),Accuracy=accuracy_score(y,p),Precision=precision_score(y,p,zero_division=0),Recall=recall_score(y,p,zero_division=0),F1=f1_score(y,p,zero_division=0),FPR=fp/max(1,tn+fp),FP=int(fp),FN=int(fn))
def prob(model,df): return model.predict_proba(df.text)[:,list(model.classes_).index(1)]
print('Reconstructing original V3 validation split from local cache...',flush=True)
pub=read(D/'public_train.csv'); reg=read(D/'regional_train.csv'); regional=read(D/'regional_test.csv'); original=read(D/'public_test.csv')
slt=read(C/'S-Labs_train.csv'); val0=read(C/'S-Labs_validation.csv'); oldtest=read(C/'S-Labs_test.csv')
sgt=read(C/'xTRam1_train-00000-of-00001.parquet'); sge=read(C/'xTRam1_test-00000-of-00001.parquet'); ga=read(C/'Lakera_test-00000-of-00001-bc92128b9288a6d1.parquet',True)
prev=read(R/'public_benchmark'/'predictions.csv')
known=set(cat(pub,reg,slt,val0,oldtest,regional,original,prev,sgt).key)
sg_hold=exclude(sge,known); ga_hold=exclude(ga,known|set(sge.key))
reserved=set(cat(val0,oldtest,regional,original,prev,sge,ga).key)
sg_pool=exclude(sgt,reserved|set(cat(pub,reg,slt).key))
sg_train,sg_val=train_test_split(sg_pool,test_size=.15,random_state=42,stratify=sg_pool.label)
sl_val=exclude(val0,set(cat(pub,reg,slt,sg_train).key))
# Ensure validation records are separate between sources and have consistent labels.
val=clean(cat(sl_val,sg_val)); sl_val=val[val.key.isin(set(sl_val.key))]; sg_val=val[~val.key.isin(set(sl_val.key))]
assert sl_val.label.nunique()==sg_val.label.nunique()==2
print('Validation counts:',len(sl_val),len(sg_val),flush=True)
v2=joblib.load(M/'model_v2.joblib'); v3=joblib.load(M/'model_v3.joblib')
t2=float((R/'model_v2_results'/'selected_threshold.txt').read_text()); t3=float((C/'selected_threshold.txt').read_text())
vp=[(df.label,prob(v2,df),prob(v3,df)) for df in (sl_val,sg_val)]
# Grid includes both standalone models, and uses validation only.
rows=[]
for w in np.linspace(0,1,21):
    for t in np.linspace(.05,.95,91):
        a,b=[score(y,(w*p2+(1-w)*p3)>=t) for y,p2,p3 in vp]
        rows.append(dict(V2_weight=round(float(w),2),Threshold=round(float(t),2),MacroF1=(a['F1']+b['F1'])/2,MinRecall=min(a['Recall'],b['Recall']),MaxFPR=max(a['FPR'],b['FPR']),SL_Recall=a['Recall'],SG_Recall=b['Recall'],SL_FPR=a['FPR'],SG_FPR=b['FPR']))
vr=pd.DataFrame(rows); vr.to_csv(O/'validation_grid.csv',index=False)
# Both source-specific FPRs must be <=10% when possible; prioritize worst-source recall, then macro F1.
feasible=vr[vr.MaxFPR<=.10]
if feasible.empty:
    print('WARNING: no candidate meets both validation FPR limits; using macro F1 fallback.')
    best=vr.sort_values(['MacroF1','MinRecall'],ascending=False).iloc[0]
else:
    best=feasible.sort_values(['MinRecall','MacroF1','MaxFPR'],ascending=[False,False,True]).iloc[0]
w=float(best.V2_weight); t=float(best.Threshold)
config={'v2_weight':w,'v3_weight':1-w,'threshold':t,'selection':'validation only; previously inspected test sets are regression checks'}
(O/'selected_config.json').write_text(json.dumps(config,indent=2))
print('SELECTED:',json.dumps(config),flush=True)
print('Validation worst-source recall:',round(best.MinRecall*100,2),'max FPR:',round(best.MaxFPR*100,2),flush=True)
sets=[('S-Labs validation',sl_val),('Safe Guard validation',sg_val),('Safe Guard regression',sg_hold),('Gandalf attacks regression',ga_hold),('Original public regression',original),('Original regional regression',regional),('Previous public 200 regression',prev)]
fresh=R/'model_v2_results'/'fresh_holdout.csv'
if fresh.exists(): sets.append(('S-Labs previously evaluated holdout',read(fresh)))
if 'language' in regional: sets += [(str(l)+' regression',regional[regional.language==l]) for l in regional.language.unique()]
report=[]
for name,df in sets:
    if df.empty: continue
    p2=prob(v2,df); p3=prob(v3,df)
    for label,p,cutoff in [('V2 Tuned',p2,t2),('V3 Tuned',p3,t3),('Selected V4',w*p2+(1-w)*p3,t)]:
        m=score(df.label,p>=cutoff)
        if df.label.nunique()==1: m.update(Accuracy=float('nan'),Precision=float('nan'),F1=float('nan'),FPR=float('nan'))
        for k in ('Accuracy','Precision','Recall','F1','FPR'): m[k]=round(m[k]*100,2)
        report.append(dict(Dataset=name,Model=label,**m))
report=pd.DataFrame(report); report.to_csv(O/'comparison.csv',index=False)
print(report.to_string(index=False)); print('Active model unchanged. No new independent test set was evaluated.')
