# Architektur

## Überblick

```mermaid
flowchart LR
    subgraph Client["Browser / Handy"]
        UI["React-App<br/>(TypeScript, Vite)"]
    end

    Funnel["Tailscale Funnel<br/>(HTTPS-Zertifikat)"]

    subgraph Server["Docker Compose (Raspberry Pi)"]
        TS["Tailscale-Container"]
        Proxy["Caddy<br/>(Entwicklung: Vite-Proxy)"]
        API["FastAPI-Backend<br/>(Python 3.14)"]
        DB[("PostgreSQL 18")]
        Media[("Bilder<br/>(Docker-Volume)")]
    end

    Cal["Kalender-Apps"]
    AI["Claude API<br/>(Anthropic)"]

    UI -- "HTTPS, eine Origin" --> Funnel --> TS --> Proxy
    Cal -- "ICS-Abo" --> Funnel
    Proxy -- "/api/*" --> API
    Proxy -- "statische Dateien" --> UI
    API -- "SQLAlchemy 2 / psycopg 3" --> DB
    API --> Media
    API -- "Rezepte auslesen" --> AI
```

Frontend und API laufen bewusst **unter derselben Origin**: Der Proxy liefert die React-App aus und
leitet `/api` an das Backend weiter. Dadurch entfallen CORS-Konfiguration und Cross-Site-Cookies,
und Passkeys sind an genau eine Domain gebunden.

## Backend

```
backend/
├── app/
│   ├── household/      # Haushalte, Mitglieder (mit Farbe), Konten, Rollen
│   ├── auth/           # Passkeys, Sessions, Einladungen (Link oder E-Mail)
│   ├── expenses/       # Geschäfte, Ausgaben, Anteile, Ausgleichszahlungen
│   ├── fixed_costs/    # Fixkosten, Anteile, bestätigte Zahlungen
│   ├── dashboard/      # Startseite: Salden, Kennzahlen
│   ├── calendar/       # Termine, Wiederholungen, Mahlzeiten, ICS-Abo
│   ├── recipes/        # Zutaten, Rezepte, Schritte, Bilder
│   ├── pantry/         # Vorrat: Bestand, Verbrauch, Umrechnung
│   ├── shopping/       # Einkaufsliste, Abteilungen
│   ├── chores/         # Putzaufgaben, erledigte Termine
│   ├── moments/        # Momente mit Bildern
│   ├── assistant/      # KI-Assistent, Tageslimit
│   ├── core/           # Konfiguration, DB, Router, Dependencies, Live-Updates
│   ├── common/         # Bausteine für mehrere Bereiche (Bilder, Mixins, Typen)
│   └── cli.py          # Verwaltungsbefehle (Typer): Wiederherstellungslinks,
│                       #   Haushalte wiederherstellen, Haushalts-Limit setzen
├── alembic/            # Datenbank-Migrationen
└── tests/              # pytest gegen echte PostgreSQL-Testdatenbank
```

- **Ein Ordner pro Bereich:** Jeder enthält nach Bedarf `_models`, `_schemas`, `_service` und
  `_routes`, z. B. `expenses/expense_service.py`.
- **Schichten:** Router sind dünn und rufen Services auf; die Fachlogik ist ohne HTTP testbar.
  Services werfen fachliche Fehler (`ExpenseError`, `AlreadyConfirmedError` …), die Router in
  passende HTTP-Statuscodes (404, 409, 422) übersetzen.
- **Mandantentrennung:** Jede Anfrage läuft im Kontext eines Haushaltsmitglieds
  (`CurrentMember`-Dependency, [deps.py](../code/backend/api/deps.py)). Services prüfen, dass
  alle referenzierten Mitglieder, Geschäfte, Rezepte, Termine usw. zu diesem Haushalt gehören.
- **Mehrere Haushalte:** Ein Konto kann Mitglied in mehreren Haushalten sein. Welcher gerade aktiv
  ist, merkt sich der Browser in einem Cookie; das Backend prüft bei jeder Anfrage, dass das
  Konto dort wirklich Mitglied ist, und fällt sonst auf den ältesten eigenen Haushalt zurück. Wie
  viele Haushalte ein Konto anlegen darf, steht am Konto (`household_limit`, leer = unbegrenzt)
  und wird per CLI gesetzt.
- **Anmeldung per Schalter:** Im Betrieb ist die Passkey-Anmeldung aktiv (`AUTH_ENABLED=true`).
  Für die lokale Entwicklung lässt sie sich abschalten, dann handelt jede Anfrage als ältestes
  Mitglied; die Fachlogik merkt davon nichts.
