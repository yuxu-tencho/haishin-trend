#!/usr/bin/env python3
"""
配信者の紹介ページを作るスクリプト（Twitchデータ更新のあとに自動で実行）

data/latest.json の配信者ランキング（上位50人）から
  streamers/<ログイン名>.html … 1人ずつの紹介ページ
  streamers/index.html       … 配信者一覧
  streamers/state.json       … いまランキングに入っている人と、最後に載った日
を書き出します。ランキングから外れたページは30日残してから削除します。
載せるのはTwitch公式APIの公開データ（数字・遊んだゲーム・アイコン）だけです。
"""
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_articles as ba  # noqa: E402

ROOT = ba.ROOT
OUT = os.path.join(ROOT, "streamers")
KEEP_DAYS = 30
LOGIN_RE = re.compile(r"^[a-z0-9_]{1,25}$")
esc = ba.esc

CSS = """
.prof{display:flex;align-items:center;gap:18px;margin-top:22px}
.av{width:clamp(76px,12vw,110px);height:clamp(76px,12vw,110px);border-radius:50%;border:4px solid #111;box-shadow:5px 5px 0 #111;background:#fff;object-fit:cover;flex:none}
.prof h1{margin:0;flex:1}
.prof h1 small{display:block;font-size:.5em;color:var(--mute);margin-top:4px;font-family:"Noto Sans JP",sans-serif;font-weight:700}
.stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:8px 0 26px}
.stat{border:3px solid #111;border-radius:14px;box-shadow:4px 4px 0 #111;padding:12px 14px;color:#111}
.stat b{display:block;font-size:clamp(22px,4vw,30px);line-height:1.2}
.stat span{font-size:13px;font-weight:700}
.chart{border:3px solid #111;border-radius:14px;box-shadow:5px 5px 0 #111;padding:12px 12px 4px;margin-bottom:10px}
.chart svg{display:block;width:100%;height:auto}
.chart text{font:700 12px "Noto Sans JP",sans-serif;fill:#5b5b6b}
.games{display:grid;gap:12px;margin-bottom:10px}
.game{border:3px solid #111;border-radius:14px;box-shadow:4px 4px 0 #111;padding:12px 16px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.game b{font-size:17px}
.game em{font-style:normal;color:var(--mute);font-size:13px;font-weight:700;margin-left:8px}
.game .btns{margin:0}
.btn.sm{font-size:13px;padding:5px 14px}
.note{font-size:13px;color:var(--mute);background:#f6f6f9;border-radius:10px;padding:12px 14px;margin-top:26px}
.out{display:none;font-weight:700;background:#fff;border:3px solid #111;border-radius:10px;padding:8px 12px;margin-top:14px;font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px;padding-block:30px}
.sc{display:flex;align-items:center;gap:12px;border:3px solid #111;border-radius:14px;box-shadow:4px 4px 0 #111;padding:12px;color:#111;text-decoration:none;background:#fff}
.sc:hover{background:#fffbe0}
.sc img{width:52px;height:52px;border-radius:50%;border:3px solid #111;object-fit:cover;flex:none;background:#eee}
.sc b{display:block;font-size:16px;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sc span{display:block;font-size:12px;color:var(--mute);font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sc i{font-style:normal;font-size:13px;font-weight:900;width:30px;flex:none;text-align:center}
.hbox .stk.s2{top:-18px;left:-16px}
@media(max-width:600px){.stats{grid-template-columns:minmax(0,1fr)}.prof{gap:12px}}
"""
STAT_BG = ["#ff8ab4", "#8be9ff", "#b6f25c"]


def people(n):
    return f"{n / 10000:.1f}万" if n >= 10000 else f"{n:,}"


