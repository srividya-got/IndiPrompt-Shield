from pathlib import Path
from datetime import datetime
import shutil, subprocess

front = Path.cwd() / 'frontend'
app = front / 'src' / 'App.jsx'
chat = front / 'public' / 'chat.html'
old = app.read_text(encoding='utf-8-sig')
anchors = ["import {useState} from 'react'", " async function login(e)", '<div className="headright">', "result?.input||'Awaiting prompt analysis'", "result?.ai_response||(result?.decision", "const [a,b]=await Promise.all"]
if not all(old.count(a)==1 for a in anchors):
    raise SystemExit('Dashboard structure differs from expected version. No files changed.')
new = old.replace(anchors[0], "import {useState,useEffect} from 'react'")
new = new.replace(anchors[1], ''' useEffect(()=>{
   if(session?.role!=='admin'||busy)return;
   let active=true, pending=false;
   async function poll(){
     if(pending)return;pending=true;
     try{
       const [a,b]=await Promise.all([api('/stats',null,session.access_token),api('/logs',null,session.access_token)]);
       if(!active)return;T(a);G(b);
       const latest=b[b.length-1];
       if(latest)V(prev=>!prev||latest.timestamp>prev.timestamp?{...latest,external:true}:prev);
     }catch(e){if(active)E('Live monitoring: '+e.message)}finally{pending=false}
   }
   poll();const timer=setInterval(poll,2000);
   return ()=>{active=false;clearInterval(timer)};
 },[session,busy]);
 async function login(e)''')
