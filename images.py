import json, os, io, base64, urllib.request, concurrent.futures as cf
from PIL import Image
B = os.path.dirname(os.path.abspath(__file__)); C = os.path.join(B, 'raw', 'img'); os.makedirs(C, exist_ok=True)
d = json.load(open(os.path.join(B, 'site', 'data.json')))
users = json.load(open(os.path.join(B, 'raw', 'users.json'))); rosters = json.load(open(os.path.join(B, 'raw', 'rosters.json')))
jobs = {('p', pid): f'https://sleepercdn.com/content/nfl/players/thumb/{pid}.jpg' for pid in d['players'] if pid.isdigit()}
jobs.update({('p', pid): f'https://sleepercdn.com/images/team_logos/nfl/{pid.lower()}.png' for pid in d['players'] if pid.isalpha()})  # D/ST ids are team codes
# college prospects (not in Sleeper yet): ESPN college headshot, matched by name, then confirmed by school + position
import re, urllib.parse
ESPN_CACHE = os.path.join(C, 'espn_ids.json')
espn = json.load(open(ESPN_CACHE)) if os.path.exists(ESPN_CACHE) else {}
def toks(s): return set(re.sub(r'[^a-z ]', ' ', (s or '').lower().replace('&', ' ')).split()) - {'university', 'of', 'the', 'state'} | ({'state'} if 'state' in (s or '').lower() else set())
ALIAS = {'cal': 'california', 'ole miss': 'ole miss', 'ucf': 'ucf', 'byu': 'byu', 'tcu': 'tcu', 'lsu': 'lsu', 'usc': 'usc'}
def espn_get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'league-stats-page'})
    with urllib.request.urlopen(req, timeout=20) as r: return json.load(r)
def espn_headshot(name, pos, college):
    key = f'{name}|{college}'
    if key in espn: return espn[key]
    try:
        q = urllib.parse.urlencode(dict(query=name, type='player', sport='football', league='college-football', limit=6))
        items = espn_get(f'https://site.web.api.espn.com/apis/common/v3/search?{q}').get('items', [])
    except Exception: return None
    want = toks(ALIAS.get(college.lower(), college)); found = None
    for it in items:
        if it.get('displayName', '').lower().replace('.', '') != name.lower().replace('.', ''): continue
        try: a = espn_get(f"https://site.web.api.espn.com/apis/common/v3/sports/football/college-football/athletes/{it['id']}").get('athlete', {})
        except Exception: continue
        t = a.get('team') or {}
        team = toks(' '.join(filter(None, [t.get('displayName'), t.get('location'), t.get('abbreviation')])))
        if want <= team and (a.get('position') or {}).get('abbreviation') == pos:
            found = (a.get('headshot') or {}).get('href') or f"https://a.espncdn.com/i/headshots/college-football/players/full/{it['id']}.png"; break
    if found: espn[key] = found  # only cache hits; misses are retried next run
    return found
for pid, pl in d['players'].items():
    if pid.startswith('rk-') and pl.get('c'):
        url = espn_headshot(pl['n'], pl['p'], pl['c'])
        if url: jobs[('p', pid)] = url
json.dump(espn, open(ESPN_CACHE, 'w'))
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
