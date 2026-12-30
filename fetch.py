import json, urllib.request, os, sys, time
SEED = sys.argv[1] if len(sys.argv) > 1 else '1394092533163761664'  # any season of the league; the rest is found from it
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'raw'); os.makedirs(D, exist_ok=True)
def get(path):
    with urllib.request.urlopen('https://api.sleeper.app/v1' + path, timeout=60) as r:
        return json.load(r)
def save(name, obj, sub=''):
    d = os.path.join(D, sub); os.makedirs(d, exist_ok=True); json.dump(obj, open(os.path.join(d, name), 'w'))
# ---- season chain: walk back through previous_league_id, then forward to any renewal (a league whose previous_league_id is the newest one)
chain = [get(f'/league/{SEED}')]
while chain[0].get('previous_league_id') not in (None, '', '0'):
    try: chain.insert(0, get(f"/league/{chain[0]['previous_league_id']}"))
    except Exception: break
while True:
    last, nxt_lg = chain[-1], None
    for u in get(f"/league/{last['league_id']}/users"):
        try: cands = get(f"/user/{u['user_id']}/leagues/nfl/{int(last['season']) + 1}")
        except Exception: continue
        nxt_lg = next((c for c in cands if c.get('previous_league_id') == last['league_id']), None)
        if nxt_lg: break
    if not nxt_lg: break
    chain.append(get(f"/league/{nxt_lg['league_id']}"))
# stats show the newest season that has started scoring; the newest league overall is the "upcoming" one (rookie draft, traded picks)
played = lambda l: (l.get('settings') or {}).get('last_scored_leg', 0) > 0 or l.get('status') in ('post_season', 'complete')
disp = next((l for l in reversed(chain) if played(l)), chain[-1]); up = chain[-1]
L = disp['league_id']
save('chain.json', [dict(id=l['league_id'], season=l['season'], status=l['status'], name=l['name'], display=l is disp, upcoming=l is up) for l in chain])
print('seasons:', ', '.join(f"{l['season']} ({l['status']})" for l in chain), '| showing', disp['season'], '| upcoming', up['season'])
lg = disp; save('league.json', lg)
save('users.json', get(f'/league/{L}/users'))
save('rosters.json', get(f'/league/{L}/rosters'))
save('winners_bracket.json', get(f'/league/{L}/winners_bracket'))
save('losers_bracket.json', get(f'/league/{L}/losers_bracket'))
for w in range(1, 19):
    save(f'matchups_{w}.json', get(f'/league/{L}/matchups/{w}'))
    save(f'tx_{w}.json', get(f'/league/{L}/transactions/{w}'))
save('draft_picks.json', get(f"/draft/{lg['draft_id']}/picks"))
save('draft.json', get(f"/draft/{lg['draft_id']}"))  # slot_to_roster_id: which team originally owned each draft slot
save('state.json', get('/state/nfl'))
p = os.path.join(D, 'players.json')
if not os.path.exists(p) or time.time() - os.path.getmtime(p) > 86400:
    save('players.json', get('/players/nfl'))
# ---- dynasty: traded rookie picks + DynastyProcess open data (FantasyPros consensus values / rookie rankings)
save('traded_picks.json', get(f"/league/{up['league_id']}/traded_picks"))
# the upcoming league's own draft (after renewal this is the rookie draft; its order is real once the commissioner sets it)
up_draft = None
if up is not disp:
    try: up_draft = next((x for x in get(f"/league/{up['league_id']}/drafts") if x.get('season') == up['season']), None)
    except Exception: pass
save('upcoming_draft.json', up_draft)
# ---- history: every earlier season in the chain (the shown season uses the files above)
import shutil
shutil.rmtree(os.path.join(D, 'hist'), ignore_errors=True)
for l in chain:
    if l is disp or not played(l) or int(l['season']) > int(disp['season']): continue
    sub, lid = os.path.join('hist', l['season']), l['league_id']
    save('league.json', l, sub)
    for n in ('users', 'rosters', 'winners_bracket', 'losers_bracket'): save(f'{n}.json', get(f'/league/{lid}/{n}'), sub)
    last_wk = (l.get('settings') or {}).get('last_scored_leg') or 18
    for w in range(1, last_wk + 1): save(f'matchups_{w}.json', get(f'/league/{lid}/matchups/{w}'), sub)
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
