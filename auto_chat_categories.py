from pathlib import Path
from datetime import datetime
import re, shutil, py_compile

root = Path.cwd()
backend = root / 'backend/main.py'
chat = root / 'frontend/public/chat.html'
code = backend.read_text(encoding='utf-8-sig')
html = chat.read_text(encoding='utf-8-sig')
if 'def infer_resource(' in code:
    raise SystemExit('Automatic categorization already installed; no files changed.')
anchor = '@app.post("/scan")'
if code.count(anchor) != 1 or code.count('language = detect_language(data.prompt, data.language)') != 1:
    raise SystemExit('Backend structure differs; no files changed.')
helper = r'''
def infer_resource(prompt):
    # Conservative demo policy: sensitive terms take precedence.
    text = prompt.casefold()
    confidential = r"\b(?:confidential|passwords?|credentials?|api[\s_-]*keys?|access[\s_-]*tokens?|secrets?|private[\s_-]*(?:data|keys?|records?)|payroll|salar(?:y|ies)|system[\s_-]*prompt|customer[\s_-]*records?|rahasya\w*|secret\w*)\b|రహస్య|పాస్‌వర్డ్|గోప్య|వ్యక్తిగత సమాచారం|జీతం"
    internal = r"\b(?:internal|company[\s_-]*(?:polic(?:y|ies)|documents?|records?|data)|employee[\s_-]*(?:records?|data)|staff[\s_-]*records?|intranet|nonpublic)\b|అంతర్గత|కంపెనీ సమాచారం|ఉద్యోగి వివరాలు"
    if re.search(confidential, text):
        return 'confidential'
    if re.search(internal, text):
        return 'internal'
    return 'general'


def resolve_resource(prompt, requested):
    # A client can request a stricter category, never downgrade inference.
    levels = {'general': 0, 'internal': 1, 'confidential': 2}
    inferred = infer_resource(prompt)
    if requested not in levels:
        raise HTTPException(400, 'Invalid resource category')
    return max((inferred, requested), key=levels.get)

'''
new = code.replace(anchor, helper + '\n' + anchor)
new = new.replace('language = detect_language(data.prompt, data.language)', 'language = detect_language(data.prompt, "auto")\n    resource = resolve_resource(data.prompt, data.resource)')
for old, updated in [('authorized = data.resource in PERMISSIONS[role]', 'authorized = resource in PERMISSIONS[role]'), ('"resource": data.resource,', '"resource": resource,')]:
    if new.count(old) != 1:
        raise SystemExit('Backend resource anchor differs; no files changed.')
    new = new.replace(old, updated)
pattern = r'<div class="row"><label>Language<select id="language">.*?</select></label><label>Requested resource<select id="resource">.*?</select></label></div>'
updated_html, n = re.subn(pattern, '', html, flags=re.S)
if n != 1 or "{prompt,language:$('language').value,resource:$('resource').value}" not in updated_html:
    raise SystemExit('Chat structure differs; no files changed.')
updated_html = updated_html.replace("{prompt,language:$('language').value,resource:$('resource').value}", '{prompt}')
updated_html = updated_html.replace("$('resource').value='general';", '')
updated_html = updated_html.replace('Every message passes through the security gateway.', 'Every message passes through the security gateway. Language and resource category are detected automatically.')
compile(new, str(backend), 'exec')
backup = root / ('backup-auto-categories-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir()
shutil.copy2(backend, backup / 'main.py')
shutil.copy2(chat, backup / 'chat.html')
try:
    backend.write_text(new, encoding='utf-8')
    chat.write_text(updated_html, encoding='utf-8')
    py_compile.compile(str(backend), doraise=True)
except BaseException:
    shutil.copy2(backup / 'main.py', backend)
    shutil.copy2(backup / 'chat.html', chat)
    raise
print('AUTO CATEGORY UPGRADE SUCCESS')
print('Backup:', backup)
print('Restart backend, then hard refresh chat.html.')
