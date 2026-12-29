"""Live slip tracker view (read-only). Cards/honesty rules copied from master-betting live_tracker webapp.
Reads tracker_data/live_tracker.json (published by publish_tracker.sh) and, when reachable, the newest copy on GitHub."""
import html, json, time, datetime as dt
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

PT = ZoneInfo('America/Los_Angeles')
LOCAL = Path(__file__).resolve().parent / 'tracker_data' / 'live_tracker.json'
RAW = 'https://raw.githubusercontent.com/blainemt/betting-streamlit/main/tracker_data/live_tracker.json'
STALE_MIN = 30

E = html.escape


def money(v):
    return '?' if v is None or v < 0 else ('$%s' % format(v, ',.2f'))


def pct(v):
    if v is None or v < 0:
        return 'unknown'
    if v == 0:
        return '0%'
    if v < 0.1:
        return '%.3f%%' % v
    if v < 10:
        return '%.2f%%' % v
    return '%.1f%%' % v


def pct_small(v):
    """Like pct(), but keeps tiny chances visible (0.0001% instead of rounding to 0.000%)."""
    if v is not None and 0 < v < 0.001:
        t = '%.6f' % v
        t = t.rstrip('0')
        if len(t.split('.')[1]) < 4:
            t = t + '0' * (4 - len(t.split('.')[1]))
        return t + '%'
    return pct(v)


def model_line(r, b):
    """Model's predicted chance the parlay wins, shown under the live-priced line."""
    if 'model_kind' not in r:
        return ''
    kind = r.get('model_kind')
    if b == 'busted' or kind == 'lost':
        return '<div class="sub model">model predicted chance to win: 0% (a leg missed)</div>'
    if b == 'won' or kind == 'won':
        return ''
    n, m = r.get('model_n', 0), r.get('model_m', 0)
    v = r.get('model', -1)
    if kind == 'na' or v is None or v < 0 or not n:
        return '<div class="sub model">Model: n/a <span class="dim">(no model probability on record for its open legs)</span></div>'
    if kind == 'pure':
        return '<div class="sub model">model predicts <b>%s</b> chance to win <span class="dim">(%d/%d open legs modeled)</span></div>' % (pct_small(v), n, m)
    extra = ''
    if r.get('model_unpriced'):
        extra = ', %d unpriced and left out' % r['model_unpriced']
    return ('<div class="sub model">Model est <b>%s</b> chance to win <span class="dim">(%d/%d open legs modeled, rest live-priced%s)</span></div>'
            % (pct_small(v), n, m, extra))


