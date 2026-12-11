# Kochbuch – Home Assistant Integration

Sammelt Rezepte aus Instagram-Reels. Link rein, Caption wird gelesen und als Rezept gespeichert.

## Installation
1. Ordner `custom_components/recipe_book` nach `<config>/custom_components/` kopieren.
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Kochbuch**.
4. In der Seitenleiste erscheint **Kochbuch**.

## Services
| Service | Zweck |
|---|---|
| `recipe_book.add_from_instagram` | `url`, optional `tags` – liest die Caption und legt das Rezept an |
| `recipe_book.add_recipe` | `caption`, optional `title`, `source_url`, `tags` – manuell, ohne Instagram |
| `recipe_book.delete_recipe` | `recipe_id` |

Beide `add_*`-Services liefern das angelegte Rezept als Response zurück. Zusätzlich gibt es die Events
`recipe_book_recipe_added` / `recipe_book_recipe_deleted` und den Sensor `sensor.kochbuch_rezepte`
(Anzahl, Attribut `titles`). Gespeichert wird in `.storage/recipe_book.recipes`.

## Wichtige Einschränkung
Es gibt keine offizielle Instagram-API für fremde Captions. Die Integration liest öffentliche Reels ohne Login
über die Embed-Seite bzw. `og:description`. Das funktioniert bei öffentlichen Inhalten meist, kann aber
von Instagram jederzeit geändert oder blockiert werden (Rate-Limits, Login-Wall, private Accounts). Dann hilft
`add_recipe` bzw. das Textfeld im Panel. Nutze es nur für private Zwecke und beachte die Instagram-Nutzungsbedingungen.

## Rezept-Erkennung
Titel = erste Zeile, Hashtags werden zu Tags. Abschnitte mit „Zutaten/Ingredients“ und „Zubereitung/Anleitung/Instructions“
werden getrennt. Ohne diese Überschriften bleibt der Text vollständig als Beschreibung/Caption erhalten.
