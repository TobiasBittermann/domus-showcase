# Designentscheidungen

Kurze Begründungen für die wichtigsten technischen Entscheidungen.

## Passkeys statt Passwörtern

**Entscheidung:** Anmeldung ausschließlich mit Passkeys.

**Warum:** Passkeys sind phishing-resistent, es gibt keine Passwort-Datenbank, die geleakt werden
kann, und auf dem Handy ist die Anmeldung bequemer (Biometrie). Für eine kleine Nutzergruppe
(ein Haushalt) ist der Verzicht auf einen Passwort-Fallback vertretbar, wenn es einen sicheren
Wiederherstellungsweg gibt.

**Konsequenzen:** HTTPS mit fester Domain ist Pflicht (Passkeys sind an die RP-ID gebunden; ein
späterer Domainwechsel würde alle Passkeys ungültig machen). Wiederherstellung über
CLI-Links und mehrere Passkeys pro Person.

## Serverseitige Sessions statt JWT

**Entscheidung:** Zufälliges Session-Token im `HttpOnly`-Cookie, Hash in PostgreSQL.

**Warum:** Sessions lassen sich sofort widerrufen (Abmelden, Passkey verloren), es gibt keinen
Token-Inhalt, der im Browser gelesen werden kann, und bei einer einzigen API ohne Drittanbieter
bringt JWT keinen Vorteil.

## Eine Origin für Frontend und API

**Entscheidung:** Ein Reverse Proxy liefert Frontend und `/api` unter derselben Domain aus.

**Warum:** Keine CORS-Konfiguration, Cookies mit `SameSite=Lax` funktionieren ohne Ausnahmen, und
die WebAuthn-Origin ist eindeutig.

## FastAPI + SQLAlchemy 2 (synchron) + PostgreSQL

**Entscheidung:** FastAPI mit synchronen Datenbankzugriffen über SQLAlchemy 2 und psycopg 3.

**Warum:** FastAPI liefert Validierung (Pydantic) und eine OpenAPI-Spezifikation ohne Mehraufwand.
Synchrone Datenbankzugriffe sind für die erwartete Last (ein Haushalt) mehr als ausreichend und
deutlich einfacher zu testen und zu debuggen als Async-Code. PostgreSQL ist robust und läuft
problemlos auf ARM64.

## Generierte API-Typen im Frontend

**Entscheidung:** TypeScript-Typen werden aus der OpenAPI-Spezifikation des Backends erzeugt.

**Warum:** Backend und Frontend können nicht unbemerkt auseinanderlaufen – eine geänderte API
führt zu Compilerfehlern statt zu Laufzeitfehlern.

## Tests gegen echte PostgreSQL-Datenbank

**Entscheidung:** Keine In-Memory-SQLite-Datenbank für Tests.

**Warum:** Unterschiede zwischen SQLite und PostgreSQL (Enums, Constraints, Zeitzonen) würden
Fehler verdecken. Die Testdatenbank läuft im selben Docker-Compose-Setup.

## Konto und Mitglied getrennt

**Entscheidung:** Personen im Haushalt (`HouseholdMember`) und Login-Konten (`User`) sind eigene
Tabellen; ein Konto wird per Einladungslink mit einem Mitglied verknüpft.

**Warum:** Ein Haushalt soll sofort nutzbar sein, auch wenn nicht alle ein Konto anlegen
(z. B. Kinder). Ausgaben und Fixkosten verweisen auf Mitglieder, nicht auf Konten. Später kann ein
Konto mehreren Haushalten angehören, ohne das Datenmodell umzubauen.

## Anmeldung per Schalter

**Entscheidung:** Die Passkey-Anmeldung wird über `AUTH_ENABLED` erzwungen. Im Betrieb ist sie
an; in der lokalen Entwicklung kann sie aus bleiben, dann handelt jede Anfrage als ältestes
Mitglied.

**Warum:** Passkeys brauchen HTTPS mit fester Domain, die es lokal nicht gibt. So ließen sich die
Fachfunktionen entwickeln und im Alltag erproben, bevor der Pi mit HTTPS lief. Weil die gesamte
Fachlogik nur das „aktuelle Mitglied“ kennt (eine FastAPI-Dependency), änderte das Einschalten
nichts an Services oder Tests der Fachbereiche.

## Geldbeträge als ganze Cent

