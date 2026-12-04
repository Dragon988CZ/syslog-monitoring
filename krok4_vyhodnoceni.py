"""
Krok 4 – Vyhodnocení anomálií jazykovým modelem (OpenAI API).

Ke každé anomálii ze seznamu, která ještě nemá vyhodnocení, pošle modelu pouze
maskované údaje (typ anomálie, šablonu, ukázku zprávy a počty). Název routeru ani
IP adresy se neposílají. Model vrací strukturovanou odpověď (JSON) se závažností
a pravděpodobnou příčinou; skript ji doplní do sloupců zavaznost a pricina.

Stejné dotazy se posílají jen jednou – odpovědi se ukládají do mezipaměti
data/vystup/vyhodnoceni_cache.json, takže opakované spuštění nic nestojí.
Verze 2 pokynu: závažnost kalibrovaná podle opakování a neutrální názvy druhů anomálií
(ve verzi 1 se detektor jmenoval „kritická událost“ a název ovlivňoval hodnocení;
znění verze 1 a její výsledky jsou archivovány mimo repozitář jako podklad k práci).

Bez API klíče se krok přeskočí a řešení funguje dál (jen bez slovního vyhodnocení).
"""
import hashlib
import json
import os

import pandas as pd

import konfigurace as K

POKYN = """Jsi zkušený správce sítě menšího poskytovatele internetového připojení, jehož síť tvoří routery MikroTik.
Dostaneš anomálii, kterou automatické detektory našly v syslozích. Proměnné části zpráv jsou nahrazeny
značkami (<IP>, <MAC>, <USER>, <NUM>, <CAS>, <*>).

Druhy anomálií:
- „nový typ zprávy“ – šablona zprávy, která se v datech dosud nevyskytla,
- „neobvyklá četnost“ – počet zpráv za hodinu výrazně nad běžným stavem (uveden obvyklý počet),
- „sledovaná událost“ – zpráva odpovídající předem zvolenému vzoru (např. restart nebo selhání zařízení).
Druh anomálie říká jen to, jak byla nalezena, ne jak je závažná.

Závažnost urči podle dopadu na službu zákazníkům a podle toho, zda se problém opakuje:
- nízká: informativní zpráva bez vlivu na službu (např. aktualizace firmwaru, synchronizace času),
- střední: jednorázová událost, která se pravděpodobně sama vyřešila (např. jeden restart zařízení za den),
  nebo stav, který je vhodné sledovat,
- vysoká: opakující se problém (např. 2 až 9 restartů téhož zařízení za den) nebo stav, který pravděpodobně
  ovlivňuje zákazníky,
- kritická: velmi časté opakování (např. 10 a více restartů za den), dlouhotrvající výpadek
  nebo zjevný bezpečnostní incident.
Restart zařízení znamená krátké přerušení služby; po restartu zařízení obvykle znovu funguje.

Příčinu popiš česky, věcně, nejvýše dvěma větami. Nevymýšlej konkrétní údaje, které ve vstupu nejsou."""

SCHEMA = {
    "name": "vyhodnoceni_anomalie",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "zavaznost": {"type": "string", "enum": ["nízká", "střední", "vysoká", "kritická"]},
            "pricina": {"type": "string"},
        },
        "required": ["zavaznost", "pricina"],
        "additionalProperties": False,
    },
}

CACHE = K.VYSTUP / "vyhodnoceni_cache.json"


def data_pro_model(a):
    """Údaje jedné anomálie, které se posílají modelu (bez routeru a adres)."""
    typ = a["typ_anomalie"]
    pocet = int(float(a["pocet"]))
    od, do = pd.Timestamp(a["cas_od"]), pd.Timestamp(a["cas_do"])
    d = {"druh_anomalie": typ, "sablona": a["sablona"], "ukazka": a["ukazka"]}
    if typ == "sledovaná událost":                       # jedna anomálie = router × den
        d["pocet_vyskytu_za_den"] = pocet
    elif typ == "neobvyklá četnost":
        hodiny = max(round((do - od).total_seconds() / 3600), 1)
        d.update({"pocet_vyskytu": pocet, "obvykly_pocet": float(a["obvykly_pocet"]),
                  "delka_obdobi_hodin": hodiny})
    else:                                               # nový typ zprávy
        d.update({"pocet_vyskytu_celkem": pocet,
                  "obdobi_dnu": max((do.normalize() - od.normalize()).days + 1, 1)})
    return d


def klic(d):
    """Klíč mezipaměti: údaje anomálie + otisk znění pokynu. Po změně pokynu se anomálie
    vyhodnotí znovu, stejné dotazy se neposílají opakovaně."""
    obsah = POKYN + json.dumps(d, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(obsah.encode()).hexdigest()[:16]


def vyhodnot(client, model, d):
    odpoved = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": POKYN},
                  {"role": "user", "content": json.dumps(d, ensure_ascii=False)}],
        response_format={"type": "json_schema", "json_schema": SCHEMA},
    )
    return json.loads(odpoved.choices[0].message.content)


def main(client=None):
    from dotenv import load_dotenv
    load_dotenv(K.ZAKLAD / ".env")
    model = os.getenv("OPENAI_MODEL", "").strip()
    if client is None:
        klic_api = os.getenv("OPENAI_API_KEY", "")
        if not klic_api or klic_api.startswith("sem-") or not model:
            print("Krok 4 – přeskočen: chybí OPENAI_API_KEY nebo OPENAI_MODEL v souboru .env.")
            return
        from openai import OpenAI
        client = OpenAI(api_key=klic_api)

    cesta = K.VYSTUP / "anomalie.csv"
    an = pd.read_csv(cesta, dtype=str, keep_default_na=False)
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}

    nove_dotazy = 0
    for i, a in an.iterrows():
        d = data_pro_model(a)
        k = klic(d)
        if k not in cache:
            cache[k] = {**vyhodnot(client, model, d), "model": model, "vstup": d}
            nove_dotazy += 1
            CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        an.at[i, "zavaznost"] = cache[k]["zavaznost"]
        an.at[i, "pricina"] = cache[k]["pricina"]

    an.to_csv(cesta, index=False, encoding="utf-8")
    print(f"Krok 4 – vyhodnocení: {len(an)} anomálií, nových dotazů na model: {nove_dotazy} "
          f"(ostatní z mezipaměti).")
    for z, n in an["zavaznost"].value_counts().items():
        print(f"  {z}: {n}")


if __name__ == "__main__":
    main()
