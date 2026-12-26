# Domus

**Haushalts-App für alle Mitglieder eines Haushalts: gemeinsame Ausgaben und Fixkosten,
Kalender mit Essensplan, Rezepte, Einkaufsliste, Vorrat, Putzplan, ein Board für gemeinsame Momente
und ein KI-Assistent, der Rezepte aus Fotos ausliest.**
Läuft im Browser und auf dem Handy, wird selbst gehostet (Raspberry Pi), Anmeldung ausschließlich
per **Passkey**: ohne Passwörter.

> Dieses Repository ist das **öffentliche Schaufenster** des Projekts. Der vollständige Quellcode
> liegt in einem privaten Repository; hier finden sich Architektur, Designentscheidungen,
> Screenshots und ausgewählte Code-Auszüge. **Einblick in den vollständigen Code gebe ich gern
> auf Anfrage**, z. B. im Rahmen eines Bewerbungsgesprächs.

<p align="center">
  <img src="docs/screenshots/desktop-start.png" alt="Startseite von Domus am Desktop" width="68%">
  <img src="docs/screenshots/mobile-start.png" alt="Startseite von Domus auf dem Handy" width="22%">
</p>

## Funktionen

**Finanzen**

- **Ausgaben erfassen:** Kassenzettel im Stapel abtippen, mit persönlichen Anteilen einzelner
  Personen; der Rest wird Cent-genau auf alle aufgeteilt. Neue Geschäfte entstehen beim Tippen.
- **Wer schuldet wem?** Aus allen Einkäufen berechnet Domus die minimale Anzahl an Überweisungen;
  ein Klick auf „Ausgeglichen“ verbucht die Zahlung.
- **Fixkosten:** Miete, Strom, Rundfunkbeitrag mit individuellen Anteilen, monatlich, alle _n_
  Monate oder in festen Kalendermonaten; jedes Mitglied bestätigt seine Überweisung an den Zahler.
- **Startseite:** offene Schulden, Kennzahlen mit Vormonatsvergleich, Kosten pro Person,
  Ringdiagramme nach Geschäft und die Mahlzeiten der Woche.

**Planen und Organisieren**

- **Kalender:** Tag, Woche, Monat und Jahr; Termine mit Wiederholungen (täglich bis jährlich,
  mit Ende nach Datum oder Anzahl), Änderungen für „nur diesen“, „diesen und alle folgenden“ oder
  „alle“ Termine, Zuordnung zu Personen in deren Farbe. Als **ICS-Abo** in jeder Kalender-App
  (Handy, Thunderbird, Outlook) einbindbar.
- **Essensplan:** Mahlzeiten mit oder ohne Rezept direkt im Kalender planen, dazu eine kompakte
  Wochenansicht.
- **Rezepte:** Zutatentabelle mit Mengen und Einheiten, Portionen umrechnen, Schritt-für-Schritt-
  Zubereitung, bis zu fünf Bilder. Unbekannte Zutaten werden beim Tippen angelegt, ihre übliche
  Einheit merkt sich Domus.
- **Einkaufsliste:** Schnelleingabe („1,5 kg Kartoffeln“), sortiert nach Abteilungen in der
  Reihenfolge des eigenen Supermarkts, Zutaten der geplanten Mahlzeiten mit einem Klick
  übernehmen (gleiche Zutaten werden zusammengerechnet). Änderungen erscheinen **sofort auf allen
  Geräten**: ideal, wenn zwei Personen gleichzeitig einkaufen.
- **Vorrat:** Was ist noch im Haus? Abgehakte Einkäufe kommen dazu, mit einem Verbrauch
  („1 Pck. reicht 1 Woche“) nimmt der Bestand von selbst ab, und Zutaten geplanter Mahlzeiten
  werden abgezogen.
- **Assistent:** Fotos oder Text eines Rezepts in den Chat schicken; der Assistent liest Zutaten
  und Schritte aus, geprüft und gespeichert wird im Rezept-Editor.
- **Putzplan:** wiederkehrende Aufgaben, fest einer Person zugeordnet oder reihum wechselnd,
  abhaken pro Termin, überfällige Aufgaben oben; erscheinen auch im Kalender.
- **Momente:** ein digitales Board für gemeinsame Erlebnisse (z. B. die WG-Party) mit Text und
  bis zu fünf Bildern.

**Haushalt**

- **Mitglieder** sind zunächst nur Namen und werden später per Einladungslink mit einem eigenen
  Passkey-Konto verknüpft. Jede Person wählt ihre **Farbe** frei aus dem RGB-Farbraum.
