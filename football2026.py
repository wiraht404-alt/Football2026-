"""
Foot Life 2026 - Rubika bot (@Post_SuperBot)
نصب:   pip install flask requests
اجرا:  export BOT_TOKEN=...  ;  python footlife_bot.py
وبهوک: python footlife_bot.py set_webhook https://your-domain.com
"""
import os, sys, sqlite3, requests
from flask import Flask, request

TOKEN = os.environ["BOT_TOKEN"]          # هاردکد نشود
API = f"https://botapi.rubika.ir/v3/{TOKEN}"
DB = os.environ.get("DB_PATH", "footlife.db")
ADMIN = "@mehrad1300fr"
MIN_SQUAD, MIN_LEAGUE = 8, 5
PRIZE = {"win": 15, "draw": 10, "loss": 5}

app = Flask(__name__)

# ---------------------------------------------------------------- DB
def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(user_id TEXT PRIMARY KEY, name TEXT, username TEXT, team_code TEXT);
    CREATE TABLE IF NOT EXISTS leagues(id INTEGER PRIMARY KEY, name TEXT UNIQUE);
    CREATE TABLE IF NOT EXISTS teams(code TEXT PRIMARY KEY, name TEXT, league TEXT,
        reserved INTEGER DEFAULT 0, budget INTEGER, is_vip INTEGER DEFAULT 0,
        level INTEGER DEFAULT 1, points INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS players(id INTEGER PRIMARY KEY, name TEXT, position TEXT,
        rating INTEGER, market_value INTEGER, team_code TEXT);
    CREATE TABLE IF NOT EXISTS transfers(id INTEGER PRIMARY KEY, player_id INTEGER,
        from_team TEXT, to_team TEXT, price INTEGER, date TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS reservations(user_id TEXT, team_code TEXT, status TEXT,
        date TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    if not c.execute("SELECT 1 FROM teams").fetchone():
        seed = [
         ("بوندسلیگا","GER",[("بایرن مونیخ",1),("دورتموند",1),("بایرلورکوزن",0),("لایپزیگ",0),("فرانکفورت",0)]),
         ("عربستان","KSA",[("الهلال",1),("النصر",1),("الاتحاد",1),("الاهلی",1),("القادسیه",1)]),
         ("لالیگا","ESP",[("رئال مادرید",1),("بارسلونا",1),("اتلتیکو",1),("اتلتیک بیلبائو",1),("ویارئال",1)]),
         ("انگلیس","ENG",[("منچسترسیتی",1),("لیورپول",1),("آرسنال",1),("منچستریونایتد",1),("چلسی",1)]),
         ("سری‌آ","ITA",[("اینتر",1),("یوونتوس",1),("میلان",1),("ناپولی",1),("آتالانتا",0)]),
         ("ایران","IRN",[("تراکتور",1),("استقلال",1),("سپاهان",1),("پرسپولیس",1)]),
         ("فرانسه","FRA",[("پاریس سن ژرمن",1),("موناکو",0),("اف‌سی پاریس",0),("مارسی",0),("نیوکاسل",1)]),
        ]
        vip = {"بایرن مونیخ","رئال مادرید","بارسلونا","منچسترسیتی","لیورپول","پاریس سن ژرمن","الهلال"}
        for league, pre, ts in seed:
            c.execute("INSERT OR IGNORE INTO leagues(name) VALUES(?)", (league,))
            for i, (n, r) in enumerate(ts, 1):
                v = 1 if n in vip else 0
                c.execute("INSERT INTO teams(code,name,league,reserved,budget,is_vip) VALUES(?,?,?,?,?,?)",
                          (f"{pre}-{i:02d}", n, league, r, 3_000_000 if v else 1_000_000, v))
        for n, pos, rt, mv in [("بازیکن نمونه ۱","FW",80,200000),("بازیکن نمونه ۲","MF",78,150000),
                               ("بازیکن نمونه ۳","DF",76,120000),("بازیکن نمونه ۴","GK",75,100000)]:
            c.execute("INSERT INTO players(name,position,rating,market_value) VALUES(?,?,?,?)", (n,pos,rt,mv))
    c.commit(); c.close()

# ---------------------------------------------------------------- Rubika API
def call(method, **payload):
    try:
        return requests.post(f"{API}/{method}", json=payload, timeout=15).json()
    except Exception as e:
        print("API error", method, e)

def keypad(rows):
    return {"rows": [{"buttons": [{"id": i, "type": "Simple", "button_text": t} for i, t in r]} for r in rows]}

def send(chat, text, rows=None):
    p = {"chat_id": chat, "text": text}
    if rows: p["inline_keypad"] = keypad(rows)
    call("sendMessage", **p)

# ---------------------------------------------------------------- Views
MENU = [[("squad","⚽ چینش بازیکن‌ها"),("transfers","🔄 نقل و انتقالات")],
        [("upgrade","⬆️ ارتقای باشگاه"),("info","📋 اطلاعات باشگاه")],
        [("vip","⭐ VIP Market"),("table","📊 جدول لیگ")],
        [("league","🏆 لیگ"),("builder","🛠 سازنده ربات")],
        [("leave","🔙 خروج از باشگاه")]]

def show_menu(chat, text="🏠 منوی اصلی"):
    send(chat, text, MENU)

def show_teams(chat):
    c = db(); lines, rows = [], []
    for lg in c.execute("SELECT name FROM leagues"):
        lines.append(f"\n🏆 {lg['name']}")
        for t in c.execute("SELECT * FROM teams WHERE league=?", (lg["name"],)):
            lines.append(f"{'✅' if t['reserved'] else '❌'} {t['name']} ({t['code']})")
            if not t["reserved"]:
                rows.append([(f"pick:{t['code']}", f"❌ {t['name']} · {t['code']}")])
    c.close()
    send(chat, "⚽ انتخاب تیم\n✅ رزرو شده | ❌ آزاد\nکد تیم را بفرستید یا دکمه بزنید:\n" + "\n".join(lines), rows or None)

def my_team(c, uid):
    u = c.execute("SELECT team_code FROM users WHERE user_id=?", (uid,)).fetchone()
    return c.execute("SELECT * FROM teams WHERE code=?", (u["team_code"],)).fetchone() if u and u["team_code"] else None

def pick_team(chat, uid, code):
    c = db()
    if my_team(c, uid):
        send(chat, "⛔ شما تیم دارید. اول از باشگاه خارج شوید."); c.close(); return
    t = c.execute("SELECT * FROM teams WHERE code=?", (code.upper(),)).fetchone()
    if not t:
        send(chat, "❓ کد تیم نامعتبر است."); c.close(); return
    cur = c.execute("UPDATE teams SET reserved=1 WHERE code=? AND reserved=0", (t["code"],))
    if cur.rowcount == 0:
        send(chat, "✅ این تیم قبلاً رزرو شده است."); c.close(); return
    c.execute("UPDATE users SET team_code=? WHERE user_id=?", (t["code"], uid))
    c.execute("INSERT INTO reservations(user_id,team_code,status) VALUES(?,?,'active')", (uid, t["code"]))
    c.commit(); c.close()
    show_menu(chat, f"🎉 تیم {t['name']} به نام شما ثبت شد!\n(ثبت نهایی با مدیر {ADMIN} هماهنگ می‌شود)")

def squad_of(c, code):
    return c.execute("SELECT * FROM players WHERE team_code=? ORDER BY rating DESC", (code,)).fetchall()

def handle_action(chat, uid, a):
    c = db(); t = my_team(c, uid)
    if not t:
        c.close(); show_teams(chat); return
    if a == "squad":
        s = squad_of(c, t["code"])
        txt = "\n".join(f"{p['position']} | {p['name']} | ⭐{p['rating']}" for p in s) or "بازیکنی ندارید."
        send(chat, f"⚽ ترکیب {t['name']} ({len(s)}/{MIN_SQUAD} حداقل)\n{txt}", [[("menu","🏠 منو")]])
    elif a == "transfers":
        fa = c.execute("SELECT * FROM players WHERE team_code IS NULL ORDER BY rating DESC LIMIT 10").fetchall()
        rows = [[(f"buy:{p['id']}", f"{p['name']} {p['position']} ⭐{p['rating']} · {p['market_value']:,}$")] for p in fa]
        send(chat, f"🔄 بازیکنان آزاد\n💰 بودجه: {t['budget']:,}$" if fa else "بازیکن آزادی نیست.", rows + [[("menu","🏠 منو")]])
    elif a == "upgrade":
        cost = t["level"] * 500_000
        send(chat, f"⬆️ سطح {t['level']} | هزینه ارتقا: {cost:,}$", [[("do_upgrade","ارتقا")],[("menu","🏠 منو")]])
    elif a == "do_upgrade":
        cost = t["level"] * 500_000
        if t["budget"] < cost: send(chat, "💸 بودجه کافی نیست.")
        else:
            c.execute("UPDATE teams SET budget=budget-?, level=level+1 WHERE code=?", (cost, t["code"])); c.commit()
            send(chat, f"✅ ارتقا به سطح {t['level']+1}", [[("menu","🏠 منو")]])
    elif a == "info":
        n = len(squad_of(c, t["code"]))
        ok = "✅" if n >= MIN_LEAGUE else "❌"
        send(chat, f"📋 {t['name']} ({t['code']})\nلیگ: {t['league']}\n💰 {t['budget']:,}$\n"
                   f"سطح: {t['level']} | امتیاز: {t['points']}\nبازیکنان: {n} | شرط لیگ ({MIN_LEAGUE}+): {ok}",
             [[("menu","🏠 منو")]])
    elif a == "vip":
        send(chat, f"⭐ VIP Market\nبرای خرید VIP با مدیر {ADMIN} هماهنگ کنید.", [[("menu","🏠 منو")]])
    elif a in ("table", "league"):
        rows = c.execute("SELECT name,points FROM teams WHERE league=? AND reserved=1 ORDER BY points DESC", (t["league"],)).fetchall()
        send(chat, f"📊 جدول {t['league']}\n" + "\n".join(f"{i}. {r['name']} — {r['points']}" for i, r in enumerate(rows, 1)),
             [[("menu","🏠 منو")]])
    elif a == "builder":
        send(chat, f"🛠 سازنده: {ADMIN}", [[("menu","🏠 منو")]])
    elif a == "leave":
        c.execute("UPDATE teams SET reserved=0 WHERE code=?", (t["code"],))
        c.execute("UPDATE players SET team_code=NULL WHERE team_code=?", (t["code"],))
        c.execute("UPDATE users SET team_code=NULL WHERE user_id=?", (uid,))
        c.execute("UPDATE reservations SET status='left' WHERE user_id=? AND status='active'", (uid,))
        c.commit(); send(chat, "🔙 از باشگاه خارج شدید."); c.close(); show_teams(chat); return
    elif a == "menu":
        c.close(); show_menu(chat); return
    c.close()

def buy_player(chat, uid, pid):
    c = db(); t = my_team(c, uid)
    p = c.execute("SELECT * FROM players WHERE id=? AND team_code IS NULL", (pid,)).fetchone()
    if not t or not p: send(chat, "❌ بازیکن در دسترس نیست.")
    elif t["budget"] < p["market_value"]: send(chat, "💸 بودجه کافی نیست.")
    else:
        c.execute("UPDATE teams SET budget=budget-? WHERE code=?", (p["market_value"], t["code"]))
        c.execute("UPDATE players SET team_code=? WHERE id=?", (t["code"], pid))
        c.execute("INSERT INTO transfers(player_id,from_team,to_team,price) VALUES(?,?,?,?)",
                  (pid, None, t["code"], p["market_value"]))
        c.commit(); send(chat, f"✅ {p['name']} خریداری شد!", [[("transfers","🔄 ادامه"),("menu","🏠 منو")]])
    c.close()

def record_result(code, result):
    pts = {"win": 3, "draw": 1, "loss": 0}[result]
    c = db()
    c.execute("UPDATE teams SET budget=budget+?, points=points+? WHERE code=?", (PRIZE[result], pts, code))
    c.commit(); c.close()

# ---------------------------------------------------------------- Webhook
@app.post("/webhook/<secret>")
def webhook(secret):
    if secret != TOKEN[-12:]:
        return "forbidden", 403
    d = request.get_json(silent=True) or {}
    try:
        if "inline_message" in d:
            m = d["inline_message"]
            chat, uid = m["chat_id"], m["sender_id"]
            action = (m.get("aux_data") or {}).get("button_id", "")
            if action.startswith("pick:"): pick_team(chat, uid, action[5:])
            elif action.startswith("buy:"): buy_player(chat, uid, int(action[4:]))
            else: handle_action(chat, uid, action)
        elif "update" in d and d["update"].get("type") == "NewMessage":
            u = d["update"]; m = u["new_message"]
            chat, uid, text = u["chat_id"], m["sender_id"], (m.get("text") or "").strip()
            c = db()
            if text == "/start":
                c.execute("INSERT OR IGNORE INTO users(user_id,name,username) VALUES(?,?,?)", (uid, "", ""))
                info = call("getChat", chat_id=chat) or {}
                ch = (info.get("data") or {}).get("chat", {})
                c.execute("UPDATE users SET name=?, username=? WHERE user_id=?",
                          (f"{ch.get('first_name','')} {ch.get('last_name','')}".strip(), ch.get("username",""), uid))
                c.commit()
                has = my_team(c, uid); c.close()
                show_menu(chat, "👋 خوش برگشتی!") if has else show_teams(chat)
            else:
                c.close()
                if "-" in text and len(text) <= 7: pick_team(chat, uid, text)
                else: show_menu(chat)
    except Exception as e:
        print("handler error:", e)
    return "ok"

def set_webhook(base):
    url = f"{base.rstrip('/')}/webhook/{TOKEN[-12:]}"
    for t in ("ReceiveUpdate", "ReceiveInlineMessage"):
        print(t, call("updateBotEndpoints", url=url, type=t))

if __name__ == "__main__":
    init_db()
    if len(sys.argv) == 3 and sys.argv[1] == "set_webhook":
        set_webhook(sys.argv[2])
    else:
        app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
