from pathlib import Path
from datetime import datetime
import re, shutil, subprocess

root = Path.cwd()
front = root / 'frontend'
app = front / 'src' / 'App.jsx'
css = front / 'src' / 'App.css'
old = app.read_text(encoding='utf-8-sig')
old_css = css.read_text(encoding='utf-8-sig')
pattern = r'<section className="panel"><h3>(?:<Icon name="chart"/>)?\s*Baseline vs multilingual accuracy</h3>.*?</section>'
match = re.search(pattern, old, flags=re.S)
if not match:
    raise SystemExit('Expected evaluation section not found. No files changed.')
section = '''<section className="panel v3evaluation"><h3>Model evaluation - V1 / V2 / V3</h3><p>Offline benchmark results, not live traffic accuracy. V3 threshold: 0.60.</p>
<div className="v3metrics">{[['Safe Guard accuracy','99.10%'],['Precision','99.04%'],['Attack recall','98.10%'],['F1-score','98.56%'],['Training samples','18,535'],['Safe Guard holdout','2,011']].map(([k,v])=><div key={k}><small>{k}</small><strong>{v}</strong></div>)}</div>
<div className="v3legend"><span>V2 tuned</span><span>V3 tuned</span></div>
<div className="v3comparisons">{[['Safe Guard accuracy (n=2,011)',50.97,99.10],['S-Labs accuracy (n=1,799)',96.16,94.44],['Original public accuracy (n=116)',92.24,81.03],['Gandalf attack recall (n=111)',100,94.59],['Telugu accuracy (n=20)',85,85],['Tenglish accuracy (n=20)',90,85]].map(([k,a,b])=><div key={k}><b>{k}</b>{[a,b].map((v,i)=><div className="v3barrow" key={i}><div className="v3track"><div className={'v3fill v3fill'+i} style={{width:v+'%'}}/></div><span>{v.toFixed(2)}%</span></div>)}</div>)}</div>
<p>Original V1 evaluation: public 89.66%, Telugu 95%, Tenglish 80%. V3 reduces Safe Guard false positives to 6, but misses more attacks on some other benchmarks. Gandalf contains attacks only; its metric is recall. Results do not establish universal real-world accuracy.</p></section>'''
new = old[:match.start()] + section + old[match.end():]
extra = '''\n.v3metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin:16px 0}.v3metrics>div{padding:14px;border-radius:10px;background:#edf6ff;border:1px solid #c5dff8}.v3metrics small{display:block;color:#45637e}.v3metrics strong{display:block;color:#1767cd;font-size:25px;margin-top:8px}.v3legend{display:flex;gap:20px;margin:14px 0}.v3legend span:before{content:'';display:inline-block;width:12px;height:12px;margin-right:6px;background:#94a3b8;border-radius:3px}.v3legend span:nth-child(2):before{background:#1767cd}.v3comparisons{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px}.v3barrow{display:flex;align-items:center;gap:8px;margin:8px 0}.v3barrow span{min-width:62px;text-align:right;font-variant-numeric:tabular-nums}.v3track{flex:1;height:12px;background:#e5edf5;border-radius:5px;overflow:hidden}.v3fill{height:100%;background:#94a3b8}.v3fill1{background:#1767cd}\n'''
backup = front / ('backup-metrics-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir()
for f in (app,css): shutil.copy2(f,backup/f.name)
try:
    app.write_text(new,encoding='utf-8')
    css.write_text(old_css+extra,encoding='utf-8')
    subprocess.run(['cmd.exe','/d','/c','npm.cmd','run','build'],cwd=front,check=True)
except BaseException:
    for f in (app,css): shutil.copy2(backup/f.name,f)
    raise
print('V3 DASHBOARD METRICS UPDATED. Backup:',backup)
