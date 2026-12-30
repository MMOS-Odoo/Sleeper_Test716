import json, os, collections, datetime
B = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(B, 'raw')
ld = lambda n: json.load(open(os.path.join(R, n)))
lg, users, rosters, bracket, state = ld('league.json'), ld('users.json'), ld('rosters.json'), ld('winners_bracket.json'), ld('state.json')
players = ld('players.json'); picks = ld('draft_picks.json')
uid = {u['user_id']: u for u in users}
last = lg['settings'].get('last_scored_leg') or 0
reg_end = lg['settings']['playoff_week_start'] - 1
cur = max(last, min(state.get('leg') or 0, 18)) if state.get('season') == lg['season'] else last
try:
    losers = ld('losers_bracket.json')
except FileNotFoundError:
    losers = []
teams = {}
for r in rosters:
    u = uid.get(r['owner_id'], {}); s = r['settings']
    teams[r['roster_id']] = dict(id=r['roster_id'], name=(u.get('metadata') or {}).get('team_name') or u.get('display_name') or f"Team {r['roster_id']}",
        manager=u.get('display_name', ''), w=s['wins'], l=s['losses'], t=s.get('ties', 0),
        pf=s['fpts'] + s.get('fpts_decimal', 0) / 100, pa=s.get('fpts_against', 0) + s.get('fpts_against_decimal', 0) / 100,
        maxpf=s.get('ppts', 0) + s.get('ppts_decimal', 0) / 100, moves=0, trades=0, faab=s.get('waiver_budget_used', 0),
        streak=(r.get('metadata') or {}).get('streak', ''))
pinfo = {}
def P(pid):
    if pid not in pinfo:
        p = players.get(pid) or {}
        nm = p.get('full_name') or ((p.get('first_name', '') + ' ' + p.get('last_name', '')).strip()) or (pid if not pid.isdigit() else 'Unknown')
        if p.get('position') == 'DEF': nm = f"{p.get('team', pid)} D/ST"
        pinfo[pid] = dict(n=nm, p=p.get('position') or '', t=p.get('team') or 'FA')
    return pid
weeks, games = [], []
# per player per roster per week
starter_pts = collections.defaultdict(float)   # (rid,pid,week)->pts as starter
any_pts = collections.defaultdict(float)       # (pid, week) -> pts on a league roster
roster_pts = collections.defaultdict(float)    # (rid,pid,week)-> pts while rostered (bench incl)
pos_pts = collections.defaultdict(lambda: collections.defaultdict(float))
bench_pts = collections.defaultdict(float)
for w in range(1, cur + 1):
    m = ld(f'matchups_{w}.json'); sc = {x['roster_id']: round(x.get('points') or 0, 2) for x in m}
    weeks.append(dict(week=w, scores=sc))
    by = collections.defaultdict(list)
    for x in m:
        by[x['matchup_id']].append(x)
        st = [s for s in x.get('starters') or []]
        for i, pid in enumerate(st):
            if pid == '0': continue
            pts = (x.get('starters_points') or [0] * len(st))[i] or 0
            starter_pts[(x['roster_id'], pid, w)] += pts
            if w <= reg_end: pos_pts[x['roster_id']][(players.get(pid) or {}).get('position', 'DEF' if not pid.isdigit() else '?')] += pts
        for pid, pts in (x.get('players_points') or {}).items():
            roster_pts[(x['roster_id'], pid, w)] += pts; any_pts[(pid, w)] += pts
            if pid not in st and w <= reg_end: bench_pts[x['roster_id']] += pts
    for mid, pair in by.items():
        if mid is None or len(pair) != 2: continue
        a, b = pair
        games.append(dict(week=w, a=a['roster_id'], b=b['roster_id'], pa=round(a['points'], 2), pb=round(b['points'], 2), playoff=w > reg_end))
reg_games = [g for g in games if not g['playoff']]
# all-play
for t in teams.values(): t.update(apw=0, apl=0, xw=0.0, hi=0, lo=0)
for wk in weeks:
    if wk['week'] > reg_end: continue
    sc = wk['scores']; n = len(sc) - 1
    ranked = sorted(sc.values(), reverse=True)
    for rid, s in sc.items():
        beat = sum(1 for o, v in sc.items() if o != rid and s > v); lost = sum(1 for o, v in sc.items() if o != rid and s < v)
        teams[rid]['apw'] += beat; teams[rid]['apl'] += lost; teams[rid]['xw'] += beat / n
        if s == ranked[0]: teams[rid]['hi'] += 1
        if s == ranked[-1]: teams[rid]['lo'] += 1
