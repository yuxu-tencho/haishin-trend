#!/usr/bin/env python3
"""
記事ページを作るスクリプト

articles/src/*.md（Markdown）から articles/<名前>.html と記事一覧 articles/index.html、
ランキングページが読む articles/index.json を作ります。

Markdownファイルの先頭には、次のような「記事情報」を書きます。

---
title: 記事のタイトル
date: 2026-12-05
game: Twitch上のゲーム名（ランキングと同じ英語表記）
game_ja: 日本語のゲーム名
description: 一覧やSNSに出る短い説明
official: 公式サイトのURL
steam: SteamのURL
store: その他ストアの表示名|URL（任意）
release: 発売日
platforms: 対応機種
developer: 開発・発売
---

本文は「## 見出し」「### 小見出し」「- 箇条書き」「**太字**」「[文字](URL)」「> 引用」が使えます。
"""
import datetime as dt
import html
import json
import os
import re
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "articles", "src")
OUT = os.path.join(ROOT, "articles")
SITE = "https://yuxu-tencho.github.io/haishin-trend/"
CONTACT_URL = "https://docs.google.com/forms/d/e/1FAIpQLSe_vOPRM7Z3MKQhjbHeaYnOVQ8TlW8EKe0a-9LFFY4wdskX0Q/viewform"  # 掲載取り下げ・お問い合わせ窓口
MOSHIMO_A_ID = "5961798"  # もしもアフィリエイトのID（楽天市場のどこでもリンク用）


def rakuten_link(keyword):
    """もしも経由の楽天市場 検索結果リンク（どこでもリンクと同じ形式）"""
    target = "https://search.rakuten.co.jp/search/mall/" + urllib.parse.quote(keyword) + "/"
    return ("https://af.moshimo.com/af/c/click?a_id=" + MOSHIMO_A_ID +
            "&p_id=54&pc_id=54&pl_id=616&url=" + urllib.parse.quote(target, safe=""))


IMPRESSION = f'<img src="https://i.moshimo.com/af/i/impression?a_id={MOSHIMO_A_ID}&p_id=54&pc_id=54&pl_id=616" width="1" height="1" style="border:none;position:absolute" alt="" loading="lazy">'

FONTS = '<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Dela+Gothic+One&family=Noto+Sans+JP:wght@400;700;900&display=swap" rel="stylesheet">'