- **Hintergrundaufgaben** ohne zusätzlichen Dienst: Tasks im Lifespan von FastAPI löschen alle
  sechs Stunden Haushalte endgültig, die seit mehr als 30 Tagen als gelöscht markiert sind, und
  ziehen kurz nach Mitternacht die Zutaten der Mahlzeiten vom Vorrat ab.
- **Migrationen:** Alembic mit Autogenerate und festen Namenskonventionen für Constraints; der
  Container wendet ausstehende Migrationen beim Start an.
- **Tests:** laufen gegen eine echte PostgreSQL-Datenbank (keine SQLite-Abkürzung), jede Tabelle
  wird nach jedem Test geleert.

## Datenmodell

Zentrale Idee: **Konto und Mitglied sind getrennt.** Ein _Mitglied_ ist eine Person im Haushalt
und kann sofort in Ausgaben und Fixkosten vorkommen, auch ohne eigenes Login. Ein _Konto_ (User)
mit Passkeys wird erst über einen Einladungslink mit dem Mitglied verknüpft. So kann ein Haushalt
loslegen, bevor alle ein Konto haben, und ein Konto kann später mehreren Haushalten angehören.

```mermaid
erDiagram
    HOUSEHOLD ||--o{ HOUSEHOLD_MEMBER : "hat"
    USER |o--o{ HOUSEHOLD_MEMBER : "ist verknüpft mit"
    USER ||--o{ PASSKEY : "besitzt"
    USER ||--o{ SESSION : "ist angemeldet in"
    HOUSEHOLD_MEMBER |o--o{ AUTH_TOKEN : "Einladung"
    USER |o--o{ AUTH_TOKEN : "Wiederherstellung"
    AUTH_TOKEN |o--o{ WEBAUTHN_CHALLENGE : "startet"

    HOUSEHOLD ||--o{ STORE : "kauft ein bei"
    HOUSEHOLD ||--o{ EXPENSE : ""
    STORE ||--o{ EXPENSE : ""
    HOUSEHOLD_MEMBER ||--o{ EXPENSE : "Käufer"
    EXPENSE ||--o{ EXPENSE_SHARE : "persönliche Anteile"
    HOUSEHOLD ||--o{ SETTLEMENT : "Ausgleich"
    HOUSEHOLD ||--o{ FIXED_COST : ""
    HOUSEHOLD_MEMBER ||--o{ FIXED_COST : "Zahler"
    FIXED_COST ||--o{ FIXED_COST_SHARE : "Anteile"
    FIXED_COST ||--o{ FIXED_COST_PAYMENT : "bestätigte Monate"

    HOUSEHOLD_MEMBER {
        uuid id
        string display_name "je Haushalt eindeutig"
        enum role
        uuid user_id "optional"
    }
    USER {
        uuid id
        string username
        bytes webauthn_user_id
    }
    EXPENSE {
        int amount_cents "auch negativ (Pfand)"
        date booking_date
        uuid buyer_id
    }
    SETTLEMENT {
        uuid from_member_id
        uuid to_member_id
        int amount_cents
    }
    FIXED_COST {
        int amount_cents
        uuid payer_id
        date start_month "CHECK Tag = 1"
    }
    FIXED_COST_PAYMENT {
        date month
        int amount_cents "Betrag beim Bestätigen"
    }
```

- **Alle fachlichen Daten hängen am Haushalt.** Damit ist klar abgegrenzt, wer welche Daten
  sieht, und mehrere Haushalte sind möglich.
- **Integrität in der Datenbank:** `CHECK`-Constraints (Anteile und Ausgleich > 0, Startmonat immer der 1.,
  Ausgleich nie an sich selbst), eindeutige Namen je Haushalt, `ON DELETE RESTRICT` für Mitglieder,
  auf die noch Buchungen verweisen.
- **Nichts Abgeleitetes wird gespeichert:** Salden, Schulden und Fälligkeiten werden aus den
  Buchungen berechnet, die einzelnen Termine einer Serie aus ihrer Regel, wer mit Putzen dran ist
  aus der Reihenfolge. So kann nichts auseinanderlaufen.
- **Flexible Teile als JSONB:** Wiederholungsregeln, geänderte Einzeltermine und die
  Putz-Reihenfolge sind kleine, zusammengehörige Strukturen, die immer als Ganzes gelesen werden.
  Sie liegen als JSONB in der Zeile und werden von Pydantic geprüft.