for t in teams.values():
    t['xw'] = round(t['xw'], 2); t['luck'] = round(t['w'] - t['xw'], 2)
    t['eff'] = round(100 * t['pf'] / t['maxpf'], 1) if t['maxpf'] else None
    t['bench'] = round(bench_pts[t['id']], 1); t['pf'] = round(t['pf'], 2); t['pa'] = round(t['pa'], 2); t['maxpf'] = round(t['maxpf'], 2)
    t['pos'] = {k: round(v, 1) for k, v in pos_pts[t['id']].items()}
# h2h
h2h = collections.defaultdict(lambda: [0, 0])
for g in reg_games:
    if g['pa'] > g['pb']: h2h[f"{g['a']}-{g['b']}"][0] += 1; h2h[f"{g['b']}-{g['a']}"][1] += 1
    elif g['pb'] > g['pa']: h2h[f"{g['b']}-{g['a']}"][0] += 1; h2h[f"{g['a']}-{g['b']}"][1] += 1
# transactions
tx_out = []
def after(rid, pid, w0, until=None):
    st = sum(v for (r, p, w), v in starter_pts.items() if r == rid and p == pid and w >= w0 and (until is None or w < until))
    ro = sum(v for (r, p, w), v in roster_pts.items() if r == rid and p == pid and w >= w0 and (until is None or w < until))
    return round(st, 1), round(ro, 1)
alltx = []
for w in range(1, 19):
    for x in ld(f'tx_{w}.json'):
        if x['status'] == 'complete': alltx.append(x)
alltx.sort(key=lambda x: x['status_updated'])
# when does a player leave a roster: next drop/trade-away of pid by rid
def left_week(rid, pid, t0):
    for y in alltx:
        if y['status_updated'] > t0 and (y.get('drops') or {}).get(pid) == rid: return y['leg']
    return None
for x in alltx:
    for rid in x['roster_ids']:
        teams[rid]['moves'] += 1
        if x['type'] == 'trade': teams[rid]['trades'] += 1
    rec = dict(type=x['type'], week=x['leg'], ts=x['status_updated'], faab=(x.get('settings') or {}).get('waiver_bid'), sides=[])
    for rid in x['roster_ids']:
        adds = [P(p) for p, r in (x.get('adds') or {}).items() if r == rid]
        drops = [P(p) for p, r in (x.get('drops') or {}).items() if r == rid]
        got = []
        for p in adds:
            until = left_week(rid, p, x['status_updated'])
            # adds in week w count from week w if processed before games? use leg (waivers process midweek of leg)
            st, ro = after(rid, p, x['leg'], until)
            got.append(dict(p=p, st=st, ro=ro))
        rec['sides'].append(dict(r=rid, add=got, drop=drops, picks=[dict(season=d['season'], round=d['round'], orig=d['roster_id']) for d in x.get('draft_picks') or [] if d['owner_id'] == rid]))
    tx_out.append(rec)
# draft
season_any = collections.defaultdict(float); season_st = collections.defaultdict(float)
for (pid, w), v in any_pts.items():
    if w <= reg_end: season_any[pid] += v
draft = []
for pk in picks:
    pid = P(pk['player_id']); rid = pk['roster_id']
    st = sum(v for (r, p, w), v in starter_pts.items() if r == rid and p == pid and w <= reg_end)
    draft.append(dict(no=pk['pick_no'], rd=pk['round'], slot=pk['draft_slot'], r=rid, p=pid, pts=round(season_any[pid], 1), st=round(st, 1)))
# positional rank among drafted by league points
bypos = collections.defaultdict(list)
for d in draft: bypos[pinfo[d['p']]['p']].append(d)
for pos, lst in bypos.items():
    for i, d in enumerate(sorted(lst, key=lambda d: -d['pts'])): d['prank'] = i + 1
    for i, d in enumerate(sorted(lst, key=lambda d: d['no'])): d['adp'] = i + 1
# top players overall (league roster points, reg season)
top = sorted(season_any.items(), key=lambda kv: -kv[1])[:40]
topp = [dict(p=P(pid), pts=round(v, 1)) for pid, v in top]
# regular-season starts per team: rid -> [[week, pid, pts], ...] (for the What-if page)
starts = collections.defaultdict(list)
for (rid, pid, w), v in sorted(starter_pts.items(), key=lambda kv: (kv[0][0], kv[0][2])):
    if w <= reg_end: starts[rid].append([w, P(pid), round(v, 2)])
