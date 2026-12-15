from pathlib import Path
from datetime import datetime
import re, shutil, subprocess

front = Path.cwd() / 'frontend'
app = front / 'src' / 'App.jsx'
css = front / 'src' / 'App.css'
old = app.read_text(encoding='utf-8-sig')
old_css = css.read_text(encoding='utf-8-sig')
pattern = r'<section className="panel v3evaluation">.*?</section>'
if len(re.findall(pattern, old, re.S)) != 1:
    raise SystemExit('Expected V3 evaluation panel not found exactly once. No files changed.')
section = '''<section className="panel v3evaluation compact-v3"><div className="cv-head"><h3><Icon name="chart"/> Model performance</h3><span>V3 · Threshold 0.60</span></div><p className="cv-sub">Safe Guard holdout · 2,011 samples · Offline evaluation</p><div className="cv-layout"><div className="cv-summary"><div className="cv-metrics">{[['Accuracy','99.10%'],['Precision','99.04%'],['Attack recall','98.10%'],['F1-score','98.56%'],['Training samples','18,535'],['Test samples','2,011']].map(([k,v])=><div key={k}><small>{k}</small><strong>{v}</strong></div>)}</div></div><div className="cv-compare"><div className="cv-legend"><b>Benchmark comparison</b><span>V2</span><span>V3</span></div><div className="cv-charts">{[['Safe Guard (2,011)',50.97,99.10],['S-Labs (1,799)',96.16,94.44],['Original public (116)',92.24,81.03],['Gandalf recall (111)',100,94.59],['Telugu (20)',85,85],['Tenglish (20)',90,85]].map(([k,a,b])=><div className="cv-chart" key={k}><b>{k}</b>{[a,b].map((v,i)=><div className="cv-row" key={i}><div className="cv-track"><div className={'cv-fill cv-fill-'+i} style={{width:v+'%'}}/></div><span>{v.toFixed(2)}%</span></div>)}</div>)}</div></div></div><p className="cv-note">Accuracy unless marked recall. V1 original: public 89.66%, Telugu 95%, Tenglish 80%. V3 has fewer Safe Guard false positives but misses more attacks on some other benchmarks. Not universal or live accuracy.</p></section>'''
# Use plain title if the current version does not define the Icon component.
if not re.search(r'\b(?:function|const)\s+Icon\b', old):
    section = section.replace('<Icon name="chart"/> ', '')
new = re.sub(pattern, lambda m: section, old, count=1, flags=re.S)
# Inline a dedicated stylesheet through an explicit import, so it is included even if App.css was not refreshed.
style = '''
.compact-v3{padding:14px 18px !important;overflow:hidden;box-sizing:border-box;color:#12345b;background:#fff;border:1px solid #cbddef;border-radius:12px}
.compact-v3 .cv-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.compact-v3 .cv-head h3{margin:0;font-size:16px;display:flex;align-items:center;gap:8px}
.compact-v3 .cv-head .iconbox{width:29px;height:29px}.compact-v3 .cv-head img{width:17px;height:17px}
.compact-v3 .cv-head>span{font-size:11px;color:#1767cd;background:#eaf3ff;padding:5px 9px;border-radius:20px;font-weight:700}
.compact-v3 .cv-sub{font-size:12px;margin:4px 0 10px;color:#516b87}
.compact-v3 .cv-layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.7fr);gap:16px;align-items:start}
.compact-v3 .cv-metrics{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}
.compact-v3 .cv-metrics>div{min-width:0;background:#edf6ff;border:1px solid #d3e5f8;border-radius:8px;padding:8px 10px;border-left:3px solid #2878d4}
.compact-v3 .cv-metrics>div:nth-child(3),.compact-v3 .cv-metrics>div:nth-child(4){background:#eefaf4;border-left-color:#16865b}
.compact-v3 .cv-metrics small{display:block;font-size:11px;color:#45637e;line-height:1.2}
.compact-v3 .cv-metrics strong{display:block;font-size:23px;line-height:1.2;color:#1767cd;margin-top:3px;font-variant-numeric:tabular-nums}
.compact-v3 .cv-legend{display:flex;align-items:center;gap:12px;font-size:11px;margin-bottom:7px;flex-wrap:wrap}.compact-v3 .cv-legend b{margin-right:auto;font-size:12px}
.compact-v3 .cv-legend span:before{content:'';display:inline-block;width:9px;height:9px;background:#94a3b8;border-radius:2px;margin-right:4px}.compact-v3 .cv-legend span:last-child:before{background:#1767cd}
.compact-v3 .cv-charts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 14px}
.compact-v3 .cv-chart{min-width:0}.compact-v3 .cv-chart>b{display:block;font-size:11px;line-height:1.2;margin-bottom:3px}
.compact-v3 .cv-row{display:flex;align-items:center;gap:5px;margin:3px 0;font-size:10px;line-height:12px}.compact-v3 .cv-row span{width:46px;text-align:right;flex:none;font-variant-numeric:tabular-nums}
.compact-v3 .cv-track{height:8px;flex:1;min-width:0;background:#e7eef6;border-radius:3px;overflow:hidden}.compact-v3 .cv-fill{height:100%;background:#94a3b8;border-radius:3px}.compact-v3 .cv-fill-1{background:linear-gradient(90deg,#1767cd,#3a91e8)}
.compact-v3 .cv-note{font-size:10px;line-height:1.4;color:#647b94;margin:10px 0 0;padding-top:7px;border-top:1px solid #e2ebf4}
@media(max-width:800px){.compact-v3 .cv-layout{grid-template-columns:1fr}}@media(max-width:460px){.compact-v3 .cv-charts{grid-template-columns:1fr}}
'''
# Put CSS in a new imported file rather than depending on existing App.css contents.
new = 'import "./compact-metrics.css"\n' + new if 'import "./compact-metrics.css"' not in new else new
extra = front / 'src' / 'compact-metrics.css'
backup = front / ('backup-compact-metrics-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir()
shutil.copy2(app, backup / app.name)
if extra.exists(): shutil.copy2(extra, backup / extra.name)
try:
    extra.write_text(style, encoding='utf-8')
    app.write_text(new, encoding='utf-8')
    subprocess.run(['cmd.exe','/d','/c','npm.cmd','run','build'],cwd=front,check=True)
except BaseException:
    shutil.copy2(backup / app.name, app)
    if (backup / extra.name).exists(): shutil.copy2(backup / extra.name, extra)
    elif extra.exists(): extra.unlink()
    raise
print('COMPACT METRICS UI SUCCESS. Backup:', backup)
