import os
import sys
import re
import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
STATE_FILE = "seen_ids.json"
FEED_URL = "https://plazi.org"

# URL base da pasta icons do seu repositório (montada em partes para evitar cortes)
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/cow-debug/speciesbot/main/icons"

# Mapeamento de ícones e cores por Ordem
# Quando subir um ícone novo na pasta icons/, troque "/default.png" pelo nome do arquivo (ex.: "/coleoptera.png")
ORDER_STYLES = {
    # --- Ordens principais com suas cores definidas ---
    "coleoptera":    {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x00BFFF}, # Azul celeste
    "lepidoptera":   {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xFF8C00}, # Laranja
    "orthoptera":    {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x32CD32}, # Verde grama
    "odonata":       {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xFF1493}, # Rosa choque
    "diptera":       {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xFFD700}, # Amarelo
    "hemiptera":     {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x10B981}, # Verde esmeralda
    "blattodea":     {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x8B4513}, # Marrom
    "isoptera":      {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x8B4513}, # Marrom (Cupins)
    "hymenoptera":   {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xDC143C}, # Vermelho
    "mantodea":      {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x9ACD32}, # Verde lima

    # --- Ordens secundárias com descobertas frequentes (cores provisórias) ---
    "trichoptera":   {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x4682B4}, # Azul aço
    "neuroptera":    {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x20B2AA}, # Verde-água
    "phasmatodea":   {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x6B8E23}, # Verde oliva
    "ephemeroptera": {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x87CEFA}, # Azul claro
    "plecoptera":    {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x5F9EA0}, # Azul cadete
    "psocodea":      {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xD2B48C}, # Bege/Canela
    "thysanoptera":  {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xDAA520}, # Dourado escuro
    "mecoptera":     {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xCD5C5C}, # Vermelho indiano
    "megaloptera":   {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x708090}, # Cinza ardósia
    "dermaptera":    {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xA0522D}, # Sienna/Terra
}

DEFAULT_STYLE = {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x95A5A6} # Cinza neutro para ordens raras

def load_seen():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_seen(seen_ids):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(list(seen_ids))[-500:], f, indent=2)