starts = dict(starts)
# bracket: Sleeper can lag in posting w/l after a round's week is final; infer from scores
def fill_results(brk, low_wins):
    res = {}
    for b in sorted(brk, key=lambda b: (b['r'], b['m'])):
        for k in ('t1', 't2'):
            f = b.get(k + '_from')
            if not b.get(k) and f and res.get(f.get('w') or f.get('l')):
                b[k] = res[f.get('w') or f.get('l')]['w' if f.get('w') else 'l']
        wk = lg['settings']['playoff_week_start'] + b['r'] - 1
        if not b.get('w') and b.get('t1') and b.get('t2') and wk <= last:
            try:
                pts = {m['roster_id']: m.get('points') or 0 for m in ld(f'matchups_{wk}.json')}
            except FileNotFoundError:
                pts = {}
            a, c = pts.get(b['t1']), pts.get(b['t2'])
            if a is not None and c is not None and a != c:
                hi, lo = (b['t1'], b['t2']) if a > c else (b['t2'], b['t1'])
                b['w'], b['l'] = (lo, hi) if low_wins else (hi, lo)
        if b.get('w'): res[b['m']] = {'w': b['w'], 'l': b['l']}
fill_results(bracket, False)
fill_results(losers, True)
lbr =[dict(m=b['m'], r=b['r'], t1=b.get('t1'), t2=b.get('t2'), w=b.get('w'), l=b.get('l'), p=b.get('p'), t1_from=b.get('t1_from'), t2_from=b.get('t2_from')) for b in losers]
br = [dict(m=b['m'], r=b['r'], t1=b.get('t1'), t2=b.get('t2'), w=b.get('w'), l=b.get('l'), p=b.get('p'), t1_from=b.get('t1_from'), t2_from=b.get('t2_from')) for b in bracket]

# ---------------- fun analytics ----------------
import statistics
lineup = [p for p in lg['roster_positions'] if p != 'BN']
FLEX = {'FLEX': {'RB','WR','TE'}, 'SUPER_FLEX': {'QB','RB','WR','TE'}, 'REC_FLEX': {'WR','TE'}, 'WRRB_FLEX': {'RB','WR'}}
def ppos(pid):
    p = players.get(pid) or {}
    return p.get('position') or ('DEF' if not pid.isdigit() else '?')
def optimal(pp):
    avail = dict(pp); total = 0; used = []
    for slot in sorted(lineup, key=lambda s: s in FLEX):
        elig = FLEX.get(slot, {slot})
        cands = [(v, pid) for pid, v in avail.items() if ppos(pid) in elig]
        if not cands: continue
        v, pid = max(cands); total += v; used.append(pid); del avail[pid]
    return total, used
opt_rows, blunders, perfs, duds = [], [], [], []
for w in range(1, min(last, reg_end) + 1):
    m = ld(f'matchups_{w}.json'); opp = {}
    by = collections.defaultdict(list)
    for x in m: by[x['matchup_id']].append(x)
    for pair in by.values():
        if len(pair) == 2: opp[pair[0]['roster_id']] = pair[1]; opp[pair[1]['roster_id']] = pair[0]
    for x in m:
        rid = x['roster_id']; pp = x.get('players_points') or {}; st = [p for p in (x.get('starters') or []) if p != '0']
        o, used = optimal(pp); act = x.get('points') or 0; o_sc = (opp.get(rid) or {}).get('points') or 0
        opt_rows.append(dict(w=w, r=rid, act=round(act, 2), opt=round(o, 2), opp=opp.get(rid, {}).get('roster_id'), opp_pts=round(o_sc, 2)))
        # biggest single swap: benched player vs started player he could replace
        sp = dict(zip(x.get('starters') or [], x.get('starters_points') or []))
        best = None
        for b in pp:
            if b in st: continue
            for i, s_pid in enumerate(x.get('starters') or []):
                if s_pid == '0': continue
                slot = lineup[i] if i < len(lineup) else None
                if slot and ppos(b) in FLEX.get(slot, {slot}):
                    gain = pp[b] - (sp.get(s_pid) or 0)
                    if gain > 0 and (best is None or gain > best[0]): best = (gain, P(b), pp[b], P(s_pid), sp.get(s_pid) or 0)
        if best: blunders.append(dict(w=w, r=rid, gain=round(best[0], 2), bench=best[1], bp=round(best[2], 2), start=best[3], sp=round(best[4], 2),
                                     lost=act < o_sc, flip=act < o_sc and act + best[0] > o_sc))
        for pid, v in pp.items():
            perfs.append(dict(w=w, r=rid, p=P(pid), pts=round(v, 2), started=pid in st))
        for s_pid, v in sp.items():
            if s_pid != '0' and v is not None and v <= 2: duds.append(dict(w=w, r=rid, p=P(s_pid), pts=round(v, 2)))