**Entscheidung:** Alle Beträge sind `int` in Cent – in der Datenbank, in der API und im Frontend.
Formatiert wird erst bei der Anzeige.

**Warum:** Gleitkommazahlen können Beträge wie 0,10 € nicht exakt darstellen. Mit ganzen Cent
geht beim Aufteilen nichts verloren: Restcents werden gezielt verteilt
(`split_evenly(701, 2) == [351, 350]`).

## Salden berechnen statt speichern

**Entscheidung:** Schulden, Salden und Fixkosten-Fälligkeiten werden bei jeder Abfrage aus den
Buchungen berechnet. Gespeichert werden nur Fakten: Ausgaben, Ausgleichszahlungen, bestätigte
Überweisungen.

**Warum:** Gespeicherte Summen können durch Fehler oder spätere Korrekturen auseinanderlaufen;
berechnete nicht. Für die Datenmenge eines Haushalts ist das Rechnen bei jeder Abfrage
problemlos schnell.

## Historie bei Preisänderungen erhalten

**Entscheidung:** Eine bestätigte Fixkosten-Zahlung speichert den Betrag zum Zeitpunkt der
Bestätigung.

**Warum:** Ändert sich z. B. der Stromabschlag, gilt der neue Betrag für alle offenen Monate,
während bereits bezahlte Monate unverändert bleiben – genau wie auf dem Kontoauszug.

## Eigene Diagramme statt Chart-Bibliothek

**Entscheidung:** Die Ringdiagramme der Startseite sind eine eigene, kleine SVG-Komponente.

**Warum:** Für zwei Diagrammtypen lohnt keine große Abhängigkeit (Bundle-Größe, Lizenzprüfung).
Eine eigene Komponente gibt volle Kontrolle über Barrierefreiheit (Legende als Tabelle,
Textalternative), konsistente Farben pro Geschäft und den Dunkelmodus.

## Wiederholungen als Regel, berechnet in Ortszeit

**Entscheidung:** Eine Terminserie wird als Regel (Häufigkeit, Intervall, Wochentage, Ende)
gespeichert und bei jeder Abfrage für den angezeigten Zeitraum aufgelöst. Gerechnet wird in der
Ortszeit der Zeitzone des Termins; Ausnahmen hängen an einem Schlüssel aus dem ursprünglichen
Startzeitpunkt.

**Warum:** Einzelne Datensätze pro Termin wären bei „jede Woche, ohne Ende“ unendlich und müssten
bei jeder Änderung der Serie alle umgeschrieben werden. Die Regel entspricht direkt dem
iCalendar-`RRULE`, so dass das ICS-Abo keine Übersetzung braucht. In UTC zu rechnen wäre
einfacher, ließe aber jeden Termin bei der Zeitumstellung um eine Stunde springen.

## FullCalendar statt eigener Kalenderansicht

**Entscheidung:** Die Kalenderansichten kommen von FullCalendar (MIT-Lizenz); Wiederholungen,
Ausnahmen und Rechte bleiben vollständig im Backend.

**Warum:** Anders als bei den Diagrammen ist eine gute Kalenderansicht viel Arbeit
(überlappende Termine, Ziehen, Tag/Woche/Monat, Tastatur). FullCalendar ist ausgereift und
lizenzrechtlich unproblematisch. Weil das Backend die Serien selbst auflöst, bekommt die Ansicht
nur fertige Einzeltermine und ließe sich austauschen.

## Server-Sent Events statt Polling oder WebSockets

**Entscheidung:** Die Einkaufsliste erfährt über Server-Sent Events, dass sich etwas geändert hat,
und lädt sich dann über die normale API neu.

**Warum:** Polling alle paar Sekunden erzeugt fast nur leere Anfragen und ist trotzdem verzögert.
WebSockets wären bidirektional, das braucht hier niemand; SSE ist einfaches HTTP, nutzt das
Session-Cookie und den bestehenden Proxy, und der Browser verbindet sich von selbst neu. Da nur
„geändert“ gemeldet wird, gibt es kein zweites Datenformat neben der API.

## Bilder als WebP im Dateisystem

**Entscheidung:** Hochgeladene Bilder werden neu kodiert (WebP, zwei Größen, ohne Metadaten) und
in einem Volume abgelegt; die Datenbank speichert nur Verweise.

