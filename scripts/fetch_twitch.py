#!/usr/bin/env python3
"""
配信トレンド速報：Twitch のデータ取得スクリプト

1回の実行で「いま配信中のゲーム」を集計して data/history.json に積み上げ、
ページが読む data/latest.json を作り直します。
GitHub Actions から数時間おきに動かす想定です（1日の平均を出すため）。

必要な環境変数:
  TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET  … Twitch開発者コンソールで発行
  STREAM_LANGUAGE  … 集計する配信の言語（既定 ja。空にすると全言語）
  MAX_PAGES        … 取得する配信一覧のページ数（1ページ100件、既定 50）

動作確認だけしたいとき:
  python scripts/fetch_twitch.py --demo   （架空データで8日分を作る。APIキー不要）
"""
import argparse
import datetime as dt
import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request

JST = dt.timezone(dt.timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LANG = os.environ.get("STREAM_LANGUAGE", "ja")
MAX_PAGES = int(os.environ.get("MAX_PAGES", "50"))
WINDOW = 8          # グラフに出す日数
KEEP_DAYS = 35      # history に残す日数
TOP_KEEP = 300      # 過去の日について残すゲーム数
RANK_SIZE = 50      # latest.json に載せるゲーム数
STREAMER_SIZE = 50  # latest.json に載せる配信者数
STREAMER_KEEP = 500 # 過去の日について残す配信者数
MIN_VIEWERS = 50    # これ未満の平均視聴者数のゲームはランキングから外す
BASE_FLOOR = 50     # 前日比の分母の下限（2人→40人で+1900%のような誤差を防ぐ）

# ゲームではないカテゴリ（雑談など）は除外
EXCLUDE = {
    "Just Chatting", "Music", "Art", "ASMR", "Special Events", "I'm Only Sleeping",
    "Talk Shows & Podcasts", "Sports", "Pools, Hot Tubs, and Beaches",
    "Software and Game Development", "Travel & Outdoors", "Food & Drink",
    "Makers & Crafting", "Science & Technology", "Slots", "Virtual Casino",
    "Politics", "Fitness & Health", "Animals, Aquariums, and Zoos", "Always On",
    "Writing & Reading", "Beauty & Body Art", "Co-working & Studying", "IRL",
}


# ---------- Twitch API ----------
def http_json(url, headers=None, data=None):
    req = urllib.request.Request(url, headers=headers or {}, data=data)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(2 ** attempt * 2)
                continue
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                detail = ""
            hint = ""
            if "oauth2/token" in url:
                hint = "（クライアントIDかクライアントの秘密が正しくない可能性があります。GitHubのSecretsを登録し直してください）"
            raise SystemExit(f"Twitch API エラー {e.code}: {detail} {hint}")
        except urllib.error.URLError:
            time.sleep(2 ** attempt * 2)
    raise RuntimeError("Twitch API が応答しません: " + url)


def get_token(cid, secret):
    body = urllib.parse.urlencode({
        "client_id": cid, "client_secret": secret, "grant_type": "client_credentials",
    }).encode()
    return http_json("https://id.twitch.tv/oauth2/token", data=body)["access_token"]


def fetch_streams(headers):
    """視聴者の多い順に配信一覧を取得（MAX_PAGES まで）"""
    out, cursor = [], None
    for _ in range(MAX_PAGES):
        q = {"first": 100}
        if LANG:
            q["language"] = LANG
        if cursor:
            q["after"] = cursor
        r = http_json("https://api.twitch.tv/helix/streams?" + urllib.parse.urlencode(q), headers)
        out += r.get("data", [])
        cursor = r.get("pagination", {}).get("cursor")
        if not cursor or not r.get("data"):
            break
    return out


def fetch_games(headers, ids):
    """ゲーム名とパッケージ画像URLを取得"""
    res, ids = {}, list(ids)
    for i in range(0, len(ids), 100):
        q = urllib.parse.urlencode([("id", x) for x in ids[i:i + 100]])
        for g in http_json("https://api.twitch.tv/helix/games?" + q, headers).get("data", []):
            img = g.get("box_art_url", "").replace("{width}", "144").replace("{height}", "192")
            res[g["id"]] = {"name": g["name"], "img": img}
    return res


# ---------- 集計 ----------
def summarize_streamers(streams):
    """配信一覧 → 配信者ごとの視聴者数と遊んでいたゲーム"""
    out = {}
    for s in streams:
        uid = s.get("user_id") or s.get("user_login")
        if not uid:
            continue
        out[uid] = {"login": s.get("user_login", ""), "name": s.get("user_name") or s.get("user_login", ""),
                    "viewers": s.get("viewer_count", 0), "game": s.get("game_name") or "（カテゴリなし）"}
    return out


def fetch_users(headers, ids):
    """配信者のアイコン画像URLを取得"""
    res, ids = {}, list(ids)
    for i in range(0, len(ids), 100):
        q = urllib.parse.urlencode([("id", x) for x in ids[i:i + 100]])
        for u in http_json("https://api.twitch.tv/helix/users?" + q, headers).get("data", []):
            res[u["id"]] = u.get("profile_image_url", "")
    return res


def summarize(streams):
    """配信一覧 → ゲームごとの視聴者合計・配信数・配信者ごとの視聴者数"""
    games = {}
    for s in streams:
        gid, name = s.get("game_id"), s.get("game_name", "")
        if not gid or name in EXCLUDE:
            continue
        g = games.setdefault(gid, {"name": name, "viewers": 0, "streams": 0, "top": {}})
        g["viewers"] += s.get("viewer_count", 0)
        g["streams"] += 1
        u = s.get("user_name") or s.get("user_login") or "?"
        g["top"][u] = max(g["top"].get(u, 0), s.get("viewer_count", 0))
    return games


def add_snapshot(hist, day, games, streamers=None):
    d = hist["days"].setdefault(day, {"samples": 0, "games": {}})
    ds = d.setdefault("streamers", {})
    users = hist.setdefault("users", {})
    for uid, s in (streamers or {}).items():
        h = ds.setdefault(uid, {"v_sum": 0, "live": 0, "peak": 0, "games": {}})
        h["v_sum"] += s["viewers"]
        h["live"] += 1
        h["peak"] = max(h["peak"], s["viewers"])
        h["games"][s["game"]] = h["games"].get(s["game"], 0) + 1
        u = users.setdefault(uid, {})
        u["login"], u["name"] = s["login"], s["name"]
    d["samples"] += 1
    for gid, g in games.items():
        h = d["games"].setdefault(gid, {"v_sum": 0, "s_sum": 0, "top": {}})
        h["v_sum"] += g["viewers"]
        h["s_sum"] += g["streams"]
        for u, v in g["top"].items():
            h["top"][u] = max(h["top"].get(u, 0), v)
        h["top"] = dict(sorted(h["top"].items(), key=lambda kv: -kv[1])[:5])
        meta = hist["games"].setdefault(gid, {})
        meta["name"] = g["name"]


def prune(hist, today):
    cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=KEEP_DAYS)).isoformat()
    for day in list(hist["days"]):
        if day < cutoff:
            del hist["days"][day]
        elif day != today:
            gs = hist["days"][day]["games"]
            keep = sorted(gs, key=lambda k: -gs[k]["v_sum"])[:TOP_KEEP]
            hist["days"][day]["games"] = {k: gs[k] for k in keep}
            ss = hist["days"][day].get("streamers", {})
            keep = sorted(ss, key=lambda k: -ss[k]["v_sum"] / max(ss[k]["live"], 1))[:STREAMER_KEEP]
            hist["days"][day]["streamers"] = {k: ss[k] for k in keep}
    live = {u for d in hist["days"].values() for u in d.get("streamers", {})}
    hist["users"] = {k: v for k, v in hist.get("users", {}).items() if k in live}