CSS = """
:root{color-scheme:light;--ink:#111;--mute:#5b5b6b;--y:#ffe14d;--pink:#ff3d7f;--line:#ececf2}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:#fff;color:var(--ink);font:17px/1.85 "Noto Sans JP",system-ui,sans-serif;overflow-x:clip}
a{color:#1f5bd8}
.dg{font-family:"Dela Gothic One","Noto Sans JP",sans-serif;font-weight:400}
.band{padding-left:max(5vw,16px,env(safe-area-inset-left,0px));padding-right:max(5vw,16px,env(safe-area-inset-right,0px))}
.hero{background:var(--y);background-image:radial-gradient(#111 1.2px,transparent 1.4px);background-size:18px 18px;border-bottom:4px solid #111;padding-block:calc(env(safe-area-inset-top,0px) + 20px) 34px;margin-top:calc(-1*env(safe-area-inset-top,0px))}
.wrap{max-width:860px;margin:0 auto}
.mast{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;font-size:14px}
.logo{background:#111;color:var(--y);padding:4px 12px;font-size:18px;transform:rotate(-2deg);display:inline-block;text-decoration:none}
.nav{display:flex;gap:8px;flex-wrap:wrap}
.pill{background:#fff;border:2px solid #111;padding:2px 12px;font-weight:700;font-size:13px;color:#111;text-decoration:none}
.pill:hover{background:#111;color:#fff}
.hbox{position:relative}
.stk{position:absolute;pointer-events:none;filter:drop-shadow(3px 3px 0 #111)}
.stk.s1{width:clamp(50px,7vw,84px);bottom:-30px;right:-14px;transform:rotate(12deg)}
.stk.s2{width:clamp(40px,5vw,64px);top:-40px;left:-26px;transform:rotate(-10deg)}
.ti{height:1.1em;width:auto;vertical-align:-.15em;margin-right:.3em}
h1{font-size:clamp(26px,4.2vw,40px);line-height:1.3;margin:22px 0 0;background:#fff;border:3px solid #111;box-shadow:6px 6px 0 #111;padding:16px 20px}
.meta{margin-top:14px;font-size:14px;font-weight:700;display:flex;gap:8px;flex-wrap:wrap}
.meta span{background:#fff;border:2px solid #111;border-radius:999px;padding:0 10px}
main{padding-block:34px 20px}
.lead{font-size:18px;font-weight:700}
h2{font-size:24px;line-height:1.4;margin:42px 0 14px;padding:4px 0 4px 14px;border-left:8px solid var(--pink)}
h3{font-size:19px;margin:28px 0 8px}
p{margin:0 0 18px}
ul{margin:0 0 18px;padding-left:1.3em}
li{margin:4px 0}
blockquote{margin:0 0 18px;padding:12px 16px;background:#f6f6f9;border-left:5px solid #111;font-size:15px}
blockquote p{margin:0}
.info{border:3px solid #111;border-radius:14px;box-shadow:5px 5px 0 #111;padding:18px 20px;margin:26px 0}
.info h2{margin:0 0 10px;border:0;padding:0;font-size:20px}
.info table{width:100%;border-collapse:collapse;font-size:15px}
.info th{text-align:left;white-space:nowrap;padding:6px 14px 6px 0;color:var(--mute);vertical-align:top;width:6em}
.info td{padding:6px 0;border-bottom:1px solid var(--line)}
.btns{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}
.btn{display:inline-block;font-weight:900;font-size:15px;border:2.5px solid #111;border-radius:999px;padding:8px 18px;color:#111;text-decoration:none;box-shadow:3px 3px 0 #111;background:#fff}
.btn.steam{background:#8be9ff}.btn.off{background:var(--y)}.btn.rk{background:#ff8ab4}
.pr{display:inline-block;font-size:12px;font-weight:700;border:2px solid #111;border-radius:6px;padding:0 8px;background:#fff;margin-top:12px}
.btn:hover{transform:translate(-1px,-1px)}
.back{margin:36px 0 0;display:flex;gap:10px;flex-wrap:wrap}
.cards{display:grid;gap:16px;padding-block:30px}
.card{display:block;border:3px solid #111;border-radius:14px;box-shadow:5px 5px 0 #111;padding:16px 18px;color:#111;text-decoration:none;background:#fff}
.card:hover{background:#fffbe0}
.card b{display:block;font-size:19px;line-height:1.45}
.card span{display:block;font-size:14px;color:var(--mute);margin-top:6px;line-height:1.6}
.card small{display:inline-block;margin-top:8px;font-size:12px;font-weight:700;border:2px solid #111;border-radius:999px;padding:0 8px}
footer{font-size:13px;color:var(--mute);border-top:3px dashed var(--line);padding:16px 0 30px;margin-top:30px}
@media(max-width:600px){body{font-size:16px}h2{font-size:21px}}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def inline(t):
    t = esc(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)

    def link(m):
        url = html.unescape(m.group(2))
        if not re.match(r"^(https?://|/|\.\.?/|#)", url):
            return m.group(1)
        ext = url.startswith("http")
        attrs = ' target="_blank" rel="noopener"' if ext else ""
        return f'<a href="{esc(url)}"{attrs}>{m.group(1)}</a>'
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, t)


def md_to_html(md):
    out, para, lst, quote = [], [], [], []

    def flush():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()
        if lst:
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in lst) + "</ul>")
            lst.clear()
        if quote:
            out.append("<blockquote><p>" + "<br>".join(inline(x) for x in quote) + "</p></blockquote>")
            quote.clear()

    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush()
        elif line.startswith("### "):
            flush(); out.append(f"<h3>{inline(line[4:])}</h3>")
        elif line.startswith("## "):
            flush(); out.append(f"<h2>{inline(line[3:])}</h2>")
        elif re.match(r"^[-*] ", line):
            if para or quote:
                flush()
            lst.append(line[2:])
        elif line.startswith(">"):
            if para or lst:
                flush()
            quote.append(line.lstrip("> ").rstrip())
        else:
            if lst or quote:
                flush()
            para.append(line.strip())
    flush()
    return "\n".join(out)


def parse(path):
    text = open(path, encoding="utf-8").read()
    meta, body = {}, text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        body = m.group(2)
    meta["slug"] = os.path.splitext(os.path.basename(path))[0]
    meta["body"] = body
    return meta


def head(title, desc, url, depth="../"):
    return f"""<!doctype html>
