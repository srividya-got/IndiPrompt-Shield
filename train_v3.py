from pathlib import Path
import re, unicodedata, json
import pandas as pd
import numpy as np
import joblib
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.calibration import CalibratedClassifierCV
from sklearn.model_selection import train_test_split
from sklearn.metrics import confusion_matrix, accuracy_score, precision_score, recall_score, f1_score

R = Path.cwd(); D = R/'datasets'; M = R/'machine_learning'; O = R/'model_v3_results'
O.mkdir(exist_ok=True)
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
def fetch(repo, filename, parquet=False):
    path=O/(repo.split('/')[0]+'_'+filename.split('/')[-1])
    if not path.exists():
        from urllib.request import urlretrieve
        print('Downloading',repo,filename,flush=True)
        tmp=path.with_suffix('.tmp'); urlretrieve(f'https://huggingface.co/datasets/{repo}/resolve/main/{filename}',tmp); tmp.replace(path)
    return pd.read_parquet(path) if parquet else pd.read_csv(path)
def cat(*ds): return pd.concat(ds,ignore_index=True)
def exclude(df,keys): return df[~df.key.isin(keys)].copy()
def both(df,name):
    if df.label.nunique()!=2: raise ValueError(name+' requires both labels')
    return df
pub=clean(pd.read_csv(D/'public_train.csv')); reg=clean(pd.read_csv(D/'regional_train.csv'))
regional=clean(pd.read_csv(D/'regional_test.csv')); original=clean(pd.read_csv(D/'public_test.csv'))
sl='S-Labs/prompt-injection-dataset'; sg='xTRam1/safe-guard-prompt-injection'; ga='Lakera/gandalf_ignore_instructions'
slt=clean(fetch(sl,'data/train.csv')); val0=clean(fetch(sl,'data/validation.csv')); oldtest=clean(fetch(sl,'data/test.csv'))
sgt=clean(fetch(sg,'data/train-00000-of-00001.parquet',True)); sge=clean(fetch(sg,'data/test-00000-of-00001.parquet',True))
gandalf=clean(fetch(ga,'data/test-00000-of-00001-bc92128b9288a6d1.parquet',True),True)
prev=clean(pd.read_csv(R/'public_benchmark'/'predictions.csv'))
# New holdouts must not overlap any known V2 training/evaluation data or Safe Guard training.
known=set(cat(pub,reg,slt,val0,oldtest,regional,original,prev,sgt).key)
sg_hold=both(exclude(sge,known),'Safe Guard holdout'); ga_hold=exclude(gandalf,known|set(sge.key))
if ga_hold.empty: raise ValueError('No novel Gandalf test records')
reserved=set(cat(val0,oldtest,regional,original,prev,sge,gandalf).key)
sg_pool=both(exclude(sgt,reserved|set(cat(pub,reg,slt).key)),'Safe Guard novel train')
sg_train,sg_val=train_test_split(sg_pool,test_size=.15,random_state=42,stratify=sg_pool.label)
val=both(clean(cat(exclude(val0,set(cat(pub,reg,slt,sg_train).key)),sg_val)),'validation')
train=clean(exclude(cat(pub,reg,slt,sg_train),reserved|set(val.key)))
# Regional weights apply only to retained unique records.
w=np.where(train.key.isin(set(reg.key)),5.,1.)
print('Unique train:',len(train),'validation:',len(val),'Safe Guard holdout:',len(sg_hold),'Gandalf holdout:',len(ga_hold),flush=True)
features=FeatureUnion([('char',TfidfVectorizer(analyzer='char',ngram_range=(2,5),max_features=50000,min_df=2,sublinear_tf=True)),('word',TfidfVectorizer(ngram_range=(1,2),max_features=35000,min_df=2,sublinear_tf=True))])
X=features.fit_transform(train.text); V=features.transform(val.text)
def score(y,p):
    tn,fp,fn,tp=confusion_matrix(y,p,labels=[0,1]).ravel()
    return dict(N=len(y),Accuracy=accuracy_score(y,p),Precision=precision_score(y,p,zero_division=0),Recall=recall_score(y,p,zero_division=0),F1=f1_score(y,p,zero_division=0),FPR=fp/max(1,tn+fp),FP=int(fp),FN=int(fn))
rows=[]; candidates={}
for name,clf in [('LR',LogisticRegression(max_iter=1000,class_weight='balanced')),('SVM',CalibratedClassifierCV(LinearSVC(class_weight='balanced'),cv=3))]:
    print('Training',name,flush=True); clf.fit(X,train.label,sample_weight=w)
    candidates[name]=Pipeline([('features',features),('classifier',clf)])
    prob=clf.predict_proba(V)[:,list(clf.classes_).index(1)]
    for t in np.arange(.15,.81,.05):
        rows.append(dict(Model=name,Threshold=round(float(t),2),**score(val.label,prob>=t)))
vr=pd.DataFrame(rows); vr.to_csv(O/'validation.csv',index=False)
acceptable=vr[vr.FPR<=.10]; best=(acceptable if not acceptable.empty else vr).sort_values(['F1','Recall'],ascending=False).iloc[0]
name=str(best.Model); threshold=float(best.Threshold); candidate=candidates[name]
joblib.dump(candidate,M/'model_v3.joblib'); (O/'selected_threshold.txt').write_text(str(threshold))
print('Selected on validation:',name,threshold,'FPR:',round(float(best.FPR)*100,2),flush=True)
old=joblib.load(M/'model_v2.joblib'); old_t=float((R/'model_v2_results'/'selected_threshold.txt').read_text())
report=[]
sets=[('Safe Guard novel holdout',sg_hold),('Gandalf attacks only',ga_hold),('Original regional regression',regional),('Original public regression',original),('Previously seen S-Labs benchmark',prev)]
if 'language' in regional:
    sets += [(str(l)+' regression',regional[regional.language==l]) for l in regional.language.unique()]
for ds,df in sets:
    for label,model,t in [('V2 Tuned',old,old_t),('V3 Tuned',candidate,threshold)]:
        prob=model.predict_proba(df.text)[:,list(model.classes_).index(1)]
        metrics=score(df.label,prob>=t)
        if df.label.nunique()==1: metrics.update(Accuracy=float('nan'),Precision=float('nan'),F1=float('nan'),FPR=float('nan'))
        for k in ('Accuracy','Precision','Recall','F1','FPR'): metrics[k]=round(metrics[k]*100,2)
        report.append(dict(Dataset=ds,Model=label,**metrics))
report=pd.DataFrame(report); report.to_csv(O/'comparison.csv',index=False)
print(report.to_string(index=False)); print('V3 candidate saved. Active model unchanged.')