def chart(values, labels):
    W, H, ml, mr, mt, mb = 640, 220, 46, 16, 14, 28
    iw, ih = W - ml - mr, H - mt - mb
    mx = max(values + [10])
    step = 10 ** max(0, len(str(int(mx / 4))) - 1)
    tick = next(m * step for m in (1, 2, 2.5, 5, 10, 20, 50) if mx / (m * step) <= 4)
    ymax = -(-mx // tick) * tick
    n = max(1, len(values) - 1)
    x = lambda i: ml + i * iw / n
    y = lambda v: mt + ih - v / ymax * ih
    s = []
    v = 0
    while v <= ymax + 1e-9:
        s.append(f'<line x1="{ml}" x2="{ml + iw}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#ececf2" stroke-width="1.5"/>'
                 f'<text x="{ml - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{people(int(v)) if v else 0}</text>')
        v += tick
    for i, lab in enumerate(labels):
        s.append(f'<text x="{x(i):.1f}" y="{H - 6}" text-anchor="middle">{esc(lab)}</text>')
    pts = " ".join(f"{x(i):.1f},{y(val):.1f}" for i, val in enumerate(values))
    s.append(f'<polyline points="{pts}" fill="none" stroke="#111" stroke-width="8" stroke-linejoin="round" stroke-linecap="round"/>'
             f'<polyline points="{pts}" fill="none" stroke="#ff3d7f" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>')
    for i, val in enumerate(values):
        if val:
            s.append(f'<circle cx="{x(i):.1f}" cy="{y(val):.1f}" r="5" fill="#ffe14d" stroke="#111" stroke-width="2.5"/>')
    return f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="配信中の平均同時視聴者数の推移">{"".join(s)}</svg>'


def avatar(p, cls):
    img = p.get("img", "")
    if img.startswith("https://"):
        return f'<img class="{cls}" src="{esc(img)}" alt="" loading="lazy" referrerpolicy="no-referrer">'
    return f'<img class="{cls}" src="../img/live.png" alt="">'


def render_page(p, rank, data, art, info):
    name, login = p.get("n") or p["login"], p["login"]
    labels = data.get("labels", [])
    updated = data.get("updated", "")
    games = p.get("g") or []
    twitch = "https://www.twitch.tv/" + login
    gnames = [g for g, _ in games if g != "（カテゴリなし）"]
    period = f"{labels[0]}〜{labels[-1]}" if len(labels) >= 2 else (labels[0] if labels else "")
    lead = (f"{name}さん（{login}）は、{period}の{len(labels)}日間のうち{p.get('days', 0)}日、"
            f"日本語でTwitch配信をしていました。最新日の配信中の平均同時視聴者数は{p.get('e', 0):,}人、"
            f"いちばん多かった同時視聴者数は{p.get('pk', 0):,}人です。")
    if gnames:
        lead += "よく遊んでいたゲームは" + "・".join(f"「{g}」" for g in gnames[:3]) + "です。"
    has_pr = False
    rows = []
    for g, c in games:
        btns = []
        if art.get(g):
            btns.append(f'<a class="btn sm off" href="../articles/{esc(art[g])}.html">紹介記事</a>')
        url = (info.get(g) or {}).get("store_url", "")
        if url.startswith("https://"):
            has_pr = True
            btns.append(f'<a class="btn sm rk" href="{esc(url)}" target="_blank" rel="nofollow sponsored noopener">楽天市場で探す</a>')
        rows.append(f'<div class="game"><div><b>{esc(g)}</b><em>{c}回確認</em></div>'
                    f'{"<div class=btns>" + "".join(btns) + "</div>" if btns else ""}</div>')
    stats = [(people(p.get("e", 0)) + "人", "平均同時視聴者（最新日）"),
             (people(p.get("pk", 0)) + "人", "最大同時視聴者"),
             (f"{p.get('days', 0)}/{len(labels)}日", "配信した日")]
    stat_html = "".join(f'<div class="stat" style="background:{STAT_BG[i]}"><b class="dg">{v}</b><span>{k}</span></div>'
                        for i, (v, k) in enumerate(stats))
    title = f"{name}（{login}）のTwitch配信データ・よく遊ぶゲーム｜配信トレンド速報"
    desc = lead[:120]
    url = f"{ba.SITE}streamers/{login}.html"
    h = ba.head(title, desc, url).replace('<meta property="og:type" content="article">', '<meta property="og:type" content="profile">')
    h = h.replace("</style>", CSS + "</style>")
    return h + f"""
<div class="band hero"><div class="wrap">{ba.mast('../')}
<div class="prof">{avatar(p, 'av')}<h1 class="dg">{esc(name)}<small>twitch.tv/{esc(login)}</small></h1></div>
<div class="meta"><span>配信者ランキング{rank}位</span><span>{esc(updated)}時点</span><span>日本語配信</span></div>
<div class="out" id="out">現在は配信者ランキングの上位50人から外れています。このページの数字は{esc(updated)}時点のものです。</div>
{'<span class="pr">PR：このページにはアフィリエイト広告のリンクが含まれます</span>' if has_pr else ''}
</div></div>
<main class="band"><div class="wrap">
<p class="lead">{esc(lead)}</p>
<div class="stats">{stat_html}</div>
<h2>配信中の平均同時視聴者数の推移</h2>
<div class="chart">{chart(p.get('v') or [0], labels)}</div>
<p style="font-size:13px;color:var(--mute)">0の日は、集計した時間帯に配信が見つからなかった日です。</p>
<h2>よく遊んでいるゲーム</h2>
<p style="font-size:14px">数時間おきの集計で、そのゲームを配信しているのを確認できた回数です。</p>
<div class="games">{''.join(rows) or '<p>まだデータがありません。</p>'}</div>
{ba.IMPRESSION if has_pr else ''}
<div class="btns" style="margin-top:22px"><a class="btn steam" href="{esc(twitch)}" target="_blank" rel="noopener">Twitchで配信を見る</a></div>
<p class="note">このページは、Twitch公式APIで公開されているデータ（日本語配信の視聴者数・配信していたゲーム・アイコン画像）をもとに、当サイトが自動で作成しています。配信者ご本人や所属事務所とは関係ありません。購入リンクはゲームの購入先の案内で、配信者ご本人がすすめているものではありません。掲載の取り下げを希望される場合は<a href="{esc(ba.CONTACT_URL)}" target="_blank" rel="noopener">こちら</a>からご連絡ください。</p>
<div class="back"><a class="btn off" href="../#streamers">配信者ランキングを見る</a><a class="btn" href="./">配信者一覧へ</a></div>
{ba.FOOT_T.replace("{depth}", "../")}
</div></main>
<script>fetch("../data/latest.json",{{cache:"no-store"}}).then(r=>r.json()).then(j=>{{if(!(j.streamers||[]).some(s=>(s.login||"").toLowerCase()=={json.dumps(login)}))document.getElementById("out").style.display="block"}}).catch(()=>{{}})</script>
</body></html>
"""


def render_index(items, data):
    cards = "".join(
        f'<a class="sc" href="{esc(p["login"])}.html"><i class="dg">{i}</i>{avatar(p, "")}<div style="min-width:0">'
        f'<b>{esc(p.get("n") or p["login"])}</b><span>平均{people(p.get("e", 0))}人・{esc("・".join(g for g, _ in (p.get("g") or [])[:2]))}</span></div></a>'
        for i, p in items)
    title = "配信者一覧（日本語Twitch 配信者ランキング）｜配信トレンド速報"
    desc = "日本語でTwitch配信をしている配信者を、配信中の平均同時視聴者数の順に紹介。よく遊んでいるゲームや視聴者数の推移が見られます。"
    h = ba.head(title, desc, f"{ba.SITE}streamers/").replace("</style>", CSS + "</style>")
    return h + f"""
<div class="band hero"><div class="wrap">{ba.mast('../')}
<div class="hbox"><h1 class="dg">配信者一覧</h1><img class="stk s1" src="../img/mic.png" alt=""><img class="stk s2" src="../img/crown.png" alt=""></div>
<div class="meta"><span>日本語Twitch・平均同時視聴者数の順</span><span>{esc(data.get('updated', ''))}時点</span></div>
</div></div>
<main class="band"><div class="wrap"><div class="grid">{cards}</div>
<p class="note">Twitch公式APIの公開データをもとに自動で作成しています。配信者ご本人や所属事務所とは関係ありません。掲載の取り下げを希望される場合は<a href="{esc(ba.CONTACT_URL)}" target="_blank" rel="noopener">こちら</a>からご連絡ください。</p>
{ba.FOOT_T.replace("{depth}", "../")}
</div></main>
</body></html>
"""


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def main():
    data = load(os.path.join(ROOT, "data", "latest.json"), None)
    if not data:
        print("data/latest.json がないので配信者ページは作りませんでした")
        return
    info = load(os.path.join(ROOT, "data", "game_info.json"), {})
    art = {}
    for a in load(os.path.join(ROOT, "articles", "index.json"), []):
        if a.get("game") and a["game"] not in art:
            art[a["game"]] = a["slug"]
    os.makedirs(OUT, exist_ok=True)
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
    state = load(os.path.join(OUT, "state.json"), {})
    seen = state.get("seen", {})

    items = []
    for i, p in enumerate(data.get("streamers", []), 1):
        login = (p.get("login") or "").lower()
        if not LOGIN_RE.match(login):
            continue
        p = {**p, "login": login}
        items.append((i, p))
        with open(os.path.join(OUT, login + ".html"), "w", encoding="utf-8") as f:
            f.write(render_page(p, i, data, art, info))
        seen[login] = today.isoformat()

    # ランキングから外れて30日たったページ・取り下げ依頼のあったページを削除
    optout = set()
    try:
        with open(os.path.join(ROOT, "data", "optout.txt"), encoding="utf-8") as f:
            optout = {l.strip().lower() for l in f if l.strip() and not l.startswith("#")}
    except FileNotFoundError:
        pass
    cutoff = (today - dt.timedelta(days=KEEP_DAYS)).isoformat()
    for fn in os.listdir(OUT):
        lg = fn[:-5]
        if fn.endswith(".html") and fn != "index.html" and (seen.get(lg, "") < cutoff or lg in optout):
            os.remove(os.path.join(OUT, fn))
            seen.pop(lg, None)

    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(render_index(items, data))
    with open(os.path.join(OUT, "state.json"), "w", encoding="utf-8") as f:
        json.dump({"date": today.isoformat(), "current": [p["login"] for _, p in items], "seen": seen},
                  f, ensure_ascii=False, indent=0)
    ba.write_sitemap()
    print(f"配信者ページを {len(items)} 人分書き出しました")


if __name__ == "__main__":
    main()
