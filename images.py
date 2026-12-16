import json, os, io, base64, urllib.request, concurrent.futures as cf
from PIL import Image
B = os.path.dirname(os.path.abspath(__file__)); C = os.path.join(B, 'raw', 'img'); os.makedirs(C, exist_ok=True)
d = json.load(open(os.path.join(B, 'site', 'data.json')))
users = json.load(open(os.path.join(B, 'raw', 'users.json'))); rosters = json.load(open(os.path.join(B, 'raw', 'rosters.json')))
jobs = {('p', pid): f'https://sleepercdn.com/content/nfl/players/thumb/{pid}.jpg' for pid in d['players'] if pid.isdigit()}
jobs.update({('p', pid): f'https://sleepercdn.com/images/team_logos/nfl/{pid.lower()}.png' for pid in d['players'] if not pid.isdigit()})
uid = {u['user_id']: u for u in users}
for r in rosters:
    u = uid.get(r['owner_id']) or {}
    url = (u.get('metadata') or {}).get('avatar') or (f"https://sleepercdn.com/avatars/thumbs/{u['avatar']}" if u.get('avatar') else None)
    if url and url.startswith('https://sleepercdn.com/'): jobs[('t', str(r['roster_id']))] = url
def fetch(item):
    (k, i), url = item; f = os.path.join(C, f'{k}_{i}')
    if not os.path.exists(f):
        try:
            with urllib.request.urlopen(url, timeout=30) as r: data = r.read()
        except Exception: data = b''
        open(f, 'wb').write(data)
    data = open(f, 'rb').read()
    if not data: return k, i, None
    try:
        im = Image.open(io.BytesIO(data)); im.load()
        if im.mode in ('RGBA', 'LA', 'P'):
            im = im.convert('RGBA'); bg = Image.new('RGB', im.size, (233, 237, 230)); bg.paste(im, mask=im.split()[-1]); im = bg
        im = im.convert('RGB'); im.thumbnail((96, 96))
        out = io.BytesIO(); im.save(out, 'JPEG', quality=78, optimize=True)
        return k, i, 'data:image/jpeg;base64,' + base64.b64encode(out.getvalue()).decode()
    except Exception:
        return k, i, None
res = {'p': {}, 't': {}}
with cf.ThreadPoolExecutor(12) as ex:
    for k, i, uri in ex.map(fetch, jobs.items()):
        if uri: res[k][i] = uri
json.dump(res, open(os.path.join(B, 'site', 'img.json'), 'w'), separators=(',', ':'))
print('players', len(res['p']), '/', sum(1 for k in jobs if k[0] == 'p'), 'teams', len(res['t']), 'size KB', os.path.getsize(os.path.join(B, 'site', 'img.json')) // 1024)
