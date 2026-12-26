# Ausgaben, Abrechnung und Fixkosten

Der erste fachliche Bereich von Domus: Wer im Haushalt hat was bezahlt, wer schuldet wem wie viel,
und welche monatlichen Fixkosten sind noch offen?

<img src="screenshots/desktop-start.png" alt="Startseite mit Schulden, Kennzahlen, Kosten pro Person und Diagrammen" width="720">

## Begriffe

| Begriff                 | Bedeutung                                                                                            |
| ----------------------- | ---------------------------------------------------------------------------------------------------- |
| **Mitglied**            | Eine Person im Haushalt. Existiert unabhängig von einem Login-Konto (siehe unten).                   |
| **Geschäft**            | Wo eingekauft wurde (Rewe, Aldi, Wochenmarkt …), je Haushalt eindeutig.                              |
| **Ausgabe**             | Ein Kassenzettel: Geschäft, Käufer, Betrag, Buchungsdatum.                                           |
| **Persönlicher Anteil** | Teil eines Kassenzettels, der nur einer Person gehört (z. B. ihr Shampoo).                           |
| **Ausgleich**           | Eine Überweisung zwischen zwei Mitgliedern, die Einkaufsschulden begleicht.                          |
| **Fixkosten**           | Monatliche Kosten (Miete, Strom), die ein Mitglied komplett überweist und die anderen ihm erstatten. |

## Ausgaben erfassen

<img src="screenshots/desktop-expense-modal.png" alt="Dialog zum Erfassen eines Kassenzettels mit persönlichen Anteilen" width="640">

Der Dialog ist auf das Abtippen eines **Stapels von Kassenzetteln** ausgelegt: Nach dem Speichern
erscheint der Zettel als Zusammenfassung, und ein leeres Formular für den nächsten öffnet sich.
Käufer und Datum bleiben dabei stehen, weil sie sich innerhalb eines Stapels selten ändern.

Ein Kassenzettel wird so aufgeteilt:

```
20,00 € bei Rewe, bezahlt von Anna
  − 3,00 € persönlicher Anteil Anna
  − 10,00 € persönlicher Anteil Ben
  = 7,00 € geteilt → je 2,33 € (Anna 2,34 €, Ben 2,33 €, Clara 2,33 €)
```

- Beträge werden durchgehend als **ganze Cent** (`int`) gespeichert und gerechnet, nie als
  Gleitkommazahl.
- Beim Aufteilen geht **kein Cent verloren**: `split_evenly(701, 2) == [351, 350]`.
- **Pfand:** Der Betrag darf null oder negativ sein, und persönliche Anteile dürfen ihn
  übersteigen. Der negative Rest wird allen zu gleichen Teilen gutgeschrieben. Anteile selbst sind
  immer positiv (Pydantic und `CHECK amount_cents > 0`).
- Preis und Anteile nehmen auch **Rechnungen** wie `4+8` an.
- Wer **später einzieht**, erbt keine alten Kosten: Der geteilte Betrag wird nur unter den
  Mitgliedern aufgeteilt, die beim Erfassen schon im Haushalt waren.
- Das **Geschäft** wird getippt: Vorschläge erscheinen beim Schreiben, ein neues Geschäft wird
  ohne Rückfrage angelegt.
- Ausgaben und Ausgleichszahlungen lassen sich jederzeit **bearbeiten** (Klick auf die Zeile) **und
  löschen**.

## Wer schuldet wem? – minimale Überweisungen

Aus allen Ausgaben und Ausgleichszahlungen ergibt sich pro Mitglied ein **Saldo**: positiv, wenn
andere ihm Geld schulden, negativ, wenn es selbst schuldet. Statt jede einzelne Ausgabe paarweise
zu verrechnen, berechnet Domus daraus möglichst wenige Überweisungen:

```mermaid
flowchart LR
    E["Ausgaben<br/>(Käufer +Betrag,<br/>Verbraucher −Anteil)"] --> S["Saldo je Mitglied"]
    A["Ausgleichszahlungen"] --> S
    S --> G["Greedy:<br/>größter Schuldner zahlt<br/>an größten Gläubiger"]
    G --> T["Überweisungsvorschläge"]
```

```python
def minimal_transfers(balance: dict[uuid.UUID, int]) -> list[TransferOut]:
    """Greedy settlement: the largest debtor pays the largest creditor, and so on."""
```

Bei _n_ Mitgliedern entstehen höchstens _n − 1_ Überweisungen. Mit **„Ausgeglichen“** wird eine
Überweisung als Ausgleich gespeichert; der Saldo wird dadurch null, ohne dass Ausgaben verändert
oder gelöscht werden. Die Historie bleibt vollständig erhalten.
→ [Code](../code/backend/services/dashboard.py) · [Tests](../code/backend/tests/test_dashboard.py)

