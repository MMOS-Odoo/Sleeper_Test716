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
# ---- upcoming draft: public ADP (next season if published, else current) + league managers' Sleeper mocks
nxt = str(int(lg['season']) + 1)
def ffc(year):
    req = urllib.request.Request(f'https://fantasyfootballcalculator.com/api/v1/adp/ppr?teams={lg["total_rosters"]}&year={year}', headers={'User-Agent': 'league-stats-page'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: d = json.load(r)
        return d if d.get('status') == 'Success' and d.get('players') else None
    except Exception as e:
        print('adp', year, 'unavailable:', e); return None
adp = ffc(nxt)
if adp: adp['year'] = nxt
else:
    adp = ffc(lg['season'])
    if adp: adp['year'] = lg['season']
if adp: save('adp.json', adp)  # keep the last good file if the feed is down
mocks, seen = [], set()
for u in json.load(open(os.path.join(D, 'users.json'))):
    try: ds = get(f"/user/{u['user_id']}/drafts/nfl/{nxt}")
    except Exception: ds = []
    for d in ds:
        if d['draft_id'] in seen or d.get('league_id') or d.get('status') not in ('complete', 'drafting'): continue
        seen.add(d['draft_id'])
        try: pk = get(f"/draft/{d['draft_id']}/picks")
        except Exception: continue
        mocks.append(dict(id=d['draft_id'], by=u['user_id'], teams=(d.get('settings') or {}).get('teams'), status=d['status'], start=d.get('start_time'),
                          picks=[dict(no=x['pick_no'], p=x['player_id'], u=x.get('picked_by')) for x in pk]))
save('mocks.json', mocks)
print('fetched')