- **Soft Delete für Haushalte:** Löschen setzt nur `deleted_at`. Nach 30 Tagen entfernt die
  Bereinigung alles, auch Bilddateien und Konten, die zu keinem Haushalt mehr gehören.
- Details zur Fachlogik: [finanzen.md](finanzen.md), [planung.md](planung.md); Details zu den
  Auth-Tabellen: [authentifizierung.md](authentifizierung.md).

### Planen und Organisieren

```mermaid
erDiagram
    HOUSEHOLD ||--o{ CALENDAR_EVENT : ""
    CALENDAR_EVENT ||--o{ EVENT_EXCEPTION : "geänderte / gelöschte Termine"
    CALENDAR_EVENT }o--o{ HOUSEHOLD_MEMBER : "Personen"
    HOUSEHOLD_MEMBER ||--o| CALENDAR_FEED : "ICS-Abo"
    HOUSEHOLD ||--o{ MEAL : ""
    RECIPE |o--o{ MEAL : "optional"
    HOUSEHOLD ||--o{ RECIPE : ""
    RECIPE ||--o{ RECIPE_INGREDIENT : ""
    INGREDIENT ||--o{ RECIPE_INGREDIENT : ""
    INGREDIENT ||--o{ INGREDIENT_CONVERSION : "z. B. 1 Pck. = 1 l"
    INGREDIENT |o--o{ SHOPPING_ITEM : "Artikel"
    HOUSEHOLD ||--o{ ASSISTANT_REQUEST : "Tageslimit"
    RECIPE ||--o{ RECIPE_STEP : ""
    RECIPE ||--o{ RECIPE_IMAGE : "max. 5"
    HOUSEHOLD ||--o{ SHOPPING_ITEM : ""
    SHOPPING_CATEGORY |o--o{ SHOPPING_ITEM : "Abteilung"
    HOUSEHOLD ||--o{ CHORE : ""
    CHORE ||--o{ CHORE_COMPLETION : ""
    HOUSEHOLD ||--o{ MOMENT : ""
    MOMENT ||--o{ MOMENT_IMAGE : "max. 5"

    CALENDAR_EVENT {
        timestamptz start_at
        string timezone "IANA, z. B. Europe/Berlin"
        jsonb recurrence "Regel oder leer"
    }
    EVENT_EXCEPTION {
        string occurrence_key "20261211 oder 20261211T183000Z"
        bool cancelled
        jsonb override
    }
    INGREDIENT {
        string name "je Haushalt eindeutig"
        enum default_unit "zuletzt verwendet"
        decimal stock_quantity "Bestand bei der letzten Änderung"
        timestamptz stock_at
        int use_up_days "Verbrauchsrate, optional"
    }
    CALENDAR_FEED {
        string token_hash "SHA-256"
    }
```

## Frontend

```
src/
├── api/          # generierte OpenAPI-Typen, typisierter Client, Hooks je Bereich
├── components/   # nach Bereich, gemeinsame Bausteine in ui/ (Modal, Auswahlfeld, Tabs …)
├── lib/          # Hilfsfunktionen: Geld, Einheiten-Parser, Farben, Kalender
├── pages/        # Seiten nach Bereich
├── styles/       # Tailwind CSS 4: Theme, Bausteine, eine Datei je Bereich
├── test/         # Tests, gleich aufgebaut wie src/
└── router.tsx
```

- **React Router** für die Navigation, **TanStack Query** für Server-Zustand (Caching,
  Ladezustände, Fehler). Nach Änderungen werden die betroffenen Abfragen invalidiert, so dass
  z. B. die Startseite nach einer neuen Ausgabe sofort aktuelle Salden zeigt.
- **Typisierter API-Client:** `npm run generate:api` erzeugt aus der OpenAPI-Spezifikation des
  Backends TypeScript-Typen; Änderungen an der API fallen so schon beim Kompilieren auf.
- **Ersteinrichtung:** Gibt es noch keinen Haushalt, zeigt ein `HouseholdGate` statt der Seiten
  einen Einrichtungsdialog (Name des Haushalts und eigener Name).
- **Dialoge** basieren auf dem nativen `<dialog>`-Element: Fokusfalle, Escape und Hintergrund
  ohne zusätzliche Bibliothek. Der Fokus springt beim Öffnen auf das wichtigste Feld
  (`data-autofocus`), nicht auf den Schließen-Knopf.