def card_kalshi(r):
    b = r.get('bucket') or ('busted' if r['status'] == 'lost' else 'won' if r['status'] == 'won' else 'alive')
    copies = r.get('copies', 1) or 1
    label = {'alive': 'ALIVE', 'busted': 'BUSTED', 'won': 'WON'}.get(b, b.upper())
    legs = r['legs']
    if b == 'busted':
        big = '<div class="big dead">0%</div><div class="sub">A leg already missed. This ticket cannot pay.</div>'
    elif b == 'won':
        big = '<div class="big won">WON</div><div class="sub">Every leg hit.</div>'
    else:
        hit = r['hit']
        kind = r.get('model_kind')
        n, m = r.get('model_n', 0), r.get('model_m', 0)
        mv = r.get('model', -1)
        has_model = ('model_kind' in r) and kind not in (None, 'na', 'lost', 'won') and mv is not None and mv >= 0 and n
        if has_model:
            mslash = ' <span style="color:#6b7580;font-weight:500">/</span> <span style="color:#7fb0ff">%s</span>' % pct_small(mv)
        elif 'model_kind' in r:
            mslash = ' <span style="color:#6b7580;font-weight:500">/</span> <span style="color:#7fb0ff;font-size:24px;font-weight:700">n/a</span>'
        else:
            mslash = ''
        if hit is None or hit < 0:
            big = '<div class="big">unknown%s</div>' % mslash
        else:
            pre = ('<span class="dim"> · pregame %s</span>' % pct(r['pre'])) if r.get('pre', -1) >= 0 else ''
            if r.get('unknown'):
                big = '<div class="big">≤ %s%s</div><div class="sub warn">Upper bound: %d leg(s) unpriced and left out.</div>' % (pct(hit), mslash, r['unknown'])
            else:
                big = '<div class="big">%s%s</div>' % (pct(hit), mslash)
            if has_model and kind == 'pure':
                big += '<div class="sub">live-priced / <span style="color:#7fb0ff">model</span> <span class="dim">(%d/%d open legs modeled)</span>%s</div>' % (n, m, pre)
            elif has_model:
                extra = (', %d unpriced' % r['model_unpriced']) if r.get('model_unpriced') else ''
                big += '<div class="sub">live-priced / <span style="color:#7fb0ff">model est</span> <span class="dim">(%d/%d open legs modeled, rest live-priced%s)</span>%s</div>' % (n, m, extra, pre)
            elif 'model_kind' in r:
                big += '<div class="sub">live-priced / <span style="color:#7fb0ff">model n/a</span>%s</div>' % pre
            else:
                big += '<div class="sub">chance every leg hits (live-priced)%s</div>' % pre
    if b == 'busted':
        big += model_line(r, b)
    stat = '%d hit · %d lost · %d open%s' % (r['won'], r['lost'], r['open'], (' · %d unpriced' % r['unknown']) if r.get('unknown') else '')
    buys = '<span class="chip">%d buys counted</span>' % copies if copies > 1 else ''
    mx = (' (%gx)' % round(r['payout_x'], 1)) if r.get('payout_x', -1) and r['payout_x'] > 0 else ''
    pay = ('Pays %s%s if it hits%s' % (money(r['payout']), mx, ' (all buys)' if copies > 1 else '')) if b != 'busted' else 'Would have paid %s' % money(r['payout'])
    d = ''
    if b == 'alive' and r.get('danger'):
        items = ''.join('<li><b>%s</b> <span class="p">%s</span><br><span class="dim">%s</span></li>' % (
            E(x['leg']), ('%.0f%% now' % x['p']) if x['p'] >= 0 else '?', E(x['detail'])) for x in r['danger'])
        more = r.get('danger_total', 0) - len(r['danger'])
        d = '<details><summary>Shakiest open legs (%d)</summary><ul>%s</ul>%s</details>' % (
            r.get('danger_total', 0), items, ('<div class="dim">+%d more</div>' % more) if more > 0 else '')
    note = ('<div class="dim">%s</div>' % E(r['note'])) if r.get('note') else ''
    if b == 'busted':
        payline = payblock('Would have paid ' + money(r['payout']), mx.strip(' ()'), '', dead=True)
    else:
        payline = payblock('Pays ' + money(r['payout']), mx.strip(' ()'), 'if every leg hits' + (' · all %d buys counted' % copies if copies > 1 else ''))
    return card(b, r['name'], 'Kalshi', label, big, payline + '<div class="meta2">%d legs · stake %s %s</div>' % (legs, money(r['stake']), buys), stat, d + note)


def payblock(text, mult, sub, dead=False):
    m = ('<span class="payx">%s</span>' % E(mult)) if mult else ''
    s = ('<div class="paysub">%s</div>' % E(sub)) if sub else ''
    return '<div class="payline%s"><span class="pay">%s</span>%s</div>%s' % (' dead' if dead else '', E(text), m, s)