def fmt_people(n):
    return f"{n / 10000:.1f}万人" if n >= 10000 else f"{n:,}人"


def load_optout():
    """掲載をやめてほしいと連絡があった配信者（data/optout.txt に1行1つ、Twitchのログイン名）"""
    try:
        with open(os.path.join(ROOT, "data", "optout.txt"), encoding="utf-8") as f:
            return {l.strip().lower() for l in f if l.strip() and not l.startswith("#")}
    except FileNotFoundError:
        return set()


def build_latest(hist, info, now):
    today = now.strftime("%Y-%m-%d")
    optout = load_optout()
    days = sorted(hist["days"])
    done = [d for d in days if d < today]
    window = (done if len(done) >= 2 else days)[-WINDOW:]
    if not window:
        return None

    def avg(day, gid, key):
        d = hist["days"][day]
        g = d["games"].get(gid)
        return round(g[key] / d["samples"]) if g and d["samples"] else 0

    last = window[-1]
    # 表示名 → ログイン名（ゲーム詳細の配信者ボタン用）
    name2login = {}
    for u in hist.get("users", {}).values():
        if u.get("name") and u.get("login"):
            name2login[u["name"]] = u["login"]
            name2login.setdefault(u["login"], u["login"])
    cands =sorted(hist["days"][last]["games"], key=lambda k: -hist["days"][last]["games"][k]["v_sum"])
    rows = []
    for gid in cands[:RANK_SIZE * 2]:
        v = [avg(d, gid, "v_sum") for d in window]
        e = v[-1]
        b = v[-2] if len(v) >= 2 else None  # 前日の平均視聴者数
        if e < MIN_VIEWERS:
            continue
        meta = hist["games"].get(gid, {})
        name = meta.get("name", "")
        extra = info.get(name, {})
        top = hist["days"][last]["games"][gid]["top"]
        row = {
            "id": gid, "n": name, "img": meta.get("img", ""),
            "v": v, "b": b or 0, "e": e,
            "ch": None if not b else round((e - b) / max(b, BASE_FLOOR), 4),  # 前日比
            "st": avg(last, gid, "s_sum"),
            "s": [[u, fmt_people(x), name2login.get(u, "")] for u, x in sorted(top.items(), key=lambda kv: -kv[1])
                  if name2login.get(u, u).lower() not in optout][:3],
            "g": extra.get("genre", ""), "pl": extra.get("platforms", ""), "p": extra.get("price", ""),
            "t": "indie" if extra.get("indie") else ("big" if extra.get("indie") is False else ""),
            "d": extra.get("desc", ""), "url": extra.get("store_url", ""),
            "days": None,
        }
        if extra.get("release"):
            try:
                row["days"] = (now.date() - dt.date.fromisoformat(extra["release"])).days
            except ValueError:
                pass
        rows.append(row)
    rows = rows[:RANK_SIZE]

    # 配信者ランキング（最終日の「配信中の平均同接」順）
    sl = hist["days"][last].get("streamers", {})
    users = hist.get("users", {})
    srows = []
    ok = [k for k in sl if users.get(k, {}).get("login", "").lower() not in optout]
    for uid in sorted(ok, key=lambda k: -sl[k]["v_sum"] / max(sl[k]["live"], 1))[:STREAMER_SIZE]:
        v, gc, ndays = [], {}, 0
        for d in window:
            x = hist["days"][d].get("streamers", {}).get(uid)
            v.append(round(x["v_sum"] / x["live"]) if x and x["live"] else 0)
            if x:
                ndays += 1
                for g, c in x["games"].items():
                    gc[g] = gc.get(g, 0) + c
        u = users.get(uid, {})
        srows.append({
            "id": uid, "n": u.get("name", ""), "login": u.get("login", ""), "img": u.get("img", ""),
            "v": v, "e": v[-1], "pk": sl[uid]["peak"], "days": ndays,
            "g": sorted(gc.items(), key=lambda kv: -kv[1])[:3],
        })
    labels = [f"{int(d[5:7])}/{int(d[8:10])}" for d in window]
    return {"updated": now.strftime("%Y-%m-%d %H:%M"), "language": LANG, "labels": labels, "games": rows, "streamers": srows}


