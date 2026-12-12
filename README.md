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
| `recipe_book.add_from_instagram` | `url`, optional `servings`, `tags`, `language`, `translate` – liest die Caption und legt das Rezept an |
| `recipe_book.add_recipe` | `caption`, optional `title`, `servings`, `source_url`, `tags`, `language`, `translate` – manuell, ohne Instagram |
| `recipe_book.update_recipe` | `recipe_id`, optional `title`, `description`, `servings`, `ingredients`, `instructions`, `tags` – nur angegebene Felder werden überschrieben |
| `recipe_book.add_to_todo` | `recipe_id`, `entity_id` (z. B. `todo.shopping_list`), optional `servings`, `indexes` |
| `recipe_book.translate_recipe` | `recipe_id`, optional `language` – übersetzt ein vorhandenes Rezept |
| `recipe_book.add_to_meal_plan` | `recipe_id`, optional `slot` (1–5), `servings` – erster freier Platz, oder der angegebene Platz wird ersetzt |
| `recipe_book.remove_from_meal_plan` | `slot` (1–5) |
| `recipe_book.clear_meal_plan` | leert den Wochenplan |
| `recipe_book.meal_plan_to_todo` | `entity_id` – alle Zutaten des Wochenplans auf eine To-do-Liste |
| `recipe_book.delete_recipe` | `recipe_id` |

Beide `add_*`-Services und `add_to_todo` liefern eine Response zurück. Zusätzlich gibt es die Events
`recipe_book_recipe_added` / `recipe_book_recipe_deleted` und den Sensor `sensor.kochbuch_rezepte`
(Anzahl, Attribut `titles`). Gespeichert wird in `.storage/recipe_book.recipes`.

## Rezepte bearbeiten
Im Panel öffnet „Bearbeiten“ ein Formular für Titel, Portionen, Beschreibung, Zutaten (eine pro Zeile), Zubereitung (ein Schritt pro Zeile) und Tags.
Das ist auch hilfreich, wenn die automatische Erkennung die Caption nicht sauber getrennt hat.

## Wochenplan
Das Panel hat zwei Reiter: **Rezepte** und **Wochenplan**. Der Plan hat 5 Plätze (Montag bis Freitag). Rezepte kommen mit
„Zum Wochenplan“ aus der Übersicht hinein (mit der dort eingestellten Portionszahl) oder per Auswahlfeld direkt im leeren Platz.
Im Plan lassen sich die Portionen je Rezept ändern, Einträge entfernen oder der ganze Plan leeren. Ein Klick auf den Titel springt zum
Rezept. „Zutaten auf To-do-Liste“ überträgt die Zutaten aller Rezepte, jeweils auf die Portionen des Plans umgerechnet
(gleiche Zutaten aus verschiedenen Rezepten werden nicht zusammengefasst). Wird ein Rezept gelöscht, verschwindet es auch aus dem Plan.
Der Sensor `sensor.kochbuch_rezepte` hat das Attribut `meal_plan` mit den Titeln der 5 Plätze (für Dashboards oder Automationen).

Die Anzahl der Plätze steht in `const.py` (`MEAL_PLAN_SLOTS`), die Tagesnamen in `www/panel.js` (`_renderPlan`).

## Automatische Übersetzung
Einrichtung: Einstellungen → Geräte & Dienste → Kochbuch → **Konfigurieren**. Dort wählst du den Dienst und ob neue Rezepte
automatisch übersetzt werden sollen.

| Dienst | Voraussetzung |
|---|---|
| KI-Aufgabe | Home Assistant 2025.8+ mit eingerichtetem KI-Anbieter (z. B. Claude, OpenAI, Gemini). Optional eine bestimmte AI-Task-Entität, sonst die bevorzugte |
| DeepL | API-Schlüssel (der kostenlose „Free“-Schlüssel endet auf `:fx`) |
| LibreTranslate | URL eines eigenen Servers oder eines öffentlichen Dienstes, ggf. API-Schlüssel |

**Zielsprache:** Im Panel wird die Sprache des angemeldeten Home-Assistant-Benutzers verwendet (Profil → Sprache).
Bei Services und Automationen gilt die Systemsprache, sofern du kein `language` angibst.
Übersetzt werden Titel, Beschreibung, Zutaten und Zubereitung (Tags nicht). Ist ein Rezept schon in der Zielsprache,
bleibt es unverändert. Der Originaltext bleibt gespeichert und lässt sich im Panel mit „Original anzeigen“ ansehen.
Schlägt die Übersetzung fehl, wird das Rezept trotzdem im Original gespeichert, die Karte zeigt eine Warnung,
und „Übersetzen“ startet einen neuen Versuch. Ein erneutes Übersetzen geht immer vom Original aus,
manuelle Änderungen an der Übersetzung werden dabei überschrieben.

**Datenschutz:** Für die Übersetzung wird der Rezepttext an den gewählten Dienst gesendet.
Mengen werden nur sprachlich übersetzt, nicht umgerechnet (z. B. cups → ml).

## Automatisches Aktualisieren
Bei jeder Änderung (auch durch Automationen oder andere Geräte) sendet die Integration das Event `recipe_book_updated`.
Das Panel lädt sich daraufhin selbst neu. Wenn du gerade ein Rezept bearbeitest, wartet es damit, bis du speicherst oder abbrichst.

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
