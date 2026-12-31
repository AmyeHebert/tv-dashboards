#!/usr/bin/env python3
"""Build Tyler's one-page "work ahead" TV board for each BU (replaces the golf sales pages).

What each month shows (January to June):
  Green  = work already sold, from Procore (backlog placed in the month it is scheduled).
  Blue   = open Pipedrive bids, value x the win rate for the deal's stage, spread day by day
           between the deal's Estimated Start Date and Estimated End Date.
  Dashed = what is still to find: monthly goal - green - blue (never below zero).

Live since 12/31/2026: each BU's TV address (e.g. TF/tv.html) shows only this board.
Sold figures come from data/procore_sold.json (BU-by-month totals only, never project
detail, because this repo is public) until the nightly Procore job is wired in.

Live:    PIPEDRIVE_API_TOKEN=... python scripts/work_ahead.py --live --publish --sold data/procore_sold.json
Preview: python scripts/work_ahead.py --deals DIR --sold sold.json --out preview/
"""
import argparse, collections, datetime as dt, html, json, os, sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Pipedrive custom field keys
DEPT = '0b130cea2bf6aa8cbcafd336242b1284833a1ba3'   # Procore Department
EST_START = 'be741567f1365bd706e8babaf254abcab0ca2803'
EST_END = '1ede829ce39ab39ca315370ca29c38eecd95bbee'

# Win rate applied to open deals, by Pipedrive stage id.
# 97 Estimating and 98 Proposal Sent reproduce Tyler's 12/31 boards (fit: 7.1% and 15.1%).
# Everything else counts as 0 until Tyler confirms otherwise.
# Sold (green), decided 12/31/2026 with Tyler:
#   projects starting in 2027 -> full Procore prime contract value incl. approved change orders,
#                                spread daily from Start Date to Projected Finish;
#   projects already underway -> unbilled balance only, spread daily from Jan 1 to Projected Finish.
# Only active Procore projects count (a project must be active to sync with Sage and bill).
SOLD_BASIS = 'full_contract_new_unbilled_in_progress'

STAGE_WIN_RATE = {94: 0.0, 95: 0.0, 96: 0.0, 97: 0.071, 103: 0.0, 104: 0.0, 98: 0.151, 99: 0.0}

BOARDS = [
    dict(folder='PUP', code='B10', dept=359, name='Process & Utility Piping', short='PUP', half_year_goal=4675000),
    dict(folder='PEI', code='B20', dept=360, name='Process Equipment & Install', short='PEI', half_year_goal=4675000),
    dict(folder='TF', code='B30', dept=357, name='Thermal Fluid', short='TF', half_year_goal=4675000),
    dict(folder='HVAC', code='B40', dept=358, name='HVAC', short='HVAC', half_year_goal=4675000),
]

MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
LONG_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
               'October', 'November', 'December']


def months_window(year, start_month=1, count=6):
    return [(year, m) for m in range(start_month, start_month + count)]


def spread(value, start, end):
    """Split value evenly over each day from start to end (inclusive); return {(y, m): amount}."""
    s = dt.date.fromisoformat(start)
    e = dt.date.fromisoformat(end) if end else s
    if e < s:
        e = s
    days = (e - s).days + 1
    out = collections.Counter()
    d = s
    while d <= e:
        out[(d.year, d.month)] += value / days
        d += dt.timedelta(days=1)
    return out


def open_bids_by_month(deals, dept, months):
    """Blue bars. Returns (amount per month, list of open deals with no Estimated Start Date)."""
    tot = collections.Counter()
    undated = []
    for x in deals:
        c = x.get('custom_fields') or {}
        if c.get(DEPT) != dept:
            continue
        rate = STAGE_WIN_RATE.get(x['stage_id'], 0.0)
        if not rate:
            continue
        if not c.get(EST_START):
            undated.append(x)
            continue
        for k, a in spread((x['value'] or 0) * rate, c[EST_START], c.get(EST_END)).items():
            tot[k] += a
    return [tot[m] for m in months], undated