perfs.sort(key=lambda z: -z['pts'])
blunders.sort(key=lambda z: -z['gain'])
duds.sort(key=lambda z: z['pts'])
# consistency
for t in teams.values():
    sc = [wk['scores'][t['id']] for wk in weeks if wk['week'] <= reg_end]
    t['sd'] = round(statistics.pstdev(sc), 2); t['avg'] = round(sum(sc) / len(sc), 2)
    t['close_w'] = sum(1 for g in reg_games if (g['a'] == t['id'] and 0 < g['pa'] - g['pb'] < 5) or (g['b'] == t['id'] and 0 < g['pb'] - g['pa'] < 5))
    t['close_l'] = sum(1 for g in reg_games if (g['a'] == t['id'] and 0 < g['pb'] - g['pa'] < 5) or (g['b'] == t['id'] and 0 < g['pa'] - g['pb'] < 5))
    rows = [o for o in opt_rows if o['r'] == t['id']]
    t['self_l'] = sum(1 for o in rows if o['act'] < o['opp_pts'] < o['opt'])
    t['opt_sum'] = round(sum(o['opt'] for o in rows), 2)
# hot potato: distinct rosters per player across the season
homes = collections.defaultdict(set)
for w in range(1, last + 1):
    for x in ld(f'matchups_{w}.json'):
        for pid in x.get('players') or []: homes[pid].add(x['roster_id'])
adds = collections.Counter(p for x in alltx for p in (x.get('adds') or {}))
potato = sorted(((pid, len(r), adds[pid]) for pid, r in homes.items()), key=lambda z: (-z[1], -z[2]))[:10]
potato = [dict(p=P(pid), homes=n, adds=a, rs=sorted(homes[pid])) for pid, n, a in potato]
pairs = collections.Counter(tuple(sorted(x['roster_ids'])) for x in alltx if x['type'] == 'trade')
nicks = []
for r in rosters:
    for k, v in (r.get('metadata') or {}).items():
        if k.startswith('p_nick_') and v: nicks.append(dict(r=r['roster_id'], p=P(k[7:]), nick=v))
tops = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0]))
for (r, p, w), v in starter_pts.items():
    if w <= reg_end: tops[r][p][0] += v; tops[r][p][1] += 1
tops = {r: [[P(p), round(v[0], 1), v[1]] for p, v in sorted(d.items(), key=lambda kv: -kv[1][0])[:6]] for r, d in tops.items()}
fun = dict(tops=tops, opt=opt_rows, blunders=blunders[:25], perfs=perfs[:40], benched=[p for p in perfs if not p['started']][:15], duds=duds[:20],
           potato=potato, pairs=[dict(ids=list(k), n=n) for k, n in pairs.most_common()], nicks=nicks)

# ---------------- dynasty: rookie draft picks, values, rookie rankings ----------------
import re, unicodedata
def norm(n):
    n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[^a-z ]", '', n.replace('-', ' '))
    return ' '.join(w for w in n.split() if w not in ('jr', 'sr', 'ii', 'iii', 'iv', 'v'))
idx = {}
for pid, pl in players.items():
    if not pid.isdigit() or pl.get('position') not in ('QB', 'RB', 'WR', 'TE', 'K'): continue
    nm = pl.get('full_name') or f"{pl.get('first_name', '')} {pl.get('last_name', '')}"
    k = (norm(nm), pl['position'])
    if k not in idx or (pl.get('team') and not players[idx[k]].get('team')): idx[k] = pid
def ldx(n, default=None):
    try: return ld(n)
    except FileNotFoundError: return default
nxt = str(int(lg['season']) + 1); NT = lg['total_rosters']; RR = lg['settings'].get('draft_rounds') or 4
# projected rookie draft order: non-playoff teams worst-first by regular-season standing, then playoff teams by final place (champion last)
stand = [t['id'] for t in sorted(teams.values(), key=lambda t: (-t['w'], -t['pf']))]
npo = lg['settings'].get('playoff_teams') or 6
place, decided = {}, {}
for b in br:
    if b.get('p') and b.get('t1') and b.get('t2'):
        if b.get('w'): hi, lo, ok = b['w'], b['l'], True
        else: hi, lo = sorted([b['t1'], b['t2']], key=stand.index); ok = False  # undecided: better seed assumed
        place[hi], place[lo] = b['p'], b['p'] + 1; decided[hi] = decided[lo] = ok
order = [dict(slot=i + 1, r=rid, why=f"#{stand.index(rid) + 1} in regular season, missed playoffs", sure=True) for i, rid in enumerate(reversed(stand[npo:]))]
po = sorted(stand[:npo], key=lambda r: -place.get(r, npo))
ordn = {1: 'champion', 2: 'runner-up', 3: '3rd place', 4: '4th place', 5: '5th place', 6: '6th place'}
order += [dict(slot=len(order) + i + 1, r=rid, why=('' if decided.get(rid) else 'projected ') + ordn.get(place.get(rid), 'playoffs'), sure=bool(decided.get(rid))) for i, rid in enumerate(po)]
upd = ldx('upcoming_draft.json')  # renewed league's rookie draft: use its real order once the commissioner sets it
s2r = (upd or {}).get('slot_to_roster_id') or {}
if upd and upd.get('season') == nxt and len(s2r) == NT:
    order = [dict(slot=int(s), r=int(r), why='set in Sleeper', sure=True) for s, r in sorted(s2r.items(), key=lambda kv: int(kv[0]))]