def fetch_url(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "InsectsBot/2.3"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()

def clean_text(text):
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def extract_plazi_details(treatment_link):
    details = {
        "order": "",
        "taxonomy": "Não especificado",
        "authors": "Não informado",
        "journal": "Não informado",
        "doi_url": "",
        "locality": "Não informada",
        "summary": ""
    }
    match = re.search(r"([0-9A-Fa-f]{32}|[0-9A-Fa-f\-]{36})", treatment_link)
    if not match:
        return details

    uuid = match.group(1)
    xml_url = f"https://plazi.org{uuid}"

    try:
        xml_bytes = fetch_url(xml_url)
        root = ET.fromstring(xml_bytes)

        doc_author = root.attrib.get("docAuthor", "")
        doc_date = root.attrib.get("docDate", "")
        journal = root.attrib.get("docTitle", "") or root.attrib.get("masterDocTitle", "")
        doi = root.attrib.get("ID-DOI", "")

        if doc_author:
            details["authors"] = f"{doc_author} ({doc_date})" if doc_date else doc_author
        if journal:
            details["journal"] = journal[:150]
        if doi:
            clean_doi = doi.replace("https://doi.org", "").replace("http://doi.org", "").strip()
            details["doi_url"] = f"https://doi.org{clean_doi}"

        tax_node = root.find(".//taxonomicName")
        if tax_node is not None:
            order = tax_node.attrib.get("order", "")
            family = tax_node.attrib.get("family", "")
            genus = tax_node.attrib.get("genus", "")
            species = tax_node.attrib.get("species", "")
            details["order"] = order
            parts = [p for p in [order, family, f"{genus} {species}".strip()] if p]
            if parts:
                details["taxonomy"] = " > ".join(parts)

        mat = root.find(".//materialsCitation")
        if mat is not None:
            country = mat.attrib.get("country", "")
            state = mat.attrib.get("stateProvince", "")
            locality = mat.attrib.get("collectingRegion", "") or mat.attrib.get("location", "")
            loc_parts = [p for p in [country, state, locality] if p]
            if loc_parts:
                details["locality"] = ", ".join(dict.fromkeys(loc_parts))[:150]

        paragraphs = [clean_text("".join(p.itertext())) for p in root.findall(".//subSubSection[@type='diagnosis']/paragraph")]
        if not paragraphs:
            paragraphs = [clean_text("".join(p.itertext())) for p in root.findall(".//paragraph")]
        if paragraphs:
            details["summary"] = " ".join(paragraphs)[:450] + "..."

    except Exception:
        pass

    return details

def lookup_gbif(scientific_name):
    clean_name = re.sub(r"\(.*?\)|sp\. nov\.|nov\. sp\.", "", scientific_name, flags=re.IGNORECASE).strip()
    if not clean_name:
        return ""
    try:
        query = urllib.parse.quote(clean_name)
        url = f"https://gbif.org{query}&class=Insecta"
        data = json.loads(fetch_url(url, timeout=10).decode("utf-8"))
        usage_key = data.get("usageKey")
        if usage_key and data.get("matchType") in ("EXACT", "FUZZY"):
            return f"https://gbif.org{usage_key}"
    except Exception:
        pass
    return ""

def get_order_style(order_name):
    if not order_name:
        return DEFAULT_STYLE
    return ORDER_STYLES.get(order_name.strip().lower(), DEFAULT_STYLE)

def send_discord(title, treatment_link, fallback_desc, details, gbif_url=""):
    description_text = details["summary"] if details["summary"] else clean_text(fallback_desc)[:450]
    style = get_order_style(details.get("order", ""))

    links_list = [f"[Tratamento no Plazi]({treatment_link})"]
    if details["doi_url"]:
        links_list.append(f"[Artigo Original (DOI)]({details['doi_url']})")
    if gbif_url:
        links_list.append(f"[Registro GBIF]({gbif_url})")

    fields = [
        {"name": "Taxonomia", "value": details["taxonomy"], "inline": True},
        {"name": "Localidade / Tipo", "value": details["locality"], "inline": True},
        {"name": "Autores", "value": details["authors"], "inline": True},
        {"name": "Publicação", "value": details["journal"], "inline": False},
        {"name": "Links", "value": " • ".join(links_list), "inline": False},
    ]

    embed = {
        "title": clean_text(title)[:256],
        "url": details["doi_url"] or treatment_link,
        "description": description_text or "Novo tratamento taxonômico catalogado.",
        "color": style["color"],
        "thumbnail": {"url": style["icon"]},
        "fields": fields,
        "footer": {"text": "Fonte: Plazi TreatmentBank & GBIF"}
    }

    payload = {
        "username": "Insects Bot",
        "embeds": [embed]
    }

    req = urllib.request.Request(
        WEBHOOK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "InsectsBot/2.3"
        }
    )
    urllib.request.urlopen(req)

def main():
    if "--test" in sys.argv:
        test_details = {
            "order": "Coleoptera",
            "taxonomy": "Coleoptera > Cerambycidae > Macrodontia exemploensis",
            "authors": "Silva & Souza (2026)",
            "journal": "Zootaxa",
            "doi_url": "https://doi.org",
            "locality": "Brasil, Paraná, Maringá",
            "summary": "Espécie distinguida pela coloração elitral metálica e morfologia distinta da genitália masculina em comparação com congêneres neotropicais..."
        }
        send_discord(
            title="[TESTE] Macrodontia exemploensis Silva & Souza, 2026, sp. nov.",
            treatment_link="https://plazi.org",
            fallback_desc="",
            details=test_details,
            gbif_url="https://gbif.org"
        )
        print("Mensagem de teste enviada com sucesso!")
        return

    seen = load_seen()
    xml_data = fetch_url(FEED_URL, timeout=30)
    root = ET.fromstring(xml_data)

    new_items = []
    for item in root.findall("./channel/item"):
        guid = item.findtext("guid") or item.findtext("link")
        title = item.findtext("title") or "Novo registro em Insecta"
        link = item.findtext("link") or ""
        desc = item.findtext("description") or ""

        if guid and guid not in seen:
            if "sp. nov" in title.lower() or "sp. nov" in desc.lower() or "new species" in desc.lower():
                new_items.append((guid, title, link, desc))
            seen.add(guid)