def load_sold(path, folder):
    """Green bars: {'months': [6 amounts], 'undated': amount}. Procore loader goes here."""
    d = json.load(open(path))
    return d['boards'][folder]['months'], d['boards'][folder].get('undated', 0), d.get('as_of', '')


# ------------------------------------------------------------------ render
e = html.escape
def money(v): return f'${round(v):,.0f}'


def render(b, sold, sold_undated, blue, months, as_of, title_month, style='tyler', sold_as_of=''):
    need = b['half_year_goal']
    goal = need / len(months)
    FIND_WORD = 'NEED TO SELL' if style == 'sketch' else 'TO FIND'
    sold_total = sum(sold)
    still = max(need - sold_total, 0)
    blue_total = sum(blue)
    find_total = max(still - blue_total, 0)
    pct = round(100 * sold_total / need) if need else 0
    first, last = LONG_MONTHS[months[0][1] - 1].upper(), LONG_MONTHS[months[-1][1] - 1].upper()

    # chart geometry (px on a 1920x1080 stage)
    left, right, top, base, gap = 60, 1860, 422, 927, 24
    n = len(months)
    cw = (right - left - gap * (n - 1)) / n
    # If a month is already over goal, shrink the scale so it fits and draw the goal line lower.
    cap = max([goal] + [sold[i] + blue[i] for i in range(n)])
    scale = (base - top) / cap
    goal_y = base - goal * scale
    cols = []
    for i, (y, m) in enumerate(months):
        x = left + i * (cw + gap)
        w = cw
        s, bl = sold[i], blue[i]
        find = max(goal - s - bl, 0)
        hs, hb = s * scale, bl * scale
        parts = []
        ytop = base
        if s > 0:
            ytop -= hs
            lbl = ''
            if hs >= 26:
                fs = 52 if hs >= 120 else 34 if hs >= 60 else 28 if hs >= 40 else 22
                lbl = f'<span style="font-size:{fs}px">{money(s)}</span>'
            parts.append(f'<div class="blk g" style="left:{x}px;top:{ytop}px;width:{w}px;height:{max(hs, 3)}px">{lbl}</div>')
        if bl > 0:
            ytop -= hb
            lbl = ''
            if hb >= 26:
                fs = 52 if hb >= 120 else 34 if hb >= 60 else 28 if hb >= 40 else 22
                lbl = f'<span style="font-size:{fs}px">{money(bl)}</span>'
            parts.append(f'<div class="blk b" style="left:{x}px;top:{ytop}px;width:{w}px;height:{max(hb, 3)}px">{lbl}</div>')
        if find > 0:
            hf = find * scale
            fy = ytop - hf
            if hf >= 110:
                inner = f'<em>{FIND_WORD}</em><strong>{money(find)}</strong>'
            elif hf >= 34:
                inner = f'<em class="one">{FIND_WORD} {money(find)}</em>'
            else:
                inner = ''
            parts.append(f'<div class="find" style="left:{x}px;top:{fy + 4}px;width:{w}px;height:{max(hf - 10, 4)}px">{inner}</div>')
        parts.append(f'<div class="mon" style="left:{x}px;width:{w}px">{MONTH_NAMES[m - 1]}</div>')
        cols.append(''.join(parts))

    sketch_css = '' if style != 'sketch' else (
        '.blk.b{background:repeating-linear-gradient(135deg,#2366d1 0 14px,#163f82 14px 28px)}'
        '.find{border:3px solid #ff5a5a;background:#3a1414;color:#ff7a7a}'
        '.box{border-color:#ff5a5a;background:#2a1212}.box .v,.box .r .go{color:#ff7a7a}'
        '.leg .hb{background:repeating-linear-gradient(135deg,#2366d1 0 5px,#163f82 5px 10px)}'
        '.leg .rd{background:#3a1414;border:3px solid #ff5a5a}')
    note = f'{money(sold_undated)} more is sold, dates need fixing' if sold_undated > 0 else ''
    head = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'work_ahead_fonts.css')).read() \
        if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'work_ahead_fonts.css')) else ''
    return f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"><meta http-equiv="Pragma" content="no-cache"><meta http-equiv="Expires" content="0">