slot_of = {o['r']: o['slot'] for o in order}
# pick values (1QB) from DynastyProcess
vals = ldx('dp_values.json', [])
pval = {v['player']: float(v['value_1qb']) for v in vals if v.get('pos') == 'PICK' and v.get('value_1qb') not in (None, '', 'NA')}
ordw = {1: '1st', 2: '2nd', 3: '3rd', 4: '4th', 5: '5th'}
def pick_value(season, rnd, slot):
    if season == nxt and slot:
        tier = 'Early' if slot <= round(NT * 0.3) else 'Mid' if slot <= round(NT * 0.7) else 'Late'
        return pval.get(f'{season} {tier} {ordw[rnd]}'), f'{tier} {ordw[rnd]}'
    for s in (season, str(int(nxt) + 1)):  # years past the feed's horizon use its furthest year
        if f'{s} {ordw[rnd]}' in pval: return pval[f'{s} {ordw[rnd]}'], ordw[rnd]
    return None, ordw[rnd]
traded = {(x['season'], x['round'], x['roster_id']): x['owner_id'] for x in ldx('traded_picks.json', [])}
seasons = sorted({nxt} | {s for (s, _, _) in traded if s >= nxt})
picks = []
for s in seasons:
    for rnd in range(1, RR + 1):
        for rid in teams:
            slot = slot_of.get(rid) if s == nxt else None
            v, tier = pick_value(s, rnd, slot)
            picks.append(dict(s=s, rd=rnd, slot=slot, orig=rid, own=traded.get((s, rnd, rid), rid), v=round(v) if v else 0, tier=tier))
# team dynasty value
pv = {}
for v in vals:
    if v.get('pos') in ('QB', 'RB', 'WR', 'TE') and v.get('value_1qb') not in (None, '', 'NA'):
        pid = idx.get((norm(v['player']), v['pos']))
        if pid: pv[pid] = float(v['value_1qb'])
tval = {}
for r in rosters:
    ps = [p for p in (r.get('players') or []) if (players.get(p) or {}).get('position') in ('QB', 'RB', 'WR', 'TE')]
    ages = [(players[p].get('age'), pv.get(p, 0)) for p in ps if players[p].get('age')]
    wsum = sum(w for _, w in ages)
    top = sorted(ps, key=lambda p: -pv.get(p, 0))[:3]
    tval[r['roster_id']] = dict(pv=round(sum(pv.get(p, 0) for p in ps)), kv=sum(k['v'] for k in picks if k['own'] == r['roster_id']),
        age=round(sum(a for a, _ in ages) / len(ages), 1) if ages else None, wage=round(sum(a * w for a, w in ages) / wsum, 1) if wsum else None,
        top=[[P(p), round(pv.get(p, 0))] for p in top if pv.get(p)])
# rookie rankings (FantasyPros consensus via DynastyProcess); only shown once they cover the next class
rk_rows = sorted(ldx('dp_db_fpecr_latest.json', []), key=lambda x: float(x['ecr']))
dy = {v['fp_id']: v['draft_year'] for v in vals if v.get('fp_id') and v.get('draft_year') not in (None, '', 'NA')}
cls = collections.Counter(dy[x['id']] for x in rk_rows if x.get('id') in dy)
rk_class = cls.most_common(1)[0][0] if cls else (nxt if rk_rows else None)
rookies = []
if rk_class == nxt:
    for x in rk_rows:
        pid = idx.get((norm(x['player']), x['pos']))
        if pid: P(pid)
        else: pid = f"fp{x['id']}"; pinfo[pid] = dict(n=x['player'], p=x['pos'], t=x.get('team') if x.get('team') not in (None, '', 'NA') else 'FA')
        rookies.append(dict(p=pid, ecr=float(x['ecr']), best=x.get('best'), worst=x.get('worst'), sd=x.get('sd')))