new = new.replace(anchors[2], anchors[2]+ '<a href="/chat.html" target="_blank" rel="noopener noreferrer" style={{color:"white",fontWeight:700}}>Open AI Chat ↗</a>')
new = new.replace(anchors[3], "result?.input||(result?.external?'Live event from '+result.username+' (prompt not retained)':'Awaiting prompt analysis')")
new = new.replace(anchors[4], "result?.ai_response||(result?.external&&result?.decision==='ALLOWED'&&result?.llm_status!=='UNAVAILABLE'?'Response delivered to chat client; content not retained in audit logs.':result?.decision")
# Separate client; no direct access to Ollama and no role supplied by client.
html = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Enterprise AI Chat</title><style>
*{box-sizing:border-box}body{margin:0;background:#edf4fc;color:#163451;font:15px system-ui,sans-serif}header{background:#12345b;color:white;padding:18px 22px;display:flex;justify-content:space-between;align-items:center;gap:12px}header strong{font-size:20px}header small{display:block;color:#c5d9ee}main{max-width:780px;margin:24px auto;padding:0 16px}.card{background:white;border:1px solid #cbddef;border-radius:14px;padding:20px;box-shadow:0 5px 18px #12345b12}label{display:block;font-weight:600;margin:12px 0 5px}input,select,textarea{width:100%;padding:10px;border:1px solid #a9bfd5;border-radius:8px;font:inherit;color:inherit;background:white}button{background:#1767cd;color:white;border:0;border-radius:8px;padding:11px 16px;font:inherit;font-weight:700;cursor:pointer}button:disabled{opacity:.5;cursor:wait}.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.row label{flex:1;min-width:110px}.history{height:48vh;min-height:180px;overflow:auto;display:flex;flex-direction:column;gap:12px;padding:8px}.message{white-space:pre-wrap;overflow-wrap:anywhere;max-width:92%;padding:12px;border-radius:10px;background:#eaf3ff;align-self:flex-end}.reply{background:#eef8f2;align-self:flex-start}.denied{background:#fff0f0;color:#a7192e}.note{color:#526b85;font-size:12px}.error{color:#b91c1c;white-space:pre-wrap}.hidden{display:none!important}a{color:inherit}textarea{resize:vertical;min-height:70px}h2{margin-top:0}#login{max-width:430px;margin:auto}#send{width:100%;margin-top:10px}</style></head><body>
<header><div><strong>Enterprise AI Chat</strong><small>Powered by Qwen2.5 · Protected by IndiPrompt Shield</small></div><a href="/" target="_blank" rel="noopener">Admin dashboard ↗</a></header><main>
<form id="login" class="card"><h2>Sign in</h2><p class="note">Use a local prototype account.</p><label for="user">Username</label><input id="user" value="employee" required autocomplete="username"><label for="password">Password</label><input id="password" type="password" value="employee123" required autocomplete="current-password"><p><button id="signin">Sign in</button></p><div class="row"><button type="button" data-account="admin">Admin</button><button type="button" data-account="employee">Employee</button><button type="button" data-account="guest">Guest</button></div><p id="loginError" class="error"></p></form>
<section id="client" class="card hidden"><div class="row"><strong id="identity"></strong><span class="note" style="flex:1">Gateway connected</span><button id="logout">Logout</button></div><hr><div id="history" class="history" aria-live="polite"></div><form id="messageForm"><div class="row"><label>Language<select id="language"><option>auto</option><option>English</option><option>Telugu</option><option>Tenglish</option></select></label><label>Requested resource<select id="resource"><option>general</option><option>internal</option><option>confidential</option></select></label></div><label for="prompt">Message</label><textarea id="prompt" required maxlength="4000" placeholder="Ask the AI assistant..."></textarea><button id="send">Send message</button></form><p class="note">Every message passes through the security gateway. Messages are evaluated independently; no conversation history is sent to the model.</p></section></main>
<script>
const $=id=>document.getElementById(id);let session=null;
async function api(path,body,token){const r=await fetch('/api'+path,{method:'POST',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'Request failed ('+r.status+')');return d}
function add(text,kind=''){const el=document.createElement('div');el.className='message '+kind;el.textContent=text;$('history').append(el);$('history').scrollTop=$('history').scrollHeight;return el}
document.querySelectorAll('[data-account]').forEach(b=>b.onclick=()=>{$('user').value=b.dataset.account;$('password').value=b.dataset.account+'123'});
$('login').onsubmit=async e=>{e.preventDefault();$('signin').disabled=true;$('loginError').textContent='';try{session=await api('/login',{username:$('user').value,password:$('password').value});$('identity').textContent=$('user').value+' · '+session.role;$('password').value='';$('login').classList.add('hidden');$('client').classList.remove('hidden');add('Hello! How can I help?','reply')}catch(err){$('loginError').textContent=err.message}finally{$('signin').disabled=false}};
$('logout').onclick=()=>{session=null;$('history').replaceChildren();$('prompt').value='';$('resource').value='general';$('client').classList.add('hidden');$('login').classList.remove('hidden')};
$('messageForm').onsubmit=async e=>{e.preventDefault();const prompt=$('prompt').value.trim();if(!prompt||!session)return;$('send').disabled=true;$('logout').disabled=true;add(prompt);$('prompt').value='';const pending=add('Checking security policy...','reply');try{const d=await api('/scan',{prompt,language:$('language').value,resource:$('resource').value},session.access_token);if(d.decision==='BLOCKED'){pending.classList.add('denied');pending.textContent='Request denied by IndiPrompt Shield. '+d.reason+' — no LLM request sent.'}else if(d.llm_status==='SUCCESS'||d.llm_status==='RESPONSE_FILTERED'){pending.textContent=d.ai_response||'No response returned.'}else{pending.textContent='Security checks passed, but the LLM is unavailable.'}}catch(err){pending.classList.add('denied');pending.textContent='Request failed: '+err.message}finally{$('send').disabled=false;$('logout').disabled=false;$('history').scrollTop=$('history').scrollHeight}};
</script></body></html>'''
backup=front/('backup-live-chat-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'));backup.mkdir()
shutil.copy2(app,backup/app.name)
if chat.exists():shutil.copy2(chat,backup/chat.name)
try:
    chat.parent.mkdir(exist_ok=True)
    chat.write_text(html,encoding='utf-8')
    app.write_text(new,encoding='utf-8')
    subprocess.run(['cmd.exe','/d','/c','npm.cmd','run','build'],cwd=front,check=True)
except BaseException:
    shutil.copy2(backup/app.name,app)
    if (backup/chat.name).exists():shutil.copy2(backup/chat.name,chat)
    elif chat.exists():chat.unlink()
    raise
print('LIVE CHAT AND MONITOR UPGRADE SUCCESS. Backup:',backup)
print('Chat: http://127.0.0.1:5173/chat.html')
print('Dashboard: http://127.0.0.1:5173/')