<title>{e(b['name'])}: work ahead</title>
<style>{head}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{background:#0a0a0a;overflow:hidden}}
#stage{{position:absolute;left:0;top:0;width:1920px;height:1080px;transform-origin:0 0;background:#0a0a0a;color:#fff;
font-family:Inter,'Inter Display',system-ui,sans-serif;font-variant-numeric:tabular-nums}}
.code{{position:absolute;left:40px;top:30px;font-size:22px;letter-spacing:.3em;color:#9a9a9a;font-weight:600}}
.title{{position:absolute;left:38px;top:52px;font-size:64px;font-weight:800;letter-spacing:-.01em}}
.asof{{position:absolute;right:40px;top:44px;text-align:right}}
.asof b{{display:block;font-size:36px;font-weight:700}}
.asof span{{font-size:22px;color:#a8a8a8}}
.box{{position:absolute;left:40px;top:150px;width:1840px;height:178px;border:4px solid #f5b52e;border-radius:14px;background:#2c2210}}
.box .k{{position:absolute;left:36px;top:26px;font-size:26px;letter-spacing:.12em;font-weight:600;color:#e8e8e8}}
.box .v{{position:absolute;left:34px;top:56px;font-size:92px;font-weight:800;color:#f5b52e;letter-spacing:-.01em}}
.box .r{{position:absolute;right:36px;top:24px;text-align:right;font-size:34px;line-height:43px;color:#fff}}
.box .r .bl{{color:#3d8df5;font-weight:700}} .box .r .go{{color:#f5b52e;font-weight:700}}
.goal{{position:absolute;left:40px;top:372px;font-size:28px;font-weight:800}}
.gline{{position:absolute;left:40px;top:412px;width:1840px;height:3px;background:#fff}}
.gmark{{position:absolute;left:40px;width:1840px;border-top:3px dashed #fff;z-index:1}}
.base{{position:absolute;left:40px;top:927px;width:1840px;height:2px;background:#555}}
.blk{{position:absolute;z-index:2;border-radius:6px 6px 0 0;display:flex;align-items:center;justify-content:center;font-weight:800;color:#fff}}
.blk.g{{background:#21a03c}} .blk.b{{background:#2366d1;border-radius:6px}}
.find{{position:absolute;z-index:2;border:3px dashed #f5b52e;border-radius:6px;background:#2c2210;display:flex;flex-direction:column;
align-items:center;justify-content:center;color:#f5b52e;text-align:center}}
.find em{{font-style:normal;font-size:24px;font-weight:800;letter-spacing:.04em}}
.find em.one{{font-size:22px}}
.find strong{{font-size:44px;font-weight:800;margin-top:2px}}
.mon{{position:absolute;top:940px;text-align:center;font-size:40px;font-weight:700}}
.note{{position:absolute;left:40px;top:1028px;font-size:26px;color:#a8a8a8}}
.leg{{position:absolute;right:40px;top:1028px;font-size:26px;color:#e8e8e8;display:flex;gap:30px;align-items:center}}
.leg i{{display:inline-block;width:24px;height:24px;border-radius:4px;margin-right:12px;vertical-align:-4px}}
{sketch_css}</style></head><body><div id="stage">
<div class="code">{b['code']}</div>
<div class="title">{e(b['name'])}: work ahead</div>
<div class="asof"><b>{title_month}</b><span>Bids as of {as_of}{f'<br>Sold as of {sold_as_of}' if sold_as_of else ''}</span></div>
<div class="box"><div class="k">STILL TO SELL, {first} TO {last}</div><div class="v">{money(still)}</div>
<div class="r"><b>{pct}% sold</b> of the {money(need)} we need<br><span class="bl">{money(blue_total)}</span> likely from open bids<br><span class="go">{money(find_total)}</span> {'we still need to sell' if style == 'sketch' else 'we have to go find'}</div></div>
<div class="goal">GOAL {money(goal)} A MONTH{'' if cap == goal else ' (DASHED LINE)'}</div><div class="gline"></div>
{''.join(cols)}
{'' if cap == goal else f'<div class="gmark" style="top:{goal_y - 1}px"></div>'}
<div class="base"></div>
<div class="note">{e(note)}</div>
<div class="leg"><span><i style="background:#21a03c"></i>Sold</span><span><i class="hb"{'' if style == 'sketch' else ' style="background:#2366d1"'}></i>Open bids, at our win rate</span><span><i class="rd"{'' if style == 'sketch' else ' style="border:3px dashed #f5b52e"'}></i>{'Need to sell' if style == 'sketch' else 'To find'}</span></div>
</div>
<script>function fit(){{const s=Math.min(innerWidth/1920,innerHeight/1080),st=document.getElementById('stage');
st.style.transform=`scale(${{s}})`;st.style.left=((innerWidth-1920*s)/2)+'px';st.style.top=((innerHeight-1080*s)/2)+'px'}}
addEventListener('resize',fit);fit();
// Reload every 30 minutes, but only if the site is reachable, so an internet drop never strands the TV on an error page.
function refresh(){{fetch(location.href,{{cache:'no-store'}}).then(r=>{{if(r.ok)location.replace(location.pathname+'?t='+Date.now());else setTimeout(refresh,60000)}}).catch(()=>setTimeout(refresh,60000))}}
setTimeout(refresh,1800000);</script></body></html>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--deals', help='folder holding open.json (preview mode)')
    ap.add_argument('--live', action='store_true', help='pull open deals from Pipedrive')
    ap.add_argument('--publish', action='store_true', help='write each board to <BU>/tv.html')
    ap.add_argument('--sold', required=True)
    ap.add_argument('--out', default='preview')
    ap.add_argument('--year', type=int, default=2027)
    ap.add_argument('--as-of', default=None)
    ap.add_argument('--style', default='tyler', choices=['tyler', 'sketch'])
    args = ap.parse_args()
    if args.live:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from build_boards import fetch
        token = os.environ.get('PIPEDRIVE_API_TOKEN')
        if not token: raise SystemExit('PIPEDRIVE_API_TOKEN is not set')
        deals = fetch(token, 'open', [DEPT, EST_START, EST_END])
    else:
        deals = json.load(open(os.path.join(args.deals, 'open.json')))['data']
    now = dt.datetime.now(ZoneInfo('America/Chicago'))
    as_of = args.as_of or now.strftime('%B %-d, %Y, %-I:%M %p')
    months = months_window(args.year)
    if not args.publish: os.makedirs(args.out, exist_ok=True)
    for b in BOARDS:
        if not b['half_year_goal']:
            print(f"{b['folder']}: skipped, half-year goal not set")
            continue
        try:
            sold, und, sold_as_of = load_sold(args.sold, b['folder'])
        except KeyError:
            print(f"{b['folder']}: skipped, no sold figures")
            continue
        blue, undated = open_bids_by_month(deals, b['dept'], months)
        page = render(b, sold, und, blue, months, as_of, f'{LONG_MONTHS[months[0][1]-1]} {args.year}', args.style, sold_as_of)
        dest = os.path.join(ROOT, b['folder'], 'tv.html') if args.publish else \
            os.path.join(args.out, f"{b['folder']}_work_ahead{'_sketch' if args.style == 'sketch' else ''}.html")
        open(dest, 'w', encoding='utf-8').write(page)
        print(json.dumps(dict(board=b['folder'], sold=[round(v) for v in sold], blue=[round(v) for v in blue],
                              open_deals_without_start_date=[x['id'] for x in undated])))


if __name__ == '__main__':
    main()