rk_src = [dict(name='FantasyPros consensus via DynastyProcess', url='https://github.com/dynastyprocess/data', date=(rk_rows[0].get('scrape_date') if rk_rows else None), format='1QB')] if rookies else []
# until the feed covers the next class, blend the hand-maintained lists in rookies_<next>.json
man_path = os.path.join(B, f'rookies_{nxt}.json')
if not rookies and os.path.exists(man_path):
    man = json.load(open(man_path))
    agg = {}
    for si, src in enumerate(man['sources']):
        for i, (nm, pos, col) in enumerate(src['ranks']):
            a = agg.setdefault((norm(nm), pos), dict(n=nm, pos=pos, col=col, r={}, newest=''))
            a['r'][si] = i + 1
            if src['date'] >= a['newest']: a['col'], a['newest'] = col, src['date']  # newest list wins on transfers
    for a in agg.values():
        full = [a['r'].get(si, len(s['ranks']) + 5) for si, s in enumerate(man['sources'])]
        a['avg'] = sum(full) / len(full)
    for i, a in enumerate(sorted(agg.values(), key=lambda a: (a['avg'], -len(a['r'])))):
        pid = 'rk-' + norm(a['n']).replace(' ', '-'); pinfo[pid] = dict(n=a['n'], p=a['pos'], t='FA', c=a['col'])  # stable id (image cache key)
        rookies.append(dict(p=pid, ecr=round(a['avg'], 1), best=str(min(a['r'].values())), worst=str(max(a['r'].values())), lists=len(a['r']), col=a['col']))
    rk_class = man['class']
    rk_src = [dict(name=s['name'], url=s['url'], date=s['date'], format=s['format']) for s in man['sources']]
dyn = dict(next=nxt, rounds=RR, order=order, picks=picks, tval=tval, rookies=rookies, rk_class=rk_class, rk_src=rk_src, nsrc=len(rk_src),
           values_date=(vals[0].get('scrape_date') if vals else None), rk_date=(rk_rows[0].get('scrape_date') if rk_rows else None),
           champ_done=all(o['sure'] for o in order))
# ---------------- trade lab: calculator data + report cards graded on today's dynasty value ----------------
rost = {r['roster_id']: [P(p) for p in (r.get('players') or []) if (players.get(p) or {}).get('position') in ('QB', 'RB', 'WR', 'TE')] for r in rosters}
dft = ldx('draft.json') or {}
slot_by_roster = {int(r): int(s) for s, r in (dft.get('slot_to_roster_id') or {}).items()}
made = {(pk['round'], pk['draft_slot']): pk['player_id'] for pk in picks_raw} if (picks_raw := ldx('draft_picks.json', [])) else {}
def pick_asset(season, rnd, orig):
    if season <= lg['season']:  # already drafted: worth whoever it became
        pid = made.get((rnd, slot_by_roster.get(orig)))
        return dict(s=season, rd=rnd, orig=orig, v=round(pv.get(pid, 0)) if pid else 0, became=P(pid) if pid else None, tier=f"{season} round {rnd}")
    v, tier = pick_value(season, rnd, slot_of.get(orig) if season == nxt else None)
    return dict(s=season, rd=rnd, orig=orig, v=round(v or 0), became=None, tier=f"{season} {tier}")
def letter(s):
    for cut, g in ((.75, 'A+'), (.67, 'A'), (.60, 'A-'), (.55, 'B+'), (.45, 'B'), (.40, 'C+'), (.33, 'C'), (.25, 'D')):
        if s >= cut: return g
    return 'F'
GP = {'A+': 4.3, 'A': 4.0, 'A-': 3.7, 'B+': 3.3, 'B': 3.0, 'C+': 2.3, 'C': 2.0, 'D': 1.0, 'F': 0.0}
cards = []
for x in alltx:
    if x['type'] != 'trade': continue
    sd = {rid: dict(r=rid, got=[], picks=[], vin=0, vout=0, st=0.0) for rid in x['roster_ids']}
    for pid, rid in (x.get('adds') or {}).items():
        v = round(pv.get(pid, 0)); giver = (x.get('drops') or {}).get(pid)
        st, _ = after(rid, pid, x['leg'], left_week(rid, pid, x['status_updated']))
        sd[rid]['got'].append(dict(p=P(pid), v=v, st=st)); sd[rid]['vin'] += v; sd[rid]['st'] += st
        if giver in sd: sd[giver]['vout'] += v
    for d in x.get('draft_picks') or []:
        a = pick_asset(d['season'], d['round'], d['roster_id'])
        if d['owner_id'] in sd: sd[d['owner_id']]['picks'].append(a); sd[d['owner_id']]['vin'] += a['v']
        if d['previous_owner_id'] in sd: sd[d['previous_owner_id']]['vout'] += a['v']
    for s in sd.values():
        tot = s['vin'] + s['vout']; s['share'] = round(s['vin'] / tot, 3) if tot else 0.5
        s['grade'] = letter(s['share']); s['st'] = round(s['st'], 1)
        s['got'].sort(key=lambda a: -a['v']); s['picks'].sort(key=lambda a: -a['v'])
    cards.append(dict(ts=x['status_updated'], week=x['leg'], sides=list(sd.values())))
