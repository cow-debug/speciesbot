import os
import sys
import json
import xml.etree.ElementTree as ET
import urllib.request

WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
STATE_FILE = "seen_ids.json"
FEED_URL = "http://plazi.org"


def load_seen():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def save_seen(seen_ids):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(list(seen_ids))[-500:], f, indent=2)


def send_discord(title, link, description):
    payload = {
        "username": "Radar Entomológico",
        "embeds": [{
            "title": title[:256],
            "url": link,
            "description": description[:400],
            "color": 3066993
        }]
    }
    req = urllib.request.Request(
        WEBHOOK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "InsectBot/1.0"
        }
    )
    urllib.request.urlopen(req)


def main():
    if "--test" in sys.argv:
        send_discord(
            title="[TESTE] Coleoptera: Carabus exemploensis sp. nov.",
            link="https://plazi.org",
            description="Descrição de teste para validar o visual da embed no Discord. Autores: Silva & Souza (2026)."
        )
        print("Mensagem de teste enviada com sucesso!")
        return

    seen = load_seen()
    req = urllib.request.Request(FEED_URL, headers={"User-Agent": "InsectBot/1.0"})
    xml_data = urllib.request.urlopen(req, timeout=30).read()
    root = ET.fromstring(xml_data)

    new_items = []
    for item in root.findall("./channel/item"):
        guid = item.findtext("guid") or item.findtext("link")
        title = item.findtext("title") or "Novo registro em Insecta"
        link = item.findtext("link") or ""
        desc = item.findtext("description") or ""

        if guid and guid not in seen:
            # Filtra apenas descrições de espécies novas
            if "sp. nov" in title.lower() or "sp. nov" in desc.lower() or "new species" in desc.lower():
                new_items.append((guid, title, link, desc))
            seen.add(guid)

    for guid, title, link, desc in reversed(new_items[:10]):
        send_discord(title, link, desc)

    save_seen(seen)
    print(f"Verificação concluída. {len(new_items)} nova(s) espécie(s) enviada(s).")


if __name__ == "__main__":
    main()
