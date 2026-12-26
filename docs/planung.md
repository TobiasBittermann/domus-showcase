# Planen und Organisieren

Kalender, Essensplan, Rezepte, Einkaufsliste, Vorrat, Putzplan und Momente: alles, was ein Haushalt
außer Geld organisieren muss. Wie bei den Finanzen hängen alle Daten am Haushalt; berechnet wird,
was sich berechnen lässt (einzelne Termine einer Serie, wer mit Putzen dran ist), gespeichert wird
nur, was jemand eingegeben hat.

## Kalender

<img src="screenshots/desktop-calendar.png" alt="Kalender in der Wochenansicht mit Terminen, Mahlzeiten und Aufgaben" width="720">

- **Ansichten:** Tag, Woche (Standard), Monat und Jahr, umgesetzt mit FullCalendar. In derselben
  Ansicht erscheinen Termine, geplante Mahlzeiten und Putzaufgaben, jeweils in der Farbe der
  zugeordneten Person; ein Personenfilter blendet den Rest aus.
- **Termine** sind ganztägig oder haben eine Uhrzeit, gehören optional zu einer oder mehreren
  Personen und speichern ihre **IANA-Zeitzone** (z. B. `Europe/Berlin`).
- **Ein Dialog für alles:** Über „+ Termin“ oder einen Klick in den Kalender entsteht wahlweise
  ein Termin, eine Mahlzeit oder eine Aufgabe.

### Wiederholungen

<img src="screenshots/desktop-event-dialog.png" alt="Dialog für einen Termin, der alle zwei Wochen wiederkehrt" width="560">

Eine Serie wird nicht als viele Einzeltermine gespeichert, sondern als **Regel**: Häufigkeit
(täglich, wöchentlich, monatlich, jährlich), Intervall („alle 2 Wochen“), Wochentage und
optional ein Ende nach Datum oder nach Anzahl. Beim Abfragen eines Zeitraums erzeugt das Backend
daraus die einzelnen Termine (`python-dateutil`).

```mermaid
flowchart LR
    E["Termin mit Regel<br/>FREQ=WEEKLY;INTERVAL=2"] --> X["Termine im<br/>abgefragten Zeitraum"]
    A["Ausnahmen<br/>(verschoben, geändert, gelöscht)"] --> X
    X --> UI["Kalender"]
    X --> ICS["ICS-Abo"]
```

- **Ortszeit statt UTC:** Die Regel wird in der Ortszeit der gespeicherten Zeitzone ausgewertet
  und erst danach in UTC umgerechnet. Ein wöchentlicher Termin um 19 Uhr bleibt so auch nach der
  Umstellung auf Sommerzeit um 19 Uhr, statt um eine Stunde zu wandern.
- **Ausnahmen** hängen an einem stabilen Schlüssel pro Termin: dem Datum (`20261211`) bei
  ganztägigen Terminen, sonst dem ursprünglichen Startzeitpunkt in UTC
  (`20261211T183000Z`). Auch ein verschobener Termin bleibt so eindeutig seiner Stelle in der
  Serie zugeordnet.
- **Drei Änderungsarten**, wie man sie aus Kalender-Apps kennt:
  - _Nur diesen Termin_ legt eine Ausnahme an.
  - _Diesen und alle folgenden_ beendet die alte Serie vor diesem Termin und beginnt eine neue.
    War die Serie nach Anzahl begrenzt, wird die Anzahl passend aufgeteilt.
  - _Alle Termine_ ändert die Serie selbst. Ausnahmen bleiben erhalten, solange sich Zeiten
    und Regel nicht ändern; sonst passen sie nicht mehr und entfallen.

→ [Code](../code/backend/services/recurrence.py) · [Tests](../code/backend/tests/test_recurrence.py)

### Kalender-Abo (ICS)

Jedes Mitglied kann sich einen **geheimen Abo-Link** erzeugen und ihn in Google Kalender, Apple
Kalender, Thunderbird oder Outlook einbinden. Der Feed folgt RFC 5545:

- Serien gehen als `RRULE` hinaus, gelöschte Termine als `EXDATE`, geänderte als eigener Eintrag
  mit `RECURRENCE-ID`. Jede Zeitzone wird als `VTIMEZONE` mitgeliefert.