# ---------- 入出力 ----------
def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def demo_streams(day_index, rnd):
    """--demo 用の架空の配信一覧（day_index: 0=7日前 … 7=今日）"""
    games = [("1", "灯台守のいない島", 900, 5000), ("2", "スライムキッチン", 600, 2400),
             ("3", "最終電車サバイバル", 0, 1100), ("4", "エターナル・クラウン", 12000, 13000),
             ("5", "ギャラクシー・フロント", 9600, 8800), ("6", "カエル裁判", 500, 1500),
             ("509658", "Just Chatting", 20000, 21000)]
    out = []
    for gid, name, b, e in games:
        total = int((b + (e - b) * day_index / 7) * rnd.uniform(.85, 1.15))
        n = max(1, total // 120)
        for k in range(n):
            out.append({"game_id": gid, "game_name": name, "user_name": f"配信者{gid}-{k}",
                        "user_id": f"u{gid}-{k}", "user_login": f"streamer{gid}{k}",
                        "viewer_count": int(total / n * rnd.uniform(.5, 1.5))})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="架空データで8日分を作る（APIキー不要）")
    ap.add_argument("--data", default=os.path.join(ROOT, "data"), help="data フォルダの場所")
    a = ap.parse_args()

    hist_path = os.path.join(a.data, "history.json")
    info = load(os.path.join(a.data, "game_info.json"), {})
    now = dt.datetime.now(JST)

    if a.demo:
        hist = {"days": {}, "games": {}}
        rnd = random.Random(1)
        for i in range(8):
            day = (now.date() - dt.timedelta(days=7 - i)).isoformat()
            for _ in range(4):
                st = demo_streams(i, rnd)
                add_snapshot(hist, day, summarize(st), summarize_streamers(st))
        now = now + dt.timedelta(days=1)  # 今日の分も「完了した日」として扱う
    else:
        cid, secret = os.environ.get("TWITCH_CLIENT_ID"), os.environ.get("TWITCH_CLIENT_SECRET")
        if not cid or not secret:
            raise SystemExit("TWITCH_CLIENT_ID と TWITCH_CLIENT_SECRET を設定してください")
        headers = {"Client-Id": cid, "Authorization": "Bearer " + get_token(cid, secret)}
        hist = load(hist_path, {"days": {}, "games": {}})
        streams = fetch_streams(headers)
        games = summarize(streams)
        today = now.strftime("%Y-%m-%d")
        add_snapshot(hist, today, games, summarize_streamers(streams))
        missing = [g for g in games if not hist["games"].get(g, {}).get("img")]
        for gid, meta in fetch_games(headers, missing).items():
            hist["games"].setdefault(gid, {}).update(meta)
        prune(hist, today)
        sd = hist["days"][today]["streamers"]
        top = sorted(sd, key=lambda k: -sd[k]["v_sum"] / max(sd[k]["live"], 1))[:STREAMER_SIZE]
        need = [u for u in top if not hist["users"].get(u, {}).get("img")]
        for uid, img in fetch_users(headers, need).items():
            hist["users"].setdefault(uid, {})["img"] = img
        print(f"{len(games)} タイトルを集計しました（{today}・{hist['days'][today]['samples']} 回目）")

    latest = build_latest(hist, info, now)
    save(hist_path, hist)
    if latest:
        save(os.path.join(a.data, "latest.json"), latest)
        print(f"latest.json を更新：{len(latest['games'])} タイトル、{latest['labels'][0]}〜{latest['labels'][-1]}")


if __name__ == "__main__":
    main()
