# Monitoring syslogů a detekce anomálií pro menší poskytovatele internetu

Open-source BI řešení, které z ručních exportů syslogů síťových prvků (routery MikroTik, správcovský systém ISPadmin) vytvoří přehled o dění v síti a upozorní na neobvyklé události. Nepotřebuje databázový server ani vlastní hardware – stačí běžný počítač s Pythonem a Grafanou.

Řešení vzniklo v rámci diplomové práce *Open-source BI řešení pro monitoring a detekci anomálií v syslozích poskytovatelů internetového připojení* (Vysoká škola ekonomická v Praze, Fakulta informatiky a statistiky, 2026).

![Hlavní dashboard – přehled](grafana/Screenshoty/01_prehled.png)

## Co řešení dělá

Zpracování probíhá dávkově v pěti krocích (`python spustit.py`):

1. **Načtení a čištění** – načte exporty ze složky `data/vstup` (Excel `.xls/.xlt/.xlsx` nebo CSV), odstraní nadbytečné řádky uživatelského rozhraní, převede záznamy do jednotného formátu a sloučí exporty do jedné historie.
2. **Šablony a agregace** – algoritmus [Drain3](https://github.com/logpai/Drain3) přiřadí každé zprávě šablonu (typ zprávy) a zprávy se sečtou po hodinách podle routeru a šablony.
3. **Detekce anomálií** – tři jednoduché a vysvětlitelné detektory:
   - **nový typ zprávy** – zpráva, jaká se v trénovacím období neobjevila, nebo známá zpráva v nové podobě (s novým slovem na proměnném místě šablony, např. „accept“ místo „reject“),
   - **neobvyklá četnost** – zpráva chodí mnohem častěji než obvykle (≥ 10 za hodinu, více než dvojnásobek průměru a průměr + 3σ),
   - **sledovaná událost** – zpráva, o které chce poskytovatel vědět vždy (např. restart routeru).
4. **Vyhodnocení jazykovým modelem** (volitelné) – ke každé anomálii doplní odhad závažnosti (nízká / střední / vysoká / kritická) a pravděpodobnou příčinu. Modelu se posílají jen maskované údaje (bez názvů routerů, IP a MAC adres). Výstup je pouze doporučení.
5. **Přehledy** – připraví souhrnné tabulky pro dashboardy a vyřadí z přehledů šum (z dat se nic nemaže):
   - **trvalý šum** – zpráva, která na stejném routeru chodí téměř nepřetržitě (najde se automaticky),
   - **známý šum** – zprávy, které poskytovatel v konfiguraci označí za běžné.

Výsledky se ukládají jako soubory CSV do `data/vystup` a zobrazují se ve dvou dashboardech v Grafaně:

- **Monitoring syslogů a anomálií** – přehled, analýza (anomálie po dnech, routery podle závažnosti, šablony) a detail (seznam anomálií, zprávy bez šumu),
- **Detail zařízení** – vše o jednom vybraném routeru.

## Požadavky

- Python 3.11 nebo novější (vyvíjeno na Pythonu 3.15, Windows)
- [Grafana OSS](https://grafana.com/grafana/download?edition=oss) s pluginem [Infinity](https://grafana.com/grafana/plugins/yesoreyeram-infinity-datasource/)
- volitelně účet [OpenAI API](https://platform.openai.com/) pro vyhodnocení jazykovým modelem

## Instalace

```
python -m pip install -r requirements.txt
```

Pro vyhodnocení jazykovým modelem zkopírujte `.env.example` jako `.env` a doplňte přístupový klíč. Skript `python test_api.py` ověří přístup a vypíše dostupné modely – vybraný model doplňte do `.env` jako `OPENAI_MODEL`. Soubor `.env` se nikdy nenahrává do repozitáře.

## Vyzkoušení na ukázkových datech

Složka `ukazka` obsahuje dva vymyšlené exporty (smyšlené routery a adresy z rozsahů pro dokumentaci). Zkopírujte je do `data/vstup` a spusťte zpracování:

```
copy ukazka\*.csv data\vstup\
python spustit.py --bez-ai
```

Řešení na nich najde 11 anomálií, mimo jiné stupňující se restarty jednoho routeru (1, 3 a 12 za den), tři nové typy zpráv a krátký nápor neúspěšných přihlášení. Ukázková data lze znovu vytvořit skriptem `python ukazka/vytvor_ukazku.py`.

## Spuštění na vlastních datech

1. Uložte exporty syslogů do složky `data/vstup`. Exporty se hromadí, při každém spuštění se zpracuje celá historie; shodné exporty (např. tentýž export v Excelu i CSV) se rozpoznají a zpracují jen jednou.
2. Spusťte zpracování:
   ```
   python spustit.py            # celé zpracování včetně jazykového modelu
   python spustit.py --bez-ai   # bez jazykového modelu
   ```
   Jazykový model vyhodnocuje jen anomálie, které ještě vyhodnoceny nebyly (odpovědi se ukládají do mezipaměti), takže opakované spuštění nic nestojí.

Exporty je potřeba stahovat dříve, než je správcovský systém smaže, jinak v datech vzniknou mezery.

## Dashboardy v Grafaně

1. Nainstalujte Grafanu OSS a v ní plugin **Infinity** (Administration → Plugins).
2. Vytvořte zdroj dat typu **Infinity** (Connections → Data sources). Pole *Base URL* nechte prázdné.
3. Zpřístupněte výstupní soubory – v novém okně příkazového řádku ve složce `data/vystup` spusťte:
   ```
   cd data\vystup
   python -m http.server 8000 --bind 127.0.0.1
   ```
   > **Pozor:** server spouštějte vždy ve složce `data/vystup`. Spuštěný v kořenové složce řešení by zpřístupnil i soubor `.env` s přístupovým klíčem. Parametr `--bind 127.0.0.1` omezuje přístup jen na tento počítač.
4. Importujte oba dashboardy ze složky `grafana` (Dashboards → New → Import) a při importu vyberte zdroj dat Infinity.
5. Po každém novém zpracování stačí dashboard obnovit (F5).

| Detail – seznam anomálií | Detail zařízení |
|---|---|
| ![Seznam anomálií](grafana/Screenshoty/03_detail_seznam_anomalii.png) | ![Detail zařízení](grafana/Screenshoty/04_detail_zarizeni_router_140.png) |

## Konfigurace

Všechna nastavení jsou v souboru `konfigurace.py`:

| Nastavení | Význam |
|---|---|
| `SLOUPCE`, `FORMAT_CASU`, `CASOVA_ZONA` | mapování sloupců exportu na jednotný formát, formát času, časová zóna |
| `ZPRAVY_PO_STARTU` | zprávy, které router zapisuje hned po startu (např. o restartu); místo jejich neseřízeného času z routeru se použije čas vložení |
| `POCET_TRENOVACICH_EXPORTU` | kolik prvních exportů tvoří trénovací období (běžný stav sítě) |
| `DRAIN_PODOBNOST`, `DRAIN_HLOUBKA`, `MASKOVANI` | nastavení Drain3 a maskování proměnných částí zpráv |
| `VARIANTY_MAX_SLOV` | proměnná místa šablon, na kterých se v trénovacím období střídalo nejvýše tolik slov, se hlídají kvůli novým variantám zpráv |
| `CETNOST_MIN_POCET`, `CETNOST_NASOBEK`, `CETNOST_SIGMA` | prahy detektoru neobvyklé četnosti |
| `SLEDOVANE_VZORY` | sledované události (regulární výrazy) |
| `ZNAMY_SUM` | známý šum (regulární výrazy) |
| `TRVALY_SUM_PODIL` | podíl hodin, od kterého se zpráva na routeru považuje za trvalý šum |
| `ANONYMIZOVAT_ROUTERY` | anonymizace pro ukázky (názvy routerů → „router ID n“, skrytí adres a jmen ve zprávách) |

Poskytovatel s jiným správcovským systémem upraví mapování sloupců, případně funkci `nacti_export` v `krok1_nacteni.py`. Ostatní kroky i dashboardy pracují už jen s jednotným formátem.

Pokud se jako nový typ zprávy opakovaně hlásí zpráva, která pro provoz nic neznamená, stačí ji doplnit do `ZNAMY_SUM`; zprávu, která předchází poruchám, lze naopak doplnit do `SLEDOVANE_VZORY`.

## Struktura repozitáře

| Soubor / složka | Obsah |
|---|---|
| `konfigurace.py` | všechna nastavení |
| `krok1_nacteni.py` … `krok5_prehledy.py` | jednotlivé kroky zpracování |
| `spustit.py` | spuštění všech kroků |
| `spolecne.py` | pomocné funkce |
| `test_api.py` | ověření přístupu k OpenAI API |
| `grafana/` | definice dashboardů (JSON) a ukázkové snímky |
| `ukazka/` | vymyšlená ukázková data a skript, který je vytváří |
| `data/vstup`, `data/vystup` | vstupní exporty a výstupy (do repozitáře se nenahrávají) |

## Licence

[MIT](LICENSE)
