import json
import os
import sys
import unicodedata
from pathlib import Path
import requests
from bs4 import BeautifulSoup

URL = "https://tickets.operanb.ro/"
TARGETS = ("lacul lebedelor", "swan lake", "lebedelor")
STATE_FILE = Path("state.json")

TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
TEST_MODE = os.environ.get("TEST_MODE", "false").lower() == "true" or "--test" in sys.argv
HEARTBEAT = os.environ.get("HEARTBEAT", "false").lower() == "true"


def normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    clean = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(clean.split())


def send_telegram(message: str) -> None:
    resp = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={"chat_id": CHAT_ID, "text": message[:4000], "disable_web_page_preview": False},
        timeout=15,
    )
    resp.raise_for_status()


def extract_events(soup: BeautifulSoup) -> list[tuple[str, str]]:
    lines = [line.strip() for line in soup.get_text("\n", strip=True).splitlines() if line.strip()]
    events = []
    for i, line in enumerate(lines):
        status = normalize(line).upper()
        if status in ("CUMPARA BILET", "SOLD OUT") and i >= 2:
            event_id = f"{lines[i - 2]} | {lines[i - 1]}"
            events.append((event_id, status))
    return events


def main() -> None:
    if TEST_MODE:
        send_telegram("✅ TEST REUȘIT: Watcher-ul (alertă principală + secundară) este activ!")
        return

    try:
        headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
        resp = requests.get(URL, headers=headers, timeout=20)
        resp.raise_for_status()
    except Exception as e:
        send_telegram(f"⚠️ Eroare la verificarea {URL}: {e}")
        sys.exit(1)

    soup = BeautifulSoup(resp.text, "html.parser")
    page_text = normalize(soup.get_text(" ", strip=True))
    events = extract_events(soup)
    current_ids = sorted({e_id for e_id, _ in events})

    target_found = any(t in page_text for t in TARGETS)
    if target_found:
        send_telegram(
            "🦢🚨 A APĂRUT LACUL LEBEDELOR LA OPERĂ! 🚨🦢\n\n"
            f"Intră ACUM și ia biletele (Parter Central, R9–R11):\n{URL}"
        )

    if STATE_FILE.exists():
        known_ids = set(json.loads(STATE_FILE.read_text(encoding="utf-8")))
        new_events = [(e_id, status) for e_id, status in events if e_id not in known_ids]
        if new_events and not target_found:
            lines = "\n".join(f"• {e_id} ({status})" for e_id, status in new_events[:25])
            send_telegram(f"📢 SPECTACOLE NOI LA OPERĂ ({len(new_events)}):\n\n{lines}\n\n{URL}")

    if current_ids:
        STATE_FILE.write_text(json.dumps(current_ids, ensure_ascii=False, indent=2), encoding="utf-8")

    if HEARTBEAT and not target_found:
        available = [e_id for e_id, status in events if status == "CUMPARA BILET"]
        available_text = "\n".join(f"• {e_id}" for e_id in available) if available else "• Niciun spectacol disponibil momentan."
        send_telegram(
            f"🎼 Bună dimineața! Watcher-ul este activ (200 OK). Încă nu a apărut Lacul Lebedelor.\n\n"
            f"🎟️ Bilete disponibile acum ({len(available)}):\n{available_text}"
        )


if __name__ == "__main__":
    main()