- **Ein Auswahlfeld für alles, was man anlegen kann:** Geschäfte, Zutaten und Abteilungen nutzen
  dieselbe Combobox ([CreatablePicker.tsx](../code/frontend/CreatablePicker.tsx)): Vorschläge
  per Pfeiltasten, Enter, Tab oder Verlassen des Felds übernimmt den Treffer oder legt den
  Eintrag neu an.
- **Kalender** mit FullCalendar (MIT-Lizenz); Termine, Mahlzeiten und Aufgaben kommen als ein
  Datenstrom aus dem Backend, das die Serien bereits aufgelöst hat.
- **Diagramme** sind eigene SVG-Komponenten statt einer Chart-Bibliothek (kleines Bundle, volle
  Kontrolle über Barrierefreiheit und Farben).
- **Layout:** feste Sidebar ab Tablet-Breite, auf dem Handy ein ausklappbares Menü
  (Escape, Klick daneben und Seitenwechsel schließen es), Hell-/Dunkelmodus über
  `prefers-color-scheme`; breite Tabellen scrollen auf dem Handy horizontal.
- **Tests:** Vitest + Testing Library prüfen die Seiten aus Nutzersicht gegen ein simuliertes
  Backend (`fetch` wird ersetzt).

## Bilder

Rezepte und Momente haben bis zu fünf Bilder. Hochgeladene Dateien werden nie unverändert
gespeichert:

1. Pillow öffnet das Bild (auch HEIC vom iPhone), dreht es gemäß EXIF-Ausrichtung und verwirft alle Metadaten (z. B.
   GPS-Position, Kameramodell).
2. Es wird als **WebP** in zwei Größen abgelegt: 1600 px für die Detailansicht, 640 px für
   Übersichten.
3. Die Dateien liegen in einem Docker-Volume, in der Datenbank nur Verweis, Reihenfolge und Maße.
   Ausgeliefert werden sie über das Backend, damit auch Bilder nur für den eigenen Haushalt
   sichtbar sind.

Das Backup-Skript sichert Datenbank und Bilder-Volume gemeinsam.

## Live-Updates

```mermaid
sequenceDiagram
    participant A as Handy A
    participant B as Handy B
    participant API as Backend
    B->>API: GET /api/shopping/events (bleibt offen)
    A->>API: POST /api/shopping
    API->>API: speichern, Broker benachrichtigen
    API-->>B: event: changed
    B->>API: GET /api/shopping
    loop alle 25 s
        API-->>B: event: ping
    end
```

- **Server-Sent Events** statt WebSockets: Der Server muss nur melden, _dass_ sich etwas geändert
  hat; das Frontend lädt die Liste dann über die normale API neu. Das braucht keine eigene
  Nachrichtenstruktur und funktioniert mit Cookies und dem bestehenden Proxy.
- **Broker im Prozess:** Pro Haushalt eine Menge von `asyncio`-Queues
  ([events.py](../code/backend/core/events.py)). Domus läuft mit einem Backend-Prozess; für
  mehrere wäre PostgreSQL `LISTEN/NOTIFY` der nächste Schritt.
- **Robust hinter Proxys:** Ein Herzschlag alle 25 Sekunden; bleibt er 70 Sekunden aus, baut der
  Browser die Verbindung neu auf. Caddy komprimiert den Stream nicht, damit Nachrichten sofort
  durchgehen, und beim Neustart werden offene Streams sauber beendet.

## Entwicklung & Betrieb

- `docker compose up` startet Datenbank, Backend (mit Auto-Reload) und Vite-Dev-Server.
- Das Backend-Image wird mit `uv` gebaut; Abhängigkeiten liegen in einer eigenen Schicht und
  bleiben im Cache, solange sich das Lockfile nicht ändert.
- **Betrieb auf einem Raspberry Pi:** eigene Compose-Datei mit Caddy als Webserver (Sicherheits-
  Header, Caching der Assets mit Content-Hash). HTTPS und die öffentliche Adresse kommen von
  **Tailscale Funnel**, so dass am Router kein Port geöffnet werden muss. Tailscale läuft als
  eigener Container und meldet Domus als eigene Maschine im Tailnet an, der Host braucht kein
  Tailscale. Die API-Dokumentation ist im Betrieb abgeschaltet.
- **Updates per Skript:** Backup, `git pull`, Images neu bauen; ausstehende Migrationen wendet das
  Backend beim Start an. Ein zweites Skript holt die Backups auf den eigenen Rechner.
