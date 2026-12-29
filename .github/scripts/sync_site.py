"""Держит сайт (docs/) в соответствии с последними HTML-версиями приложений.

Версия берётся из имени файла и может быть из любого числа частей: 1.1, 1.1.1.
Для QR и учёта главный источник — version.json приложения. Для календаря смен
version.json описывает только APK, поэтому берётся старшая версия из файлов
grafik_*.html в папке grafik-smen/ или docs/.
"""
import datetime, hashlib, json, pathlib, re, shutil, subprocess, sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
DOCS = ROOT / 'docs'
INDEX = DOCS / 'index.html'
VER = r'(\d+(?:\.\d+)+)'
APPS = {
    'qr':     ('qr-generator-html',   'webUrl',  'webSha256',  rf'qr-generator_{VER}_web\.html'),
    'income': ('income-and-expenses', 'htmlUrl', 'htmlSha256', rf'income-and-expenses_{VER}\.html'),
    'grafik': ('grafik-smen',         None,      None,         rf'grafik_{VER}\.html'),
}

def version_of(path, pattern):
    m = re.fullmatch(pattern, path.name)
    return tuple(int(x) for x in m.group(1).split('.')) if m else None

def latest(folder, url_key, sha_key, pattern):
    if url_key:
        info = json.loads((ROOT / folder / 'version.json').read_text(encoding='utf-8'))
        src = ROOT / folder / info[url_key].rsplit('/', 1)[-1]
        if version_of(src, pattern) is None:
            raise SystemExit(f'{folder}: непонятное имя файла {src.name}')
        want = info.get(sha_key, '').lower()
        if want and hashlib.sha256(src.read_bytes()).hexdigest() != want:
            raise SystemExit(f'{folder}: SHA-256 файла {src.name} не совпадает с version.json')
        return src
    found = [p for d in (ROOT / folder, DOCS) if d.is_dir()
             for p in d.glob('*.html') if version_of(p, pattern)]
    return max(found, key=lambda p: version_of(p, pattern))

def note_from_git(src):
    out = subprocess.run(['git', '-C', str(ROOT), 'log', '-1', '--format=%s', '--', str(src)],
                         capture_output=True, text=True).stdout.strip()
    out = re.sub(rf'^.*?{VER}\s*:\s*', '', out)
    return (out[:1].upper() + out[1:]) if out else 'Новая версия.'

def js(text):
    return text.replace('\\', '\\\\').replace("'", "\\'").replace('<', '\\x3c')

html = INDEX.read_text(encoding='utf-8')
changed = []
for key, (folder, url_key, sha_key, pattern) in APPS.items():
    src = latest(folder, url_key, sha_key, pattern)
    ver = re.fullmatch(pattern, src.name).group(1)
    dst = DOCS / src.name
    if src != dst and (not dst.exists() or dst.read_bytes() != src.read_bytes()):
        shutil.copyfile(src, dst)
        changed.append(src.name)
    for old in DOCS.glob('*.html'):
        if old.name != dst.name and version_of(old, pattern):
            old.unlink()
            changed.append('-' + old.name)
    row = re.compile(rf"(\{{ key:'{key}',[^\n]*?file:')[^']*('\s*,\s*ver:')[^']*(')")
    html, n = row.subn(lambda m: m[1] + dst.name + m[2] + 'v' + ver + m[3], html)
    if n != 1:
        raise SystemExit(f'В index.html не найдена строка приложения {key}')
    if not re.search(rf"key:'{key}',\s*ver:'v{re.escape(ver)}'", html):
        entry = (f"    {{ date:'{datetime.date.today().isoformat()}', key:'{key}', "
                 f"ver:'v{ver}', text:'{js(note_from_git(src))}' }},\n")
        if 'var HISTORY = [\n' not in html:
            raise SystemExit('В index.html не найден список HISTORY')
        html = html.replace('var HISTORY = [\n', 'var HISTORY = [\n' + entry, 1)
    print(f'{key}: {ver}')

INDEX.write_text(html, encoding='utf-8')
print('изменены файлы:', changed or 'нет')