- **Mehrere Haushalte** pro Konto (z. B. WG und Familie), mit Wechsel in der Seitenleiste; die
  Anzahl ist pro Konto begrenzbar, als Grundlage für spätere Lizenzen.
- **Löschen mit Netz:** Ein gelöschter Haushalt bleibt 30 Tage wiederherstellbar und wird erst
  dann samt Bildern endgültig entfernt.

→ Fachlogik im Detail: [Finanzen](docs/finanzen.md) · [Planen und Organisieren](docs/planung.md)

## Technik

| Bereich    | Technik                                                                     |
| ---------- | --------------------------------------------------------------------------- |
| Backend    | Python 3.14, FastAPI, SQLAlchemy 2, Alembic, Pydantic, uv                   |
| Datenbank  | PostgreSQL 18                                                               |
| Frontend   | React 19, TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query, FullCalendar |
| API-Client | aus der OpenAPI-Spezifikation generierte TypeScript-Typen (`openapi-fetch`) |
| Auth       | WebAuthn / Passkeys (`py_webauthn`), serverseitige Sessions                 |
| Kalender   | `python-dateutil` (Wiederholungsregeln), `icalendar` (ICS-Abo)              |
| Bilder     | Pillow, `pi-heif` (iPhone-Fotos): WebP in zwei Größen, Metadaten entfernt   |
| KI         | Claude API (Anthropic) mit strukturierten Antworten                         |
| Live       | Server-Sent Events                                                          |
| Qualität   | pytest, Vitest + Testing Library, Ruff, oxlint, Prettier                    |
| Betrieb    | Docker Compose auf einem Raspberry Pi (ARM64), Caddy, Tailscale Funnel      |

## Highlights

- **Saubere Geldbeträge:** alles in ganzen Cent, Aufteilung ohne Rundungsverluste, Prüfungen
  doppelt abgesichert (Pydantic + `CHECK`-Constraints in PostgreSQL). Bestätigte Fixkosten
  speichern ihren damaligen Betrag, damit spätere Preisänderungen die Historie nicht verfälschen.
  → [Fachlogik](docs/finanzen.md)
- **Minimale Überweisungen:** Salden aller Mitglieder werden per Greedy-Verfahren mit höchstens
  _n − 1_ Überweisungen ausgeglichen. → [Code](code/backend/services/dashboard.py)
- **Wiederholungen, die Sommerzeit überstehen:** Serien werden in der Ortszeit ihrer Zeitzone
  berechnet (der Termin um 19 Uhr bleibt um 19 Uhr), Ausnahmen hängen an einem stabilen
  Schlüssel pro Termin, und „ab hier ändern“ teilt eine Serie sauber in zwei.
  → [Code](code/backend/services/recurrence.py) · [Tests](code/backend/tests/test_recurrence.py)
- **Kalender-Abo nach RFC 5545:** Serien gehen als `RRULE` mit `EXDATE` und `RECURRENCE-ID`
  hinaus, inklusive `VTIMEZONE`; der geheime Abo-Link wird nur als Hash gespeichert.
  → [Code](code/backend/services/calendar_feed.py)
- **Live-Updates ohne Polling:** Ändert jemand die Einkaufsliste, schickt der Server allen offenen
  Geräten des Haushalts ein Server-Sent Event; ein Herzschlag erkennt halbtote Verbindungen.
  → [Broker](code/backend/core/events.py) · [Tests](code/backend/tests/test_live_updates.py)
- **KI mit klaren Grenzen:** Das Modell antwortet in einem festen Schema, sein Vorschlag wird mit
  den Zutaten des Haushalts abgeglichen, unsicher Gelesenes markiert und nichts ohne Prüfung
  gespeichert. Ein Tageslimit pro Haushalt deckelt die Kosten.
  → [Service](code/backend/services/assistant.py) · [Limit](code/backend/services/assistant_usage.py)
- **Vorrat, der mitrechnet:** Gespeichert werden nur Zählung und Verbrauch, der aktuelle Bestand
  wird daraus berechnet. Einheiten lassen sich pro Artikel umrechnen (1 Pck. = 1 l).
  → [Code](code/backend/services/pantry.py)
- **Eingabe, die mitdenkt:** „2 Pck. Butter“ oder „1,5 kg Mehl“ wird in Menge, Einheit und
  Artikel zerlegt; die Abteilung merkt sich Domus pro Artikel. Auswahlfelder legen Unbekanntes
  beim Tippen an, ohne Rückfrage. → [Parser](code/frontend/units.ts) ·
  [Auswahlfeld](code/frontend/CreatablePicker.tsx)
