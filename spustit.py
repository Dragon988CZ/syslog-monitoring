"""
Spustí celé zpracování:  python spustit.py
Bez jazykového modelu:   python spustit.py --bez-ai

Krok 1 – načtení a vyčištění exportů
Krok 2 – šablony (Drain3) a agregace
Krok 3 – detekce anomálií
Krok 4 – vyhodnocení anomálií jazykovým modelem (OpenAI API)
Krok 5 – přehledy pro dashboard v Grafaně
"""
import sys
import time

import konfigurace as K
import krok1_nacteni
import krok2_sablony
import krok3_detekce
import krok4_vyhodnoceni
import krok5_prehledy
from spolecne import uloz_csv

if __name__ == "__main__":
    start = time.time()
    print("Krok 1 – načítání exportů:")
    uloz_csv(krok1_nacteni.nacti_vse(), "zpravy.csv")
    krok2_sablony.main()
    krok3_detekce.main()
    if "--bez-ai" in sys.argv:
        print("Krok 4 – přeskočen (--bez-ai).")
    else:
        krok4_vyhodnoceni.main()
    krok5_prehledy.main()
    print(f"Hotovo za {time.time() - start:.0f} s. Výstupy jsou ve složce {K.VYSTUP}")