def card_dabble(r):
    b = r.get('bucket') or 'unknown'
    label = {'alive': 'ALIVE', 'busted': 'BUSTED', 'won': 'WON', 'lost': 'LOST', 'even': 'EVEN', 'unknown': 'LEGS UNKNOWN'}.get(b, b.upper())
    gn = r.get('group_n', 1) or 1
    if b == 'unknown' or r.get('legs_unknown'):
        big = '<div class="big dim2">n/a</div><div class="sub warn">Legs not on record, so no chance is shown.</div>'
    elif r.get('settled') or b in ('lost', 'won', 'even'):
        rp = r.get('realized')
        big = '<div class="big %s">%s</div><div class="sub">Settled · %s misses%s</div>' % (
            'won' if b == 'won' else 'dead' if b == 'lost' else '', money(rp) if rp is not None else 'settled',
            r.get('realized_misses', r.get('misses', '?')), (' · profit %s' % money_s(r.get('realized_profit'))) if r.get('realized_profit') is not None else '')
    elif b == 'busted':
        big = '<div class="big dead">%s</div><div class="sub">chance to get stake back. Still open, but it can no longer return its stake.</div>' % pct(r.get('back', 0))
        big += '<div class="sub dim">Most still reachable: %s</div>' % money(r.get('max_reach'))
    else:
        big = '<div class="big">%s</div><div class="sub">chance to get stake back or more</div>' % pct(r.get('back'))
        big += '<div class="grid3"><div><b>%s</b><span>full hit</span></div><div><b>%s</b><span>partial tier</span></div><div><b>%s</b><span>any payout*</span></div></div>' % (
            pct(r.get('full')), pct(r.get('part')), pct(r.get('any')))
        big += '<div class="sub dim">*any payout can be below the stake (Hedge partial tiers). Locked in so far: %s</div>' % money(r.get('locked'))
    tiers = ''
    if r.get('tiers') and b in ('alive', 'busted'):
        n = int(r.get('legs') or 16); mi = int(r.get('misses') or 0)
        rows = ''
        for t in sorted(r['tiers'], key=lambda t: t['k']):
            k = t['k']
            if k < mi:
                sty, tag = ' style="opacity:.35;text-decoration:line-through"', ''
            elif k == mi:
                sty, tag = ' style="background:#1f3a24;font-weight:700"', ' &#9664; now'
            else:
                sty, tag = '', ''
            rows += '<tr%s><td>%d/%d hit%s</td><td>%s</td><td>%sx</td><td>%s</td></tr>' % (sty, n - k, n, tag, money(t['usd']), ('%g' % t['x']), pct(t['p']) if k >= mi else '-')
        est = '<div class="dim warn">Partial payouts are an estimate (scaled Hedge table); the Dabble betslip is the real number.</div>' if r.get('tier_est') else ''
        tiers = '<h3>Payout by hits</h3><table><tr><th>hits</th><th>pays</th><th>x</th><th>chance</th></tr>%s</table>%s' % (rows, est)
    d = ''
    if b in ('alive', 'busted') and r.get('danger'):
        items = ''.join('<li><b>%s</b> <span class="p">%s</span><br><span class="dim">%s</span></li>' % (
            E(x['leg']), ('%.0f%% now' % x['p']) if x['p'] >= 0 else '?', E(x['detail'])) for x in r['danger'])
        d = '<details><summary>Shakiest open legs (%d)</summary><ul>%s</ul></details>' % (r.get('danger_total', 0), items)
    dup = '<span class="chip">%d entries on same legs (counted separately)</span>' % gn if gn > 1 else ''
    meta = payblock(('Top payout ' + money(r['payout'])), '', 'if every pick hits', dead=(b in ('busted', 'lost'))) + '<div class="meta2">%s picks · stake %s · %s %s</div>' % (r['legs'] if r['legs'] else '?', money(r['stake']), E(str(r.get('mode') or 'Dabble')), dup)
    stat = '%s hit · %s lost · %s open · misses %s' % (r['won'], r['lost'], r['open'], r.get('misses', '?'))
    note = ('<div class="dim">%s</div>' % E(r['note'])) if r.get('note') else ''
    return card(b, r['name'], 'Dabble', label, big, meta, stat, tiers + d + note)


def card_closed(z, kind):
    if kind == 'settled':
        lost = z.get('pnl', 0) < 0
        miss = ('Missed: ' + '; '.join(E(m) for m in z.get('missed') or [])) if z.get('missed') else ''
        return card('lost' if lost else 'won', z['name'], 'Kalshi', 'SETTLED LOST' if lost else 'SETTLED WON',
                    '<div class="big %s">%s</div><div class="sub">Settled %s</div>' % ('dead' if lost else 'won', money_s(z.get('pnl', 0)), E(z.get('settled_pt') or '')),
                    '%s legs · cost %s' % (z.get('legs', '?'), money(z.get('cost'))), E(miss), '')
    sold = z.get('status') == 'sold'
    return card('even', z['name'], 'Kalshi', 'SOLD EARLY' if sold else 'CLOSED',
                '<div class="big dim2">%s</div><div class="sub">%s</div>' % (money_s(z['pnl']) if z.get('pnl') is not None else 'n/a', E(z.get('detail') or '')),
                'cost %s%s' % (money(z.get('cost')), (' · sold for %s' % money(z['back'])) if z.get('back', -1) >= 0 else ''), 'No live chance: no open position.', '')


def money_s(v):
    return ('+' if v >= 0 else '-') + money(abs(v))


def card(b, name, plat, label, big, meta, stat, extra):
    return ('<section class="card %s"><div class="top"><span class="plat">%s</span><span class="badge %s">%s</span></div>'
            '<h2>%s</h2>%s<div class="meta">%s</div><div class="stat">%s</div>%s</section>') % (
        b, plat, b, label, E(name), big, meta, stat, extra)