- **Passkey-only-Authentifizierung:** Registrierung nur per Einladungslink, Anmeldung ohne
  Benutzername (Discoverable Credentials), mehrere Passkeys pro Person, Kontowiederherstellung
  über einmalige, zeitlich begrenzte Links per CLI. → [Details](docs/authentifizierung.md)
- **Echte End-to-End-Tests der Passkey-Abläufe:** ein selbst geschriebener
  [Software-Authenticator](code/backend/tests/softauthn.py) erzeugt kryptografisch gültige
  WebAuthn-Antworten, die das Backend genauso prüft wie die eines echten Geräts.
- **Sicherheit by Design:** Tokens und Session-IDs werden nur als SHA-256-Hash gespeichert,
  Challenges sind einmalig verwendbar, Cookies `HttpOnly` + `SameSite=Lax`, Prüfung von
  Origin und RP-ID; jede Anfrage ist auf den aktiven Haushalt beschränkt (per Test abgesichert).
  Hochgeladene Bilder werden neu kodiert, EXIF-Daten (z. B. GPS) entfernt.
- **Typsicherheit über die API-Grenze hinweg:** Das Frontend nutzt Typen, die direkt aus der
  OpenAPI-Spezifikation des Backends erzeugt werden.
- **Eigene, barrierearme Komponenten:** Ringdiagramme als SVG ohne Chart-Bibliothek, ein
  Farbwähler mit Sättigungsfeld, Farbton-Regler sowie Hex- und RGB-Eingabe; Hell-/Dunkelmodus.
  → [DonutChart.tsx](code/frontend/DonutChart.tsx) ·
  [ColorPicker.tsx](code/frontend/ColorPicker.tsx)
- **Mobile first:** Sidebar am Desktop, ausklappbares Menü am Handy, Dialoge auf Basis von
  `<dialog>`, Safe-Area-Unterstützung, breite Tabellen mit fester Aktionsspalte.
- **Lizenz-Compliance automatisiert:** Jeder Build prüft die Lizenzen aller Abhängigkeiten und
  erzeugt die Lizenzhinweise (`THIRD_PARTY_LICENSES.txt`) automatisch.
  → [Skript](code/scripts/licenses.sh)
- **Getestet:** 145 Backend-Tests gegen eine echte PostgreSQL-Datenbank, 92 Frontend-Tests mit
  Vitest und Testing Library.

## Screenshots

Alle Screenshots zeigen fiktive Demodaten.

**Startseite**, hell und dunkel:

| Hell                                                                                     | Dunkel                                                                                          |
| ---------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| <img src="docs/screenshots/desktop-start.png" alt="Startseite im Hellmodus" width="420"> | <img src="docs/screenshots/desktop-start-dark.png" alt="Startseite im Dunkelmodus" width="420"> |

**Kalender und Essensplan:**

| Woche                                                                                             | Monat                                                                                          | Neuer Termin                                                                                                    |
| ------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| <img src="docs/screenshots/desktop-calendar.png" alt="Kalender in der Wochenansicht" width="280"> | <img src="docs/screenshots/desktop-calendar-month.png" alt="Kalender im Monat" width="280">    | <img src="docs/screenshots/desktop-event-dialog.png" alt="Dialog für einen wiederkehrenden Termin" width="280"> |
| **Essensplan**                                                                                    | **Rezepte**                                                                                    | **Rezept**                                                                                                      |
| <img src="docs/screenshots/desktop-mealplan.png" alt="Essensplan der Woche" width="280">          | <img src="docs/screenshots/desktop-recipes.png" alt="Rezeptübersicht mit Bildern" width="280"> | <img src="docs/screenshots/desktop-recipe.png" alt="Rezept mit Zutaten und Zubereitung" width="280">            |

**Einkaufen, Putzen, Momente:**

| Einkaufsliste                                                                                      | Putzplan                                                                                | Momente                                                                               |
| -------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| <img src="docs/screenshots/desktop-shopping.png" alt="Einkaufsliste nach Abteilungen" width="280"> | <img src="docs/screenshots/desktop-chores.png" alt="Putzplan mit Aufgaben" width="280"> | <img src="docs/screenshots/desktop-moments.png" alt="Board mit Momenten" width="280"> |

**Assistent und Vorrat:**

| Assistent | Vorrat |
| --------- | ------ |
| <img src="docs/screenshots/desktop-assistant.png" alt="Assistent liest ein Rezept aus einem Foto" width="420"> | <img src="docs/screenshots/desktop-pantry.png" alt="Vorrat mit Füllständen" width="420"> |

