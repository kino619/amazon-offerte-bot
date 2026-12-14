import os
import re
import json
import datetime
from pathlib import Path
import requests

TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT = os.environ["TELEGRAM_CHAT_ID"]
KEY = os.environ["SERPAPI_KEY"]

P = Path("state.json")
S = json.loads(P.read_text()) if P.exists() else {}
S.setdefault("products", {})
S.setdefault("offset", 0)
S.setdefault("config", {"budget": 350, "btu": 12000, "discount": 15})
S.setdefault("paused", False)

def save():
    P.write_text(json.dumps(S, ensure_ascii=False, indent=2))

def telegram(method, **data):
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/{method}",
            json=data, timeout=30
        )
        if not r.ok or not r.json().get("ok"):
            raise RuntimeError(f"Telegram: errore HTTP {r.status_code}")
        return r.json()["result"]
    except requests.RequestException:
        raise RuntimeError("Connessione Telegram non riuscita") from None

def send(text, asin=None, photo=None):
    data = {"chat_id": CHAT}
    if asin:
        data["reply_markup"] = {
            "inline_keyboard": [[{
                "text": "🛒 Apri su Amazon",
                "url": f"https://www.amazon.it/dp/{asin}"
            }]]
        }
    if photo:
        try:
            telegram("sendPhoto", **data, photo=photo, caption=text[:1024])
            return
        except RuntimeError:
            pass
    telegram("sendMessage", **data, text=text[:4096])

def search(engine, **params):
    try:
        r = requests.get(
            "https://serpapi.com/search.json",
            params={
                "engine": engine,
                "amazon_domain": "amazon.it",
                "api_key": KEY,
                **params
            },
            timeout=90
        )
        if not r.ok:
            raise RuntimeError(f"SerpApi: errore HTTP {r.status_code}")
        data = r.json()
        if data.get("error"):
            raise RuntimeError("SerpApi ha restituito un errore")
        return data
    except requests.RequestException:
        raise RuntimeError("Connessione SerpApi non riuscita") from None

def energy(data):
    text = json.dumps(data, ensure_ascii=False).replace("_", " ")
    result = {}
    for label, terms in [
        ("Raffreddamento", "raffreddamento|cooling"),
        ("Riscaldamento", "riscaldamento|heating")
    ]:
        match = re.search(
            rf"(?:{terms})[\s\"':,=-]*(?:classe energetica|energy class)?[\s\"':,=-]*(A\+{{0,3}}|[B-G])(?![\w+])",
            text, re.I
        )
        result[label] = match.group(1).upper() if match else "Non disponibile"

    for label in ["SEER", "SCOP"]:
        match = re.search(
            rf"\b{label}[\s\"':=]*(\d+(?:[.,]\d+)?)",
            text, re.I
        )
        result[label] = match.group(1) if match else "Non disponibile"
    return result

def commands():
    updates = telegram("getUpdates", offset=S["offset"], timeout=0)
    for u in updates:
        S["offset"] = u["update_id"] + 1
        m = u.get("message", {})
        if str(m.get("chat", {}).get("id")) != CHAT:
            continue
        parts = m.get("text", "").split()
        if not parts:
            continue
        cmd = parts[0].split("@")[0]
        keys = {
            "/budget": "budget",
            "/btu": "btu",
            "/sconto": "discount"
        }
        if cmd in keys:
            try:
                n = int(parts[1])
                if n <= 0 or (cmd == "/sconto" and n > 100):
                    raise ValueError()
                S["config"][keys[cmd]] = n
                send("✅ Filtro aggiornato: " + str(S["config"]))
            except (ValueError, IndexError):
                send("Inserisci un numero valido.")
        elif cmd in ["/pausa", "/riprendi"]:
            S["paused"] = cmd == "/pausa"
            send("Monitoraggio in pausa" if S["paused"] else "Monitoraggio attivo")
        elif cmd == "/offerte":
            rows = [
                (a, v) for a, v in S["products"].items()
                if v.get("history")
                and v["history"][-1][1] <= S["config"]["budget"]
            ]
            rows.sort(key=lambda x: x[1]["history"][-1][1])
            send("\n\n".join(
                f"{v['title']}\nUltimo prezzo rilevato: {v['history'][-1][1]:.2f} €\nhttps://www.amazon.it/dp/{a}"
                for a, v in rows[:8]
            ) or "Nessun prodotto rilevato.")
        else:
            send(
                "🤖 Amazon Offerte Bot\n\n"
                "/offerte - Prodotti rilevati\n"
                "/budget 350 - Budget massimo\n"
                "/btu 12000 - Potenza\n"
                "/sconto 15 - Sconto minimo\n"
                "/pausa - Sospendi\n"
                "/riprendi - Riattiva\n\n"
                "Comandi elaborati alla prossima scansione."
            )
    save()