CSS = """
.trk{color:#e8ecf1;font:16px/1.45 -apple-system,system-ui,Segoe UI,Roboto,sans-serif;max-width:640px;margin:auto}
.trk .msg{font-size:13px;color:#9aa5b1;min-height:18px;margin-top:4px}
.trk .banner{background:#4a2b00;border:1px solid #a86a00;color:#ffd699;border-radius:10px;padding:8px 10px;margin:8px 0;font-size:14px}
.trk .sum{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:10px 0}
.trk .sum div{background:#171c24;border-radius:10px;padding:8px;text-align:center}
.trk .sum b{display:block;font-size:18px}
.trk .sum span{font-size:11px;color:#9aa5b1}
.trk .card{background:#171c24;border-radius:14px;padding:12px 14px;margin:10px 0;border-left:5px solid #888}
.trk .card.alive{border-color:#2fb36b}
.trk .card.busted,.trk .card.lost{border-color:#e5484d;opacity:.9}
.trk .card.won{border-color:#f5c542}
.trk .card.unknown,.trk .card.even{border-color:#888}
.trk .top{display:flex;justify-content:space-between;align-items:center}
.trk .plat{font-size:12px;color:#9aa5b1;text-transform:uppercase;letter-spacing:.06em}
.trk .badge{font-size:12px;font-weight:700;padding:2px 9px;border-radius:99px;background:#333}
.trk .badge.alive{background:#12391f;color:#5ee59a}
.trk .badge.busted,.trk .badge.lost{background:#431a1c;color:#ff8a8e}
.trk .badge.won{background:#43380f;color:#ffd75e}
.trk h2{font-size:17px;margin:4px 0 2px;word-break:break-word}
.trk .big{font-size:34px;font-weight:800;line-height:1.1}
.trk .big.dead{color:#ff6b70}
.trk .big.won{color:#ffd75e}
.trk .big.dim2{color:#6b7580}
.trk .sub{font-size:13px;color:#b5beca;margin-bottom:4px}
.trk .sub.model{color:#9fc5ff}
.trk .sub.model b{color:#cfe0ff}
.trk .dim{color:#8a95a3;font-size:12.5px}
.trk .warn{color:#ffb454}
.trk .meta{font-size:14px;margin-top:6px}
.trk .payline{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 10px;margin:8px 0 0}
.trk .pay{font-size:27px;font-weight:800;line-height:1.15;color:#ffe066}
.trk .payx{font-size:19px;font-weight:700;color:#7ff0b0}
.trk .payline.dead .pay{color:#9aa5b1;font-size:20px}.trk .payline.dead .payx{color:#7d8794;font-size:16px}
.trk .paysub{font-size:13px;color:#b5beca;margin-bottom:2px}
.trk .meta2{font-size:14px;color:#9aa5b1;margin-top:6px}
.trk .stat{font-size:13px;color:#9aa5b1;margin:2px 0 6px}
.trk .chip{display:inline-block;background:#26303d;border-radius:99px;padding:1px 9px;font-size:12px;margin-left:4px}
.trk .grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin:6px 0}
.trk .grid3 div{background:#202733;border-radius:8px;padding:5px;text-align:center}
.trk .grid3 b{display:block}
.trk .grid3 span{font-size:11px;color:#9aa5b1}
.trk details{margin-top:6px}
.trk summary{color:#7fb0ff;font-size:14px}
.trk ul{padding-left:18px;margin:6px 0}
.trk li{margin:5px 0;font-size:14px}
.trk .p{color:#ffb454;font-weight:600}
.trk table{width:100%;border-collapse:collapse;font-size:13px}
.trk td,.trk th{padding:3px 4px;text-align:right}
.trk th{color:#9aa5b1;font-weight:500}
.trk td:first-child,.trk th:first-child{text-align:left}
.trk .foot{font-size:12px;color:#7d8794;margin-top:18px}
.trk h3{font-size:14px;color:#9aa5b1;margin:18px 0 0;text-transform:uppercase;letter-spacing:.06em}
.trk *{box-sizing:border-box}
.trk .upd{font-size:13px;color:#9aa5b1}
"""



def _gen(d):
    try:
        return dt.datetime.fromisoformat(d['generated_at']).timestamp()
    except Exception:
        return 0.0


def load_local():
    try:
        return json.loads(LOCAL.read_text())
    except (OSError, ValueError):
        return None