- Mahlzeiten und Putzaufgaben (mit der Person, die dran ist) sind ebenfalls enthalten.
- Der Link gehört zu einer Person und enthält ein zufälliges Token; gespeichert wird nur dessen
  **SHA-256-Hash**. Ein neuer Link macht den alten sofort ungültig.

→ [Code](../code/backend/services/calendar_feed.py)

## Essensplan und Rezepte

<img src="screenshots/desktop-mealplan.png" alt="Essensplan der Woche mit Frühstück, Mittag- und Abendessen" width="720">

- **Mahlzeiten** (Frühstück, Mittagessen, Abendessen, Snack) gehören zu einem Tag und verweisen
  auf ein Rezept oder tragen nur einen Titel („Reste“). Wird ein Rezept gelöscht, behält die
  Mahlzeit seinen Namen.
- Die **Schnellansicht** zeigt eine Woche kompakt mit dem geplanten Essen pro Tag; die Mahlzeiten
  erscheinen außerdem im großen Kalender und auf der Startseite.
- **Rezepte** haben eine Zutatentabelle, eine Schritt-für-Schritt-Zubereitung und bis zu fünf
  Bilder. Mengen lassen sich auf eine andere Portionenzahl umrechnen.
- **Zutaten** sind eine Liste pro Haushalt. Unbekannte Zutaten werden beim Tippen ohne Rückfrage
  angelegt; die zuletzt verwendete Einheit merkt sich Domus und schlägt sie beim nächsten Rezept
  vor, sie bleibt aber änderbar.

## Assistent

<img src="screenshots/desktop-assistant.png" alt="Chat mit dem Foto eines Rezepts und dem ausgelesenen Vorschlag" width="720">

Rezepte abzutippen ist mühsam. Der Assistent liest sie aus bis zu fünf Fotos oder eingefügtem Text
aus und nimmt danach Änderungswünsche an („für 6 Personen“).

```mermaid
sequenceDiagram
    participant B as Browser
    participant API as Backend
    participant KI as Claude API
    B->>API: Unterhaltung + verkleinerte Fotos
    API->>API: Tageslimit prüfen, Anfrage zählen
    API->>KI: Fotos, Text, bekannte Zutaten
    KI-->>API: Antwort im festen Schema
    API->>API: begrenzen, mit Zutaten abgleichen
    API-->>B: Text + Rezeptvorschlag
    B->>B: im Rezept-Editor prüfen und speichern
```

- **Nur ein Vorschlag:** Gespeichert wird erst im Rezept-Editor. Neue Zutaten und unsicher
  Gelesenes sind markiert.
- **Bekannte Zutaten:** Das Modell erhält die Zutatenliste des Haushalts, damit „Zwiebeln“ und
  „Zwiebel“ nicht zwei Artikel werden.
- **Datenschutz:** Die Unterhaltung lebt nur im Browser. Der Server speichert je Anfrage nur
  Zeitpunkt, Person und Token-Verbrauch. Fotos und Texte gehen zum Auslesen an Anthropic, darauf
  weist die App hin.
- **Kosten:** Tageslimit pro Haushalt; ist das Modell nicht erreichbar, zählt die Anfrage nicht.

→ [Service](../code/backend/services/assistant.py) · [Limit](../code/backend/services/assistant_usage.py)

## Einkaufsliste

<img src="screenshots/desktop-shopping.png" alt="Einkaufsliste nach Abteilungen sortiert" width="720">

- **Schnelleingabe:** „1,5 kg Kartoffeln“, „2 Pck. Butter“ oder „Milch“ wird im Frontend in
  Menge, Einheit und Artikel zerlegt (deutsches Dezimalkomma, Abkürzungen wie „EL“, „Stk.“).
  → [Parser](../code/frontend/units.ts) · [Tests](../code/frontend/units.test.ts)
- **Abteilungen** in der Reihenfolge des eigenen Supermarkts, frei benenn- und sortierbar. Ordnet
  jemand „Hafermilch“ einmal dem Kühlregal zu, landet sie dort auch beim nächsten Mal.
