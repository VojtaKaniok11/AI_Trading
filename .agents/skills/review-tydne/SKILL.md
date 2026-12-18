---
name: review-tydne
description: Páteční týdenní review. Analytik a Kritik projdou celý týden a dodají stručné hodnocení a návrhy lekcí; z nich a z journalu budík složí shrnuti.html.
---

# /review-tydne

Tabulky, grafy, čísla a spotřebu skládá budík sám (`budik/shrnuti.py`). Ty dodáš jen slovní hodnocení. Žádný další soubor s přehledem nevytvářej.

1. Načti `journal/<den>/` za pondělí až pátek (`plan.json`, `review.json`, složky buzení) a `knowledge/navrhy-lekci.md`.
2. **analytik**: nejvýš 3 chyby procesu v týdnu a co by pomohlo.
3. **kritik**: byla jeho rozhodnutí konzistentní? Zamítl něco, co bylo podle strategie správně (a naopak)?
4. Zapiš `journal/<dnes>/tyden.json`, stručně, každá položka jedna věta:
   ```json
   {"co_se_nepovedlo": ["…"], "kritik": "1–2 věty", "navrhy_lekci": ["…"]}
   ```
5. Stejné návrhy lekcí přidej do `knowledge/navrhy-lekci.md` ke schválení. Do `knowledge/lekce.md` zapisuj až na pokyn člověka.
