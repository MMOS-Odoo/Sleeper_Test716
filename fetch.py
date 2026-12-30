import json, urllib.request, os, sys, time
L = sys.argv[1] if len(sys.argv) > 1 else '1394092533163761664'
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'raw'); os.makedirs(D, exist_ok=True)
def get(path):
    with urllib.request.urlopen('https://api.sleeper.app/v1' + path, timeout=60) as r:
        return json.load(r)
def save(name, obj): json.dump(obj, open(os.path.join(D, name), 'w'))
lg = get(f'/league/{L}'); save('league.json', lg)
save('users.json', get(f'/league/{L}/users'))
save('rosters.json', get(f'/league/{L}/rosters'))
save('winners_bracket.json', get(f'/league/{L}/winners_bracket'))
save('losers_bracket.json', get(f'/league/{L}/losers_bracket'))
for w in range(1, 19):
    save(f'matchups_{w}.json', get(f'/league/{L}/matchups/{w}'))
    save(f'tx_{w}.json', get(f'/league/{L}/transactions/{w}'))
save('draft_picks.json', get(f"/draft/{lg['draft_id']}/picks"))
save('state.json', get('/state/nfl'))
p = os.path.join(D, 'players.json')
if not os.path.exists(p) or time.time() - os.path.getmtime(p) > 86400:
    save('players.json', get('/players/nfl'))
# ---- dynasty: traded rookie picks + DynastyProcess open data (FantasyPros consensus values / rookie rankings)
save('traded_picks.json', get(f'/league/{L}/traded_picks'))
import csv, io
DP = 'https://raw.githubusercontent.com/dynastyprocess/data/master/files/'
def dp(name, keep=lambda r: True):
    try:
        req = urllib.request.Request(DP + name, headers={'User-Agent': 'league-stats-page'})
        with urllib.request.urlopen(req, timeout=60) as r: rows = list(csv.DictReader(io.StringIO(r.read().decode('utf-8'))))
        save('dp_' + name.replace('.csv', '.json'), [x for x in rows if keep(x)])  # keep the last good file if the feed is down
    except Exception as e:
        print('dynastyprocess', name, 'unavailable:', e)
dp('values.csv')
dp('db_fpecr_latest.csv', lambda r: r.get('page_type') == 'dynasty-rk')
print('fetched')