**Ausgaben und Fixkosten:**

| Ausgaben-Liste                                                                           | Kassenzettel erfassen                                                                                      | Fixkosten                                                                                             |
| ---------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| <img src="docs/screenshots/desktop-expenses.png" alt="Liste aller Ausgaben" width="280"> | <img src="docs/screenshots/desktop-expense-modal.png" alt="Dialog zum Erfassen einer Ausgabe" width="280"> | <img src="docs/screenshots/desktop-fixed-costs.png" alt="Fixkosten und offene Zahlungen" width="280"> |

**Auf dem Handy:**

| Menü                                                                                         | Einkaufsliste                                                                                  | Putzplan                                                                                | Essensplan                                                                                  |
| -------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| <img src="docs/screenshots/mobile-menu.png" alt="Geöffnetes Menü auf dem Handy" width="180"> | <img src="docs/screenshots/mobile-shopping.png" alt="Einkaufsliste auf dem Handy" width="180"> | <img src="docs/screenshots/mobile-chores.png" alt="Putzplan auf dem Handy" width="180"> | <img src="docs/screenshots/mobile-mealplan.png" alt="Essensplan auf dem Handy" width="180"> |

**Personenfarbe wählen** und **API-Dokumentation** (automatisch aus dem Code erzeugt, OpenAPI 3.1):

| Farbwähler                                                                                                    | API-Dokumentation                                                                                  |
| ------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| <img src="docs/screenshots/desktop-color-picker.png" alt="Farbwähler für die Farbe einer Person" width="420"> | <img src="docs/screenshots/api-docs.png" alt="Automatisch erzeugte API-Dokumentation" width="420"> |

## Inhalt dieses Repositorys

| Pfad                                                   | Inhalt                                                                 |
| ------------------------------------------------------ | ---------------------------------------------------------------------- |
| [docs/finanzen.md](docs/finanzen.md)                   | Ausgaben, Abrechnung, Fixkosten und Startseite im Detail               |
| [docs/planung.md](docs/planung.md)                     | Kalender, Essensplan, Rezepte, Assistent, Einkaufsliste, Vorrat, Putzplan |
| [docs/architektur.md](docs/architektur.md)             | Aufbau, Komponenten, Datenmodell, Bilder, Live-Updates, Betrieb        |
| [docs/authentifizierung.md](docs/authentifizierung.md) | Passkey-Abläufe mit Sequenzdiagrammen                                  |
| [docs/entscheidungen.md](docs/entscheidungen.md)       | Wichtige Designentscheidungen und ihre Begründung                      |
| [code/](code/)                                         | Ausgewählte Code-Auszüge aus dem privaten Repository                   |
| [docs/screenshots/](docs/screenshots/)                 | Screenshots                                                            |

## Projektstand

| Bereich                                         | Stand                       |
| ----------------------------------------------- | --------------------------- |
| Projektgerüst, Docker-Setup, Tests              | ✅ fertig                   |
| Passkey-Authentifizierung mit Einladungen       | ✅ fertig, im Betrieb aktiv |
| Haushalt, Mitglieder, Farben, mehrere Haushalte | ✅ fertig                   |
| Ausgaben, Ausgleich, Fixkosten, Startseite      | ✅ fertig                   |
| Kalender mit Wiederholungen und ICS-Abo         | ✅ fertig                   |
| Rezepte und Essensplan                          | ✅ fertig                   |
| Einkaufsliste mit Abteilungen und Live-Updates  | ✅ fertig                   |
| Putzplan                                        | ✅ fertig                   |
| Momente                                         | ✅ fertig                   |
| Betrieb auf dem Raspberry Pi mit HTTPS          | ✅ in Benutzung             |
| Vorrat mit Verbrauch und Umrechnung             | ✅ fertig                   |
| KI-Assistent für Rezepte                        | ✅ fertig                   |
| PWA mit Push-Benachrichtigungen                 | 🔜 geplant                  |
| Lizenzen und Abos                               | 🔜 geplant                  |

## Entwicklung

Domus entsteht mit Unterstützung von [Claude Code](https://claude.com/claude-code)
(KI-Assistent). Anforderungen, Architektur- und Technologieentscheidungen, Lizenz- und
Sicherheitskonzept sowie das Review des Codes liegen bei mir.

## Lizenz

Copyright © 2026 Tobias Bittermann. **Nicht Open Source.** Die Inhalte dieses Repositorys stehen
unter der [PolyForm Free Trial License 1.0.0](LICENSE) und dienen ausschließlich der Ansicht und
Bewertung.