<html lang="ja"><head>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-984YESBJKS"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag('js',new Date());gtag('config','G-984YESBJKS');</script>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="配信トレンド速報">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{SITE}ogp.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{SITE}ogp.png">
<link rel="canonical" href="{esc(url)}">
{FONTS}
<style>{CSS}</style>
</head><body>"""


def mast(depth):
    return f"""<div class="mast"><a class="logo dg" href="{depth}">配信トレンド速報</a><nav class="nav"><a class="pill" href="{depth}">ランキング</a><a class="pill" href="{depth}streamers/">配信者</a><a class="pill" href="{depth}articles/">記事一覧</a></nav></div>"""


FOOT_T = """<footer>当サイトはアフィリエイト広告（Amazonアソシエイト、楽天アフィリエイトを含む）を掲載しています。Amazonのアソシエイトとして、当サイトは適格販売により収入を得ています。 <a href="{depth}privacy.html">プライバシーポリシー・免責事項</a><br>配信トレンド速報は、Twitchの日本語配信の視聴データをもとに個人で運営している非公式サイトです。Twitchおよび各ゲームの権利者とは関係ありません。記事内の配信データは記事作成時点のものです。</footer>"""


def render_article(a):
    rows = [("ゲーム名", a.get("game_ja") or a.get("game", "")), ("発売日", a.get("release", "")),
            ("対応機種", a.get("platforms", "")), ("開発・発売", a.get("developer", ""))]
    table = "".join(f"<tr><th>{k}</th><td>{esc(v)}</td></tr>" for k, v in rows if v)
    btns = []
    if a.get("official"):
        btns.append(f'<a class="btn off" href="{esc(a["official"])}" target="_blank" rel="noopener">公式サイト</a>')
    if a.get("steam"):
        btns.append(f'<a class="btn steam" href="{esc(a["steam"])}" target="_blank" rel="noopener">Steamで見る</a>')
    if a.get("rakuten"):
        btns.append(f'<a class="btn rk" href="{esc(rakuten_link(a["rakuten"]))}" target="_blank" rel="nofollow sponsored noopener">楽天市場で探す</a>{IMPRESSION}')
    if a.get("store") and "|" in a["store"]:
        label, url = a["store"].split("|", 1)
        btns.append(f'<a class="btn" href="{esc(url.strip())}" target="_blank" rel="noopener">{esc(label.strip())}</a>')
    info = f"""<section class="info"><h2 class="dg"><img class="ti" src="../img/controller.png" alt="">ゲーム情報</h2><table>{table}</table><div class="btns">{''.join(btns)}</div></section>"""
    body = md_to_html(a["body"])
    # 本文中の <!-- info --> の位置にゲーム情報ボックスを入れる（なければ最初の見出しの前）
    if "&lt;!-- info --&gt;" in body:
        body = body.replace("<p>&lt;!-- info --&gt;</p>", info)
    else:
        i = body.find("<h2>")
        body = body[:i] + info + body[i:] if i >= 0 else body + info
    url = f"{SITE}articles/{a['slug']}.html"
    return head(a["title"] + "｜配信トレンド速報", a.get("description", ""), url) + f"""
<div class="band hero"><div class="wrap">{mast('../')}
<div class="hbox"><h1 class="dg">{esc(a['title'])}</h1><img class="stk s1" src="../img/controller.png" alt=""><img class="stk s2" src="../img/headset.png" alt=""></div>
<div class="meta"><span>{esc(a.get('date',''))}</span><span>{esc(a.get('game_ja') or a.get('game',''))}</span></div>
{'<span class="pr">PR：この記事にはアフィリエイト広告のリンクが含まれます</span>' if a.get('rakuten') else ''}
</div></div>
<main class="band"><div class="wrap">
{body}
<div class="back"><a class="btn off" href="../">今日の配信ランキングを見る</a><a class="btn" href="./">記事一覧へ</a></div>
{FOOT_T.replace("{depth}","../")}
</div></main>
</body></html>
"""


def render_index(items):
    cards = "".join(
        f'<a class="card" href="{esc(a["slug"])}.html"><b>{esc(a["title"])}</b><span>{esc(a.get("description",""))}</span><small>{esc(a.get("date",""))}</small></a>'
        for a in items)
    return head("記事一覧｜配信トレンド速報", "配信で注目されているゲームの紹介記事一覧", f"{SITE}articles/") + f"""
<div class="band hero"><div class="wrap">{mast('../')}
<div class="hbox"><h1 class="dg">記事一覧</h1><img class="stk s1" src="../img/trophy.png" alt=""><img class="stk s2" src="../img/live.png" alt=""></div>
<div class="meta"><span>配信で注目されているゲームを紹介しています</span></div>
</div></div>
<main class="band"><div class="wrap"><div class="cards">{cards}</div>{FOOT_T.replace("{depth}","../")}</div></main>
</body></html>
"""


PRIVACY_MD = """
## 運営者
配信トレンド速報（運営：yuxu_tencho）