## Fixkosten

<img src="screenshots/desktop-fixed-costs.png" alt="Fixkosten mit offenen Zahlungen, Aufteilung pro Person und Monatsübersicht" width="720">

Typischer WG-Fall: Anna überweist die gesamte Miete an den Vermieter, Ben und Clara überweisen ihr
jeden Monat ihren Anteil. Domus bildet das so ab:

- Jede Fixkosten-Position hat einen **Zahler**, einen Betrag, einen Startmonat und
  **individuelle Anteile** pro Person (z. B. unterschiedlich große Zimmer).
- Der **Rhythmus** ist frei: monatlich, alle _n_ Monate ab dem Startmonat (vierteljährlich,
  jährlich im Dezember …) oder in ausgewählten Kalendermonaten, z. B. eine Versicherung im
  Februar und im November.
- Aus Startmonat, Rhythmus und Anteilen ergeben sich die **Fälligkeiten** pro Person und Monat –
  sie werden nicht gespeichert, sondern berechnet. Gespeichert wird nur die **Bestätigung** einer
  Überweisung.
- **Preisänderungen** (neuer Stromabschlag) gelten für alle offenen Monate; bereits bestätigte
  Monate behalten ihren damaligen Betrag, weil er bei der Bestätigung mitgespeichert wird.
- Bestätigte Überweisungen lassen sich korrigieren oder löschen; der Anteil gilt dann wieder als
  offen.

```mermaid
erDiagram
    FIXED_COST ||--o{ FIXED_COST_SHARE : "Anteile je Person"
    FIXED_COST ||--o{ FIXED_COST_PAYMENT : "bestätigte Monate"
    FIXED_COST {
        string name
        int amount_cents
        uuid payer_id
        date start_month "immer der 1."
        int interval_months "1 bis 120"
        smallint_array due_months "optional, z. B. 2,5,8,11"
    }
    FIXED_COST_SHARE {
        uuid member_id
        int amount_cents
    }
    FIXED_COST_PAYMENT {
        uuid member_id
        date month
        int amount_cents "Betrag zum Zeitpunkt der Bestätigung"
        datetime confirmed_at
    }
```

→ [Code](../code/backend/services/fixed_costs.py) · [Modell](../code/backend/models/fixed_costs.py)

## Startseite (Dashboard)

Ein einziger Endpunkt (`GET /api/dashboard`) liefert alles, was die Startseite braucht:

- **Wer schuldet wem?** getrennt nach Einkäufen (minimale Überweisungen) und offenen Fixkosten
- **Kennzahlen:** Ausgaben im Monat mit Vergleich zum Vormonat, Anzahl Einkäufe mit Durchschnitt,
  Fixkosten pro Monat und Person
- **Pro Person:** was jemand an der Kasse ausgelegt hat, sein tatsächlicher Anteil an Einkäufen
  und Fixkosten, Gesamtkosten
- **Zwei Ringdiagramme:** Einkäufe der letzten drei Monate nach Häufigkeit, Ausgaben des Monats
  nach Geschäft

Die Diagramme sind **ohne Chart-Bibliothek** als eigene SVG-Komponente gebaut
([DonutChart.tsx](../code/frontend/DonutChart.tsx)):

- Die Legende ist gleichzeitig Tabelle (Name, Wert, Anteil); die Zuordnung hängt nie allein an der
  Farbe, und das SVG hat eine vollständige Textbeschreibung für Screenreader.
- Ein Geschäft hat in **beiden Diagrammen dieselbe Farbe**; die sechs wichtigsten Geschäfte
  bekommen feste Farbplätze, der Rest wird zu „Sonstige“ zusammengefasst
  ([storeColors.ts](../code/frontend/storeColors.ts)).
- Die Farbpalette ist für Hell- und Dunkelmodus abgestimmt.

<img src="screenshots/desktop-start-dark.png" alt="Startseite im Dunkelmodus" width="720">

## Testabdeckung

Die Rechenlogik ist gegen eine echte PostgreSQL-Datenbank getestet, u. a.:

- das Beispiel vom Kassenzettel (persönliche Anteile + geteilter Rest)
- Cent-genaues Aufteilen und minimale Überweisungen
- Mitglieder, die später einziehen, zahlen nicht für alte Einkäufe
- Ausgleichszahlungen bringen den Saldo auf null
- Fixkosten: keine Fälligkeit für den Zahler selbst und vor dem Startmonat, Preisänderung behält
  bestätigte Beträge, Bestätigen, Korrigieren und Zurücknehmen, Intervalle und feste
  Kalendermonate
- Zugriff auf Daten eines fremden Haushalts wird abgelehnt

Im Frontend prüfen Tests mit Testing Library die Seiten aus Nutzersicht (Rollen, Beschriftungen,
Klicks) gegen ein simuliertes Backend.