gpa = collections.defaultdict(list)
for c in cards:
    for s in c['sides']: gpa[s['r']].append(s)
trade_gpa = {rid: dict(gpa=round(sum(GP[s['grade']] for s in ss) / len(ss), 2), n=len(ss), net=sum(s['vin'] - s['vout'] for s in ss)) for rid, ss in gpa.items()}
tradelab = dict(pv={p: round(v) for p, v in pv.items() if p in pinfo or any(p in r for r in rost.values())}, rost=rost, cards=cards, gpa=trade_gpa)
for p in tradelab['pv']: P(p)
print('trade lab: cards', len(cards), 'rostered valued', sum(1 for r in rost.values() for p in r if pv.get(p)))
print('dynasty: picks', len(picks), 'traded', sum(1 for k in picks if k['own'] != k['orig']), 'values matched', len(pv), 'rookie class', rk_class, 'shown', len(rookies))

# ---------------- league history (every season in the chain, managers tracked by Sleeper user) ----------------
def season_pack(path, l, wk_last, wb, lb):
    rd = lambda n: json.load(open(os.path.join(path, n)))
    us = {u['user_id']: u for u in rd('users.json')}
    rmap = {}
    for r in rd('rosters.json'):
        u = us.get(r['owner_id']) or {}
        rmap[r['roster_id']] = dict(k=r['owner_id'] or f"r{r['roster_id']}", name=u.get('display_name') or f"Team {r['roster_id']}",
                                    team=(u.get('metadata') or {}).get('team_name') or u.get('display_name') or f"Team {r['roster_id']}")
    ps = l['settings'].get('playoff_week_start') or 15
    gms = []
    for w in range(1, wk_last + 1):
        f = os.path.join(path, f'matchups_{w}.json')
        if not os.path.exists(f): continue
        by = collections.defaultdict(list)
        for x in json.load(open(f)):
            if x.get('matchup_id') is not None: by[x['matchup_id']].append(x)
        for pair in by.values():
            if len(pair) == 2 and (pair[0].get('points') or pair[1].get('points')):
                gms.append(dict(w=w, a=pair[0]['roster_id'], b=pair[1]['roster_id'], pa=round(pair[0]['points'] or 0, 2), pb=round(pair[1]['points'] or 0, 2), po=w >= ps))
    return dict(season=l['season'], rmap=rmap, games=gms, wb=wb, lb=lb, ps=ps)
packs = []
for c in ldx('chain.json', []):
    hp = os.path.join(R, 'hist', c['season'])
    if c.get('display'): packs.append(season_pack(R, lg, last, br, lbr))
    elif os.path.isdir(hp):
        hl = json.load(open(os.path.join(hp, 'league.json')))
        packs.append(season_pack(hp, hl, hl['settings'].get('last_scored_leg') or 18, json.load(open(os.path.join(hp, 'winners_bracket.json'))), json.load(open(os.path.join(hp, 'losers_bracket.json')))))
