import os
import sys
import re
import time
import json
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
STATE_FILE = "seen_ids.json"

PLAZI_HOST = "https://tb.plazi.org"
FEED_URL = PLAZI_HOST + "/GgServer/xml.rss.xml?taxonomicName.class=Insecta"
GBIF_API_BASE = "https://api.gbif.org/v1/species/match"
GBIF_WEB_BASE = "https://www.gbif.org/species/"
DOI_BASE = "https://doi.org/"
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/cow-debug/speciesbot/main/icons"

ORDER_STYLES = {
    "coleoptera":    {"icon": f"{GITHUB_RAW_BASE}/coleoptera.png", "color": 0x00BFFF},
    "lepidoptera":   {"icon": f"{GITHUB_RAW_BASE}/lepidoptera.png", "color": 0xFF8C00},
    "orthoptera":    {"icon": f"{GITHUB_RAW_BASE}/orthoptera.png", "color": 0x32CD32},
    "odonata":       {"icon": f"{GITHUB_RAW_BASE}/odonata.png", "color": 0xFF1493},
    "diptera":       {"icon": f"{GITHUB_RAW_BASE}/diptera.png", "color": 0xFFD700},
    "hemiptera":     {"icon": f"{GITHUB_RAW_BASE}/hemiptera.png", "color": 0x10B981},
    "blattodea":     {"icon": f"{GITHUB_RAW_BASE}/blattodea.png", "color": 0x8B4513},
    "isoptera":      {"icon": f"{GITHUB_RAW_BASE}/blattodea.png", "color": 0x8B4513},
    "hymenoptera":   {"icon": f"{GITHUB_RAW_BASE}/hymenoptera.png", "color": 0xDC143C},
    "mantodea":      {"icon": f"{GITHUB_RAW_BASE}/mantodea.png", "color": 0x9ACD32},
    "trichoptera":   {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xD8BA84},
    "neuroptera":    {"icon": f"{GITHUB_RAW_BASE}/neuroptera.png", "color": 0xC0E45D},
    "phasmatodea":   {"icon": f"{GITHUB_RAW_BASE}/phasmatodea.png", "color": 0x0D5505},
    "ephemeroptera": {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x881B15},
    "plecoptera":    {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x66E2EF},
    "psocodea":      {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xFFE9B7},
    "thysanoptera":  {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xDCA0FF},
    "mecoptera":     {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0xFF5500},
    "megaloptera":   {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x296113},
    "dermaptera":    {"icon": f"{GITHUB_RAW_BASE}/dermaptera.png", "color": 0xCD4A2C},
}

DEFAULT_STYLE = {"icon": f"{GITHUB_RAW_BASE}/default.png", "color": 0x95A5A6}

def load_seen():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_seen(seen_ids):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(list(seen_ids))[-5000:], f, indent=2)

def fetch_url(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "InsectsBot/2.4"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()

def clean_text(text):
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def normalize_taxon_key(title):
    name = re.sub(r"\(.*?\)|sp\. nov\.|nov\. sp\.|,.*", "", title, flags=re.IGNORECASE)
    name = re.sub(r"[^a-zA-Z\s\-]", "", name).strip().lower()
    parts = name.split()
    if len(parts) >= 2:
        return f"taxon:{parts[0]}_{parts[1]}"
    return ""
    
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()
def extract_plazi_details(treatment_link):
    details = {
    "tax_class": "",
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
    xml_url = f"{PLAZI_HOST}/GgServer/xml/{uuid}"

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
            clean_doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi.strip())
            details["doi_url"] = f"{DOI_BASE}{clean_doi}"

        tax_node = root.find(".//taxonomicName")
        if tax_node is not None:
            tax_class = tax_node.attrib.get("class", "")
            order = tax_node.attrib.get("order", "")
            family = tax_node.attrib.get("family", "")
            genus = tax_node.attrib.get("genus", "")
            species = tax_node.attrib.get("species", "")
            details["tax_class"] = tax_class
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
        url = f"{GBIF_API_BASE}?name={query}&class=Insecta"
        data = json.loads(fetch_url(url, timeout=10).decode("utf-8"))
        usage_key = data.get("usageKey")
        if usage_key and data.get("matchType") in ("EXACT", "FUZZY"):
            return f"{GBIF_WEB_BASE}{usage_key}"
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

    # ⬇️ SUBSTITUA DAQUI PARA BAIXO (até antes do "def main():")
    data_bytes = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "InsectsBot/2.5"
    }

    for _ in range(3):
        try:
            req = urllib.request.Request(WEBHOOK_URL, data=data_bytes, headers=headers)
            urllib.request.urlopen(req)
            break
        except urllib.error.HTTPError as e:
            if e.code == 429:
                retry_after = float(e.headers.get("Retry-After", 5))
                time.sleep(retry_after + 0.5)
            else:
                raise

def main():
    if "--test" in sys.argv:
        test_details = {
            "order": "Coleoptera",
            "taxonomy": "Coleoptera > Cerambycidae > Macrodontia exemploensis",
            "authors": "Silva & Souza (2026)",
            "journal": "Zootaxa",
            "doi_url": f"{DOI_BASE}10.11646/zootaxa.5000.1.1",
            "locality": "Brasil, Paraná, Maringá",
            "summary": "Espécie distinguida pela coloração elitral metálica e morfologia distinta da genitália masculina em comparação com congêneres neotropicais..."
        }
        send_discord(
            title="[TESTE] Macrodontia exemploensis Silva & Souza, 2026, sp. nov.",
            treatment_link=PLAZI_HOST,
            fallback_desc="",
            details=test_details,
            gbif_url=f"{GBIF_WEB_BASE}216"
        )
        print("Mensagem de teste enviada com sucesso!")
        return

    seen = load_seen()
    xml_data = fetch_url(FEED_URL, timeout=30)
    root = ET.fromstring(xml_data)

    new_items = []
    batch_keys = set()
    for item in root.findall("./channel/item"):
        guid = item.findtext("guid") or item.findtext("link")
        title = item.findtext("title") or "Novo registro em Insecta"
        link = item.findtext("link") or ""
        desc = item.findtext("description") or ""
        taxon_key = normalize_taxon_key(title)

        if guid and guid not in seen:
            if taxon_key and (taxon_key in seen or taxon_key in batch_keys):
                seen.add(guid)
                continue

            if "sp. nov" in title.lower() or "sp. nov" in desc.lower() or "new species" in desc.lower():
                new_items.append((guid, title, link, desc, taxon_key))
                if taxon_key:
                    batch_keys.add(taxon_key)
            else:
                seen.add(guid)

    batch = list(reversed(new_items))[:30]
    for guid, title, link, desc, taxon_key in batch:
        details = extract_plazi_details(link)

        tax_class = details.get("tax_class", "").strip().lower()
        order = details.get("order", "").strip().lower()
        is_insect = (tax_class == "insecta") or (order in ORDER_STYLES)

        if not is_insect:
            seen.add(guid)
            continue

        gbif_url = lookup_gbif(title)
        send_discord(title, link, desc, details, gbif_url)
        seen.add(guid)
        if taxon_key:
            seen.add(taxon_key)
        time.sleep(2.0)
        
    save_seen(seen)
    print(f"Verificação concluída. {len(new_items)} nova(s) espécie(s) enviada(s).")

if __name__ == "__main__":
    main()