def load_remote(bust=True):
    """Newest committed copy straight from GitHub (cache-busted), so a Refresh tap can beat Streamlit Cloud's checkout."""
    try:
        url = RAW + ('?cb=%d' % int(time.time()) if bust else '')
        with urllib.request.urlopen(urllib.request.Request(url, headers={'Cache-Control': 'no-cache'}), timeout=5) as r:
            d = json.loads(r.read())
        return d if isinstance(d, dict) and 'page_slot' in d else None
    except Exception:
        return None


def load_best(remote=True):
    cands = [d for d in (load_local(), load_remote() if remote else None) if d]
    return max(cands, key=_gen) if cands else None


def render_body(d, now=None, banners=True):
    """Returns (html_body, info) where info has the stamp, age_min and flags."""
    now = now or time.time()
    ps = d.get('page_slot') or {}
    rows = ps.get('rows') or []
    try:
        gdt = dt.datetime.fromisoformat(d['generated_at']).astimezone(PT)
    except Exception:
        gdt = dt.datetime.now(PT)
    age_min = (now - gdt.timestamp()) / 60
    stamp = gdt.strftime('%b %-d, %-I:%M:%S %p PT')
    today = dt.datetime.fromtimestamp(now, PT).strftime('%Y-%m-%d')
    banner = ''
    alive = [r for r in rows if r.get('bucket') == 'alive']
    bad = [r for r in rows if r.get('bucket') in ('busted', 'lost')]
    won = [r for r in rows if r.get('bucket') == 'won']
    other = [r for r in rows if r not in alive + bad + won]
    if banners and d.get('date') != today:
        banner += '<div class="banner">Showing %s. Today (%s) is being built; this page picks it up within about 10-15 minutes.</div>' % (E(str(d.get('date'))), today)
    elif banners and age_min > STALE_MIN and (alive or other):
        banner += '<div class="banner">These numbers are %d min old; the publisher may be behind. Chances move fast in-game.</div>' % age_min
    cards = lambda rs: ''.join(card_kalshi(r) if r['platform'] == 'Kalshi' else card_dabble(r) for r in rs)
    b = '<div class="sum"><div><b>%d</b><span>alive</span></div><div><b>%d</b><span>busted / lost</span></div><div><b>%d</b><span>won</span></div></div>' % (len(alive), len(bad), len(won))
    b += '<div class="sum"><div><b>%s</b><span>Kalshi staked</span></div><div><b>%s</b><span>Dabble staked</span></div><div><b>%s</b><span>settled P/L today</span></div></div>' % (
        money(ps.get('kalshi_staked', 0)), money(ps.get('dabble_staked', 0)), money_s(ps.get('day_pnl', 0)) if ps.get('day_pnl') is not None else '?')
    if not rows:
        b += '<p class="dim">No open tickets or slips on record for today.</p>'
    if alive: b += '<h3>Alive</h3>' + cards(alive)
    if won: b += '<h3>Won</h3>' + cards(won)
    if bad: b += '<h3>Busted / lost</h3>' + cards(bad)
    if other: b += '<h3>Other</h3>' + cards(other)
    if ps.get('settled_kalshi'):
        b += '<h3>Settled today (Kalshi)</h3>' + ''.join(card_closed(z, 'settled') for z in ps['settled_kalshi'])
    if ps.get('sold_kalshi'):
        b += '<h3>Sold / closed early (Kalshi)</h3>' + ''.join(card_closed(z, 'sold') for z in ps['sold_kalshi'])
    if ps.get('dabble_entries', 0) == 0:
        b += '<p class="dim">No Dabble slips on record today.</p>'
    b += '<p class="foot">Kalshi chances are the product of live bid/ask midpoints across open legs, so they swing in-game. Estimates, not odds. A ticket with a missed leg shows 0%%. Data computed %s. Read-only page; nothing here places bets.</p>' % E(stamp)
    return '<style>' + CSS + '</style><div class="trk">' + banner + b + '</div>', dict(stamp=stamp, age_min=age_min, date=d.get('date'), n=len(rows), gdt=gdt)


def static_payload(d):
    """JSON for the GitHub Pages copy: pre-rendered cards (no time-dependent banners; the page adds those) + timestamps."""
    h, info = render_body(d, banners=False)
    ps = d.get('page_slot') or {}
    rows = ps.get('rows') or []
    return dict(html=h, stamp=info['stamp'], generated_ms=int(info['gdt'].timestamp() * 1000), date=d.get('date'),
                n_rows=len(rows), n_open=sum(1 for r in rows if r.get('bucket') in ('alive', None, 'unknown')))
