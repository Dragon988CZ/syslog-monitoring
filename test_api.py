"""
Test připojení k API jazykového modelu.

1. Vypíše modely, které jsou na účtu dostupné.
2. Pošle jednu zkušební anomálii a ověří, že odpověď přijde ve formátu JSON.

Spuštění:  python test_api.py
"""
import json
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
klic = os.getenv("OPENAI_API_KEY", "")
if not klic or klic.startswith("sem-"):
    sys.exit("Chybí API klíč. Vytvořte soubor .env podle .env.example a doplňte OPENAI_API_KEY.")

client = OpenAI(api_key=klic)

# 1) Dostupné modely
print("Dostupné textové modely na účtu:")
modely = sorted(m.id for m in client.models.list().data)
textove = [m for m in modely if m.startswith(("gpt", "o"))
           and not any(x in m for x in ("audio", "realtime", "image", "tts", "transcribe", "search", "embedding"))]
for m in textove:
    print("  -", m)

model = os.getenv("OPENAI_MODEL", "").strip()
if not model:
    print("\nV souboru .env zatím není vyplněn OPENAI_MODEL.")
    print("Vyberte z výpisu výše menší/levný model, doplňte ho do .env a spusťte skript znovu.")
    sys.exit(0)

# 2) Zkušební vyhodnocení jedné anomálie
schema = {
    "name": "vyhodnoceni_anomalie",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "zavaznost": {"type": "string", "enum": ["nízká", "střední", "vysoká", "kritická"]},
            "kategorie": {"type": "string"},
            "pricina": {"type": "string"},
            "doporuceni": {"type": "string"},
        },
        "required": ["zavaznost", "kategorie", "pricina", "doporuceni"],
        "additionalProperties": False,
    },
}

zprava = "router rebooted without proper shutdown, probably power outage"
print(f"\nTestuji model {model} na zprávě: {zprava}")

odpoved = client.chat.completions.create(
    model=model,
    messages=[
        {"role": "system", "content": "Jsi zkušený správce sítě poskytovatele internetu se zařízeními MikroTik. "
                                      "Stručně a česky vyhodnoť syslogovou zprávu."},
        {"role": "user", "content": f"Zpráva: {zprava}\nTyp anomálie: kritická událost\nPočet výskytů: 36"},
    ],
    response_format={"type": "json_schema", "json_schema": schema},
)

vysledek = json.loads(odpoved.choices[0].message.content)
print("\nOdpověď modelu (JSON):")
print(json.dumps(vysledek, ensure_ascii=False, indent=2))
if odpoved.usage:
    print(f"\nSpotřeba: {odpoved.usage.prompt_tokens} vstupních a {odpoved.usage.completion_tokens} výstupních tokenů.")
print("\nTest proběhl úspěšně.")