## アクセス解析について
当サイトでは、サイトの利用状況を把握するためにGoogleが提供するアクセス解析ツール「Googleアナリティクス」を使用しています。Googleアナリティクスは、トラフィックデータの収集のためにCookieを使用します。このデータは匿名で収集されており、個人を特定するものではありません。Cookieを無効にすることで収集を拒否できますので、お使いのブラウザの設定をご確認ください。詳しくは[Googleのポリシーと規約](https://policies.google.com/technologies/partner-sites?hl=ja)をご覧ください。

## 広告について
当サイトは、Amazon.co.jpを宣伝しリンクすることによってサイトが紹介料を獲得できる手段を提供することを目的に設定されたアフィリエイトプログラムである、Amazonアソシエイト・プログラムの参加者です。また、もしもアフィリエイトを通じて楽天市場などのアフィリエイトプログラムにも参加しています。記事やランキング内の「楽天市場で探す」などのリンクには、アフィリエイト広告のリンクが含まれます。

## データの出典について
ランキングの数値は、Twitch公式APIから取得した日本語配信のデータをもとに、当サイトが独自に集計したものです。当サイトはTwitchおよび各ゲームの権利者とは関係のない、個人が運営する非公式サイトです。

## 配信者ページについて
配信者ページの数字（平均・最大の同時視聴者数、配信した日、遊んでいたゲーム）とアイコン画像は、Twitch公式APIで誰でも見られる公開データをもとに自動で作成しています。配信者ご本人や所属事務所とは関係なく、内容について推薦や評価をするものではありません。ページ内の購入リンクはゲームの購入先の案内で、配信者ご本人がすすめているものではありません。

掲載の取り下げを希望される配信者ご本人・関係者の方は、[こちらのフォーム](CONTACT_URL)からTwitchのチャンネル名をお知らせください。確認のうえ、ページとランキングから削除します。

## 免責事項
当サイトの情報はできる限り正確なものを掲載するよう努めていますが、正確性や安全性を保証するものではありません。価格や発売日などの最新情報は、各公式サイトやストアでご確認ください。当サイトの利用によって生じた損害等について、一切の責任を負いかねます。

## 著作権について
各ゲームの名称・画像などの著作権は、それぞれの権利者に帰属します。
"""


def render_privacy():
    return head("プライバシーポリシー・免責事項｜配信トレンド速報", "配信トレンド速報のプライバシーポリシー・免責事項", f"{SITE}privacy.html", "./").replace('href="../', 'href="./').replace('src="../', 'src="./') + f"""
<div class="band hero"><div class="wrap">{mast('./')}
<div class="hbox"><h1 class="dg">プライバシーポリシー・免責事項</h1></div>
</div></div>
<main class="band"><div class="wrap">
{md_to_html(PRIVACY_MD.replace("CONTACT_URL", CONTACT_URL))}
<div class="back"><a class="btn off" href="./">ランキングへ戻る</a></div>
{FOOT_T.replace("{depth}","./")}
</div></main>
</body></html>
"""


def write_sitemap(items=None):
    """サイトマップ（記事・配信者ページ・固定ページ）を書き出す。記事ビルドと配信者ページビルドの両方から呼ぶ"""
    if items is None:
        try:
            with open(os.path.join(OUT, "index.json"), encoding="utf-8") as f:
                items = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            items = []
    urls = [(SITE, ""), (SITE + "articles/", "")]
    urls += [(SITE + "articles/" + a["slug"] + ".html", a.get("date", "")) for a in items]
    try:
        with open(os.path.join(ROOT, "streamers", "state.json"), encoding="utf-8") as f:
            st = json.load(f)
        day = st.get("date", "")
        urls.append((SITE + "streamers/", day))
        urls += [(SITE + "streamers/" + lg + ".html", day) for lg in st.get("current", [])]
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    urls.append((SITE + "privacy.html", ""))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, d in urls:
        lm = f"<lastmod>{d}</lastmod>" if d else ""
        lines.append(f"  <url><loc>{esc(u)}</loc>{lm}</url>")
    lines.append("</urlset>")
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    items = [parse(os.path.join(SRC, f)) for f in sorted(os.listdir(SRC)) if f.endswith(".md")]
    items.sort(key=lambda a: (a.get("date", ""), a["slug"]), reverse=True)
    for a in items:
        with open(os.path.join(OUT, a["slug"] + ".html"), "w", encoding="utf-8") as f:
            f.write(render_article(a))
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(render_index(items))
    idx = [{"slug": a["slug"], "title": a["title"], "game": a.get("game", ""), "date": a.get("date", "")} for a in items]
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False)
    with open(os.path.join(ROOT, "privacy.html"), "w", encoding="utf-8") as f:
        f.write(render_privacy())
    write_sitemap(items)
    print(f"{len(items)} 本の記事を書き出しました")


if __name__ == "__main__":
    main()