- **Aus dem Essensplan übernehmen:** Die Zutaten der Mahlzeiten eines Zeitraums kommen auf die
  Liste. Gleiche Zutaten werden zusammengerechnet, auch über Einheiten einer Familie hinweg
  (500 g + 1 kg = 1,5 kg).
- **Live auf allen Geräten:** Jede Änderung schickt der Server per Server-Sent Event an alle
  offenen Geräte des Haushalts, die die Liste daraufhin neu laden. Ein Herzschlag alle 25 Sekunden
  hält die Verbindung durch Proxys offen; bleibt er aus, baut der Browser die Verbindung neu auf.
  → [Broker](../code/backend/core/events.py) · [Tests](../code/backend/tests/test_live_updates.py)
- **Ohne Hürden:** Abhaken mit einem Tipp, Löschen direkt in der Zeile, Bearbeiten per Dialog.

## Vorrat

<img src="screenshots/desktop-pantry.png" alt="Vorrat mit Füllständen und Reichweite" width="720">

- **Ein Artikelstamm:** Zutaten, Haushaltswaren und Sonstiges. Was auf die Einkaufsliste kommt, wird
  hier automatisch angelegt; Abhaken erhöht den Bestand.
- **Verbrauch:** Mit „1 Pck. reicht 1 Woche“ sinkt der Bestand von selbst. Gespeichert sind nur die
  letzte Zählung und die Rate, der aktuelle Wert wird berechnet.
- **Umrechnung pro Artikel:** g/kg und ml/l rechnet Domus immer um, eigene Regeln wie
  „1 Pck. = 1 l“ gelten in beide Richtungen.
- **Kochen:** Zutaten geplanter Rezepte werden in der Nacht nach dem Tag einmalig abgezogen,
  umgerechnet auf die geplanten Portionen.

→ [Code](../code/backend/services/pantry.py)

## Putzplan

<img src="screenshots/desktop-chores.png" alt="Putzplan mit überfälligen Aufgaben und der aktuellen Woche" width="720">

- Eine **Aufgabe** hat einen ersten Tag und optional eine Wiederholung, mit denselben Regeln wie
  Kalendertermine.
- Pro Aufgabe wählbar: **immer dieselbe Person** oder **reihum** in einer festgelegten
  Reihenfolge. Wer dran ist, wird aus der laufenden Nummer des Termins berechnet und nicht
  gespeichert; verlässt jemand den Haushalt, rückt die nächste Person nach.
- **Abhaken** gilt für genau einen Termin und speichert, wer es wann erledigt hat. Nicht
  erledigte Aufgaben der letzten Wochen stehen als „überfällig“ oben.

```mermaid
erDiagram
    CHORE ||--o{ CHORE_COMPLETION : "erledigte Termine"
    CHORE {
        string title
        date start_date
        jsonb recurrence "wie bei Terminen"
        uuid assignee_id "feste Person …"
        jsonb rotation "… oder Reihenfolge"
    }
    CHORE_COMPLETION {
        date occurrence_date
        uuid done_by_id
        timestamptz done_at
    }
```

## Momente

<img src="screenshots/desktop-moments.png" alt="Board mit Momenten als Karten mit Bildern" width="720">

Ein Board für gemeinsame Erlebnisse: Titel, Datum, Text und bis zu fünf Bilder pro Moment. Bilder
werden wie bei den Rezepten verarbeitet (siehe [Architektur](architektur.md#bilder)).

## Personenfarben

<img src="screenshots/desktop-color-picker.png" alt="Farbwähler mit Sättigungsfeld, Farbton-Regler und Hex-Eingabe" width="560">

Jede Person hat eine Farbe, die Kalender, Putzplan und Filter verwenden. Statt einer festen
Palette gibt es einen eigenen Farbwähler: Sättigungs-/Helligkeitsfeld, Farbton-Regler, Hex- und
RGB-Eingabe, mit Tastatur bedienbar. Intern rechnet er in HSV, damit der Farbton beim Ziehen nach
Schwarz oder Weiß nicht verloren geht.
→ [ColorPicker.tsx](../code/frontend/ColorPicker.tsx) · [color.ts](../code/frontend/color.ts)
