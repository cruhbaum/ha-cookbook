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
| `recipe_book.add_from_instagram` | `url`, optional `servings`, `tags` – liest die Caption und legt das Rezept an |
| `recipe_book.add_recipe` | `caption`, optional `title`, `servings`, `source_url`, `tags` – manuell, ohne Instagram |
| `recipe_book.update_recipe` | `recipe_id`, optional `title`, `description`, `servings`, `ingredients`, `instructions`, `tags` – nur angegebene Felder werden überschrieben |
| `recipe_book.add_to_todo` | `recipe_id`, `entity_id` (z. B. `todo.shopping_list`), optional `servings`, `indexes` |
| `recipe_book.delete_recipe` | `recipe_id` |

Beide `add_*`-Services und `add_to_todo` liefern eine Response zurück. Zusätzlich gibt es die Events
`recipe_book_recipe_added` / `recipe_book_recipe_deleted` und den Sensor `sensor.kochbuch_rezepte`
(Anzahl, Attribut `titles`). Gespeichert wird in `.storage/recipe_book.recipes`.

## Rezepte bearbeiten
Im Panel öffnet „Bearbeiten“ ein Formular für Titel, Portionen, Beschreibung, Zutaten (eine pro Zeile), Zubereitung (ein Schritt pro Zeile) und Tags.
Das ist auch hilfreich, wenn die automatische Erkennung die Caption nicht sauber getrennt hat.

## Portionen
Pro Rezept gibt es eine Basis-Portionszahl. Sie wird beim Anlegen angegeben. Fehlt die Angabe, wird sie aus
der Caption erkannt („für 4 Portionen“, „serves 6“), sonst gelten 4. Im Panel ändert der Stepper (− / +) die
Portionen, die Zutatenmengen werden umgerechnet (auch Brüche wie ½ oder 1 1/2 und Bereiche wie 2-3).
Zutaten ohne führende Zahl („Salz“) bleiben unverändert. „Ändern“ setzt die Basis-Portionen neu, ohne die Mengen anzufassen.

## To-do-Liste
Im Panel wählst du eine To-do-Liste (z. B. die Einkaufsliste), hakst die benötigten Zutaten ab und überträgst sie
mit einem Klick, bereits umgerechnet auf die eingestellte Portionszahl. Per Automation:

```yaml
action: recipe_book.add_to_todo
data:
  recipe_id: "<id>"
  entity_id: todo.shopping_list
  servings: 6
  indexes: [0, 1, 3]   # optional: nur diese Zutaten (Zählung ab 0)
```

## Wichtige Einschränkung
Es gibt keine offizielle Instagram-API für fremde Captions. Die Integration liest öffentliche Reels ohne Login
zuerst mit yt-dlp (wird automatisch installiert), danach über die Embed-Seite bzw. `og:description`. Das funktioniert bei öffentlichen Inhalten meist, kann aber
von Instagram jederzeit geändert oder blockiert werden (Rate-Limits, Login-Wall, private Accounts). Dann hilft
`add_recipe` bzw. das Textfeld im Panel. Nutze es nur für private Zwecke und beachte die Instagram-Nutzungsbedingungen.

## Rezept-Erkennung
Titel = erste Zeile, Hashtags werden zu Tags. Abschnitte mit „Zutaten/Ingredients“ und „Zubereitung/Anleitung/Instructions“
werden getrennt. Ohne diese Überschriften bleibt der Text vollständig als Beschreibung/Caption erhalten.