**Warum:** Bilder in der Datenbank würden Backups und Abfragen aufblähen. Neu kodieren entfernt
Standortdaten aus Handyfotos, normalisiert die Ausrichtung, spart auf dem Pi Speicher und
verhindert, dass beliebige Dateien ausgeliefert werden.

## Haushalte erst nach 30 Tagen endgültig löschen

**Entscheidung:** Ein gelöschter Haushalt wird nur markiert und verschwindet für alle Mitglieder
sofort. Endgültig gelöscht wird er nach 30 Tagen, samt Bildern; bis dahin lässt er sich per CLI
wiederherstellen.

**Warum:** Ein Haushalt enthält Jahre an Buchungen, Rezepten und Fotos. Ein versehentlicher Klick
darf das nicht sofort vernichten, aber gelöschte Daten sollen auch nicht ewig liegen bleiben.

## Limit für Haushalte am Konto

**Entscheidung:** Wie viele Haushalte ein Konto anlegen darf, steht als Zahl am Konto (leer =
unbegrenzt) und wird vorerst per CLI gesetzt.

**Warum:** Später sollen Lizenzen bzw. Abos darüber entscheiden. Mit dem Limit als einfachem Feld
muss eine Zahlungsanbindung nur noch diese Zahl setzen; die Prüfung in der App bleibt gleich.

## Anlegen beim Tippen statt Rückfragen

**Entscheidung:** Unbekannte Geschäfte, Zutaten und Abteilungen werden beim Verlassen des Felds
angelegt, ohne Bestätigungsdialog. Domus merkt sich die zuletzt verwendete Einheit pro Zutat und
die Abteilung pro Artikel.

**Warum:** Ein Kassenzettel oder ein Rezept wird schnell nebenbei erfasst; jede Rückfrage stört.
Ein falsch angelegter Eintrag ist leicht umbenannt oder gelöscht, eine unterbrochene Eingabe
nervt bei jedem Einkauf.

## KI nur als Vorschlag

**Entscheidung:** Der Assistent liest Rezepte aus, speichert aber nichts. Das Modell antwortet in
einem festen Schema, das Backend begrenzt die Werte und gleicht die Zutaten ab.

**Warum:** Ein Modell kann sich verlesen. Ein falsch gelesenes „500 g Salz“ soll jemand sehen,
bevor es im Rezept, auf der Einkaufsliste und im Vorrat landet. Der Anbieter steckt in einer
einzigen Datei und ließe sich austauschen; ohne API-Schlüssel ist der Assistent abgeschaltet.

## Vorrat berechnen statt herunterzählen

**Entscheidung:** Gespeichert werden Bestand, Zeitpunkt und Verbrauchsrate; der aktuelle Bestand
ergibt sich bei jeder Abfrage daraus.

**Warum:** Ein täglicher Job, der jeden Artikel herunterzählt, müsste verpasste Läufe nachholen und
würde ständig schreiben. Die Berechnung stimmt immer, auch nach einem Ausfall des Servers.

## Ein Ordner pro Bereich

**Entscheidung:** Backend und Frontend sind nach Fachbereichen gegliedert statt nach technischen
Schichten.

**Warum:** Mit zwölf Bereichen lagen zusammengehörige Dateien weit auseinander. Jetzt liegt alles,
was eine Änderung betrifft, beieinander.

## Selbst gehostet auf dem Raspberry Pi

**Entscheidung:** Betrieb per Docker Compose auf eigener Hardware, von außen erreichbar über
Tailscale Funnel.

**Warum:** Haushaltsdaten (Ausgaben, Fotos, Termine) bleiben auf eigener Hardware; nur was jemand
dem Assistenten schickt, geht samt Zutatenliste an Anthropic. Docker sorgt
dafür, dass Entwicklung auf dem PC und Betrieb auf dem Pi identisch sind. Tailscale Funnel liefert
HTTPS mit gültigem Zertifikat, ohne einen Port am Router zu öffnen.

## Lizenz-Compliance im Build

**Entscheidung:** Die Lizenzen aller Abhängigkeiten werden bei jedem Build gegen eine Positivliste
geprüft; Lizenzhinweise werden automatisch erzeugt.

**Warum:** Domus ist nicht Open Source. Copyleft-Lizenzen (GPL/AGPL) könnten das Projekt zwingen,
den gesamten Code offenzulegen – deshalb werden sie automatisch erkannt, bevor sie ins Projekt
gelangen.