if not packs: packs.append(season_pack(R, lg, last, br, lbr))
mgr, h2h_all, hist_seasons = {}, collections.defaultdict(lambda: [0, 0, 0]), []
rec_hi, rec_blow = [], []
cur_owner = {r['owner_id']: r['roster_id'] for r in rosters if r.get('owner_id')}
for pk in packs:
    rm = pk['rmap']; K = lambda rid: rm[rid]['k']
    for rid, m in rm.items():
        e = mgr.setdefault(m['k'], dict(name=m['name'], team=m['team'], seasons=[], w=0, l=0, t=0, pf=0.0, pa=0.0, pw=0, pl=0, titles=0, finals=0, po=0, toilets=0, best=None))
        e['name'], e['team'] = m['name'], m['team']  # newest season wins (packs are oldest first)
        e['seasons'].append(pk['season'])
    st = {rid: [0, 0, 0, 0.0] for rid in rm}
    for g in pk['games']:
        a, b = K(g['a']), K(g['b'])
        for rid, s in ((g['a'], g['pa']), (g['b'], g['pb'])): rec_hi.append(dict(s=pk['season'], w=g['w'], m=K(rid), pts=s, po=g['po']))
        rec_blow.append(dict(s=pk['season'], w=g['w'], a=a, b=b, pa=g['pa'], pb=g['pb'], po=g['po'], d=round(abs(g['pa'] - g['pb']), 2)))
        if g['po']: continue
        mgr[a]['pf'] += g['pa']; mgr[a]['pa'] += g['pb']; mgr[b]['pf'] += g['pb']; mgr[b]['pa'] += g['pa']
        st[g['a']][3] += g['pa']; st[g['b']][3] += g['pb']
        i = 0 if g['pa'] > g['pb'] else 1 if g['pa'] < g['pb'] else 2
        for x, y, j in ((a, b, i), (b, a, {0: 1, 1: 0, 2: 2}[i])):
            mgr[x][('w', 'l', 't')[j]] += 1; h2h_all[f'{x}|{y}'][j] += 1
        st[g['a']][i] += 1; st[g['b']][{0: 1, 1: 0, 2: 2}[i]] += 1
    for b in pk['wb']:
        if b.get('w') and b.get('p') != 5: mgr[K(b['w'])]['pw'] += 1; mgr[K(b['l'])]['pl'] += 1
    for rid in {t for b in pk['wb'] for t in (b.get('t1'), b.get('t2')) if isinstance(t, int)}: mgr[K(rid)]['po'] += 1
    fin = {b['p']: b for b in pk['wb'] if b.get('p')}
    champ = fin.get(1, {}).get('w'); ru = fin.get(1, {}).get('l'); third = fin.get(3, {}).get('w')
    tb = next((b.get('w') for b in pk['lb'] if b.get('p') == 1), None)
    if champ: mgr[K(champ)]['titles'] += 1
    for rid in (champ, ru):
        if rid: mgr[K(rid)]['finals'] += 1
    if tb: mgr[K(tb)]['toilets'] += 1
    for p_, rid in ((1, champ), (2, ru), (3, third)):
        if rid and (mgr[K(rid)]['best'] is None or p_ < mgr[K(rid)]['best']): mgr[K(rid)]['best'] = p_
    reg1 = max(st, key=lambda r: (st[r][0] + st[r][2] / 2, st[r][3])) if st else None
    ptl = max(st, key=lambda r: st[r][3]) if st else None
    hist_seasons.append(dict(s=pk['season'], champ=K(champ) if champ else None, ru=K(ru) if ru else None, third=K(third) if third else None,
        toilet=K(tb) if tb else None, reg1=K(reg1) if reg1 else None, reg1_rec=f"{st[reg1][0]}-{st[reg1][1]}" + (f"-{st[reg1][2]}" if st[reg1][2] else '') if reg1 else '',
        pts=K(ptl) if ptl else None, pts_v=round(st[ptl][3], 2) if ptl else 0,
        finalists=[K(r) for r in (fin.get(1, {}).get('t1'), fin.get(1, {}).get('t2')) if isinstance(r, int)]))
for k, e in mgr.items():
    e['pf'] = round(e['pf'], 2); e['pa'] = round(e['pa'], 2); e['rid'] = cur_owner.get(k)
history = dict(seasons=hist_seasons, mgr=mgr, h2h=dict(h2h_all),
    hi=sorted(rec_hi, key=lambda r: -r['pts'])[:10], lo=sorted([r for r in rec_hi if r['pts'] > 0], key=lambda r: r['pts'])[:10],
    blow=sorted(rec_blow, key=lambda r: -r['d'])[:10], close=sorted(rec_blow, key=lambda r: r['d'])[:10])
print('history: seasons', [s['s'] for s in hist_seasons], 'managers', len(mgr))

out = dict(league=dict(id=lg['league_id'], name=lg['name'], season=lg['season'], status=lg['status'], teams=lg['total_rosters'],
            last_scored=last, cur_week=cur, reg_end=reg_end, playoff_teams=lg['settings'].get('playoff_teams'), rec=lg['scoring_settings'].get('rec'),
            lineup=[p for p in lg['roster_positions'] if p != 'BN'], fetched=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')),
           teams=list(teams.values()), weeks=weeks, games=games, h2h=dict(h2h), tx=tx_out, draft=draft, top=topp, starts=starts, dyn=dyn, history=history, tradelab=tradelab, bracket=br, losers=lbr, players=pinfo, fun=fun)
json.dump(out, open(os.path.join(B, 'site', 'data.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
print('ok', len(json.dumps(out)) // 1024, 'KB')
for t in sorted(teams.values(), key=lambda t: (-t['w'], -t['pf'])):
    print(f"{t['name'][:24]:24} {t['w']}-{t['l']} pf {t['pf']} xw {t['xw']} luck {t['luck']:+} eff {t['eff']} moves {t['moves']} tr {t['trades']}")
best = sorted((s for tx in tx_out if tx['type']!='trade' for s in tx['sides'] for a in s['add'] for s in [dict(a=a, r=s['r'])]), key=lambda z: -z['a']['st'])[:5]
for b in best: print('pickup', teams[b['r']]['name'][:20], pinfo[b['a']['p']]['n'], b['a'])