def scan():
    c = S["config"]
    now = datetime.datetime.now(datetime.timezone.utc)
    month = now.strftime("%Y-%m")
    if S.get("api_month") != month:
        S["api_month"] = month
        S["api_calls"] = 0

    def query(engine, **params):
        if S.get("api_calls", 0) >= 240:
            raise RuntimeError("Limite mensile interno raggiunto")
        S["api_calls"] = S.get("api_calls", 0) + 1
        save()
        return search(engine, **params)

    data = query(
        "amazon",
        k=f"condizionatore monosplit {c['btu']} BTU inverter pompa di calore"
    )
    items = data.get("organic_results", [])
    found = 0
    sent = 0
    details_used = 0
    seen = set()

    for item in items:
        asin = item.get("asin", "")
        title = item.get("title", "")
        price = item.get("extracted_price")
        old = item.get("extracted_old_price") or 0

        if not re.fullmatch(r"[A-Z0-9]{10}", asin) or asin in seen:
            continue
        seen.add(asin)
        if not isinstance(price, (int, float)) or price <= 0:
            continue
        if "€" not in str(item.get("price", "")):
            continue
        if not re.search(
            rf"(?<!\d){c['btu']}(?!\d)",
            title.replace(".", "").replace(" ", "")
        ):
            continue
        if re.search(
            r"portatile|ricambio|telecomando|staffa|dual\s*split|trial\s*split|solo unità",
            title, re.I
        ):
            continue

        v = S["products"].setdefault(
            asin, {"title": title, "history": []}
        )
        cutoff = (now - datetime.timedelta(days=30)).isoformat()
        history = [x for x in v["history"] if x[0] >= cutoff]
        previous = max([x[1] for x in history], default=0)
        baseline = max(previous, old)
        discount = 100 * (1 - price / baseline) if baseline > price else 0
        history.append([now.isoformat(), price])
        v["history"] = history
        v["title"] = title

        if price > c["budget"]:
            continue
        found += 1
        if discount < c["discount"] or v.get("notified") == price:
            continue

        e = energy(item)

        if (
            details_used < 1
            and S["api_calls"] < 110 + now.day * 4
            and "Non disponibile" in e.values()
        ):
            details_used += 1
            try:
                detail = query("amazon_product", asin=asin)
                extra = energy(detail)
                for key in e:
                    if e[key] == "Non disponibile":
                        e[key] = extra[key]
            except RuntimeError:
                print("Dettagli prodotto non disponibili")

        reference = (
            "Prezzo barrato Amazon" if old >= previous
            else "Massimo osservato dal bot"
        )

        message = (
            f"🔥 OFFERTA AMAZON\n\n{title}\n\n"
            f"💰 Prezzo: {price:.2f} €\n"
            f"📉 Sconto: {discount:.1f}%\n"
            f"{reference}: {baseline:.2f} €\n\n"
            f"❄️ Raffreddamento: {e['Raffreddamento']}\n"
            f"☀️ Riscaldamento: {e['Riscaldamento']}\n"
            f"SEER: {e['SEER']}\n"
            f"SCOP: {e['SCOP']}\n\n"
            f"Minimo osservato: {min(x[1] for x in history):.2f} €\n"
            "Verifica modello, dotazione e spedizione su Amazon."
        )
        send(message, asin, item.get("thumbnail"))
        v["notified"] = price
        sent += 1
        save()

    print(f"Risultati: {len(items)}; entro budget: {found}; notifiche: {sent}")

    if not S.get("first_scan"):
        send(
            "✅ Bot Amazon collegato!\n\n"
            f"Risultati ricevuti: {len(items)}\n"
            f"Prodotti entro budget: {found}\n"
            f"Offerte inviate: {sent}\n\n"
            "Monitoraggio programmato ogni 6 ore."
        )
        S["first_scan"] = True
    save()

if __name__ == "__main__":
    try:
        commands()
        if not S["paused"]:
            scan()
    finally:
        save()
