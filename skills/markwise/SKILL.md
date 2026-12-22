---
name: markwise
description: Markwise über seine Kommandozeile bedienen — Fragen, Themen und Vignetten in einem Fragenpool anlegen, ändern und prüfen, Klausuren zusammenstellen, drucken, Scans einlesen und bewerten, immer mit `--json`. Verwenden, wenn ein Agent Fragen für einen Markwise-Pool schreibt oder überarbeitet, Fragen oder Vignetten eines Pools lesen oder auswerten soll, eine Klausur in Markwise bauen oder ihren Stand abfragen soll, oder nach dem Scan Zweifelsfälle und Noten vorbereitet.
---

# Markwise über die Kommandozeile

Markwise ist das Werkzeug für Papierklausuren mit Multiple-Choice- und Freitextfragen: Fragenbestand, Klausurbau,
Druck, Scan-Lesung und Bewertung. Menschen arbeiten im Fenster, Agenten mit der Kommandozeile. Beide schreiben
dieselben Dateien und folgen denselben Regeln, denn die Kommandozeile ruft denselben Kern auf.

## Aufruf

- Die installierte `Markwise.exe` öffnet nur das Fenster und hat **keine** Kommandozeile.
- In einer Entwicklungskopie des Repositorys liegt sie unter `<Repository>\.venv\Scripts\markwise.exe`; nach
  `pip install` heißt sie einfach `markwise`.
- `markwise --version` zeigt die Fassung, `markwise <befehl> <aktion> --help` alle Optionen eines Befehls.

**Immer `--json` anhängen.** Dann antwortet jeder Befehl mit JSON statt mit Text. Die Exit-Codes sind fest:

| Code | Bedeutung |
|---|---|
| `0` | erledigt |
| `1` | erledigt, aber die Prüfung findet Fehler (bei `check`, `question set`, `vignette new/set`), oder ein Import hat Konflikte |
| `2` | nicht erledigt: falsche Eingabe, unbekannte Kennung, verbotene Änderung; das JSON trägt dann `error` |

Pfade mit Leerzeichen in Anführungszeichen setzen. Lange oder mehrzeilige Texte nicht auf der Kommandozeile
übergeben, sondern in eine UTF-8-Datei schreiben und mit `--from-file` setzen (bei `question set` und `vignette set`).

## Was Markwise kennt

| Begriff | Was es ist | Wo es liegt |
|---|---|---|
| **Pool** | Fragenbestand eines Fachs, mit Sprachen und Kennungspräfix | Ordner mit `pool.toml` |
| **Thema** (`concept`) | Gruppe von Fragen zu einem Lernziel; die Kennung benennt den Ordner | `pool.toml`, `questions/<thema>/` |
| **Frage** | `single`, `multiple`, `free_text` oder `labels`, Texte je Sprache | `questions/<thema>/<kennung>.yaml` |
| **Klausurvariante** | Frage mit `variant_of: <Quizfrage>`: gleiches Lernziel, andere Oberfläche | wie eine Frage |
| **Vignette** | Situation oder Fall, auf den sich mehrere Fragen beziehen (`vignette: <kennung>`) | `vignettes/<kennung>.yaml` |
| **Bild** | PNG, SVG oder JPEG, von Fragen und Vignetten über den Namen ohne Endung angesprochen (`image: balken`, `images: [a, b]`) | `images/<name>.<endung>` |
| **Modul** | Lehrveranstaltung, die aus einem oder mehreren Pools zieht | Ordner mit `module.toml` |
| **Klausur** | Fragen, Abschnitte, Einstellungen, Teilnehmende, Scans, Noten | Ordner unter dem Modul mit `exam.toml` |

Das Dateiformat steht vollständig in `docs/question-format.md` des Repositorys. Die Kommandozeile ist dem
Bearbeiten von Hand vorzuziehen, weil sie Reihenfolge, Kommentare und die Felder `changed_by`/`changed_at` pflegt.
Wer doch eine Datei von Hand ändert, lässt danach `markwise check <pool> --json` laufen.

## Regeln für Agenten

1. **Freigeben ist Sache der Prüfenden.** `question release`, `question withdraw`, `exam freeze`, `exam decide`
   und `exam grade` mit `--strike`, `--pass-share`, `--mean-less`, `--steps`, `--default-key` oder `--write` nur auf ausdrückliches Wort der prüfenden Person, und dann mit `--by` und
   ihrem Namen. Ein Agent gibt nie von sich aus frei, auch nicht „zur Probe“. Neue Fragen bleiben `draft`.
2. **Prüfungsdaten bleiben im Klausurordner.** Teilnehmendenlisten, Scans, Bildausschnitte der Zweifelsfälle und
   Noten gehören in keine Nachricht, keine Notiz, kein Gedächtnis und kein Repository. In Berichten nur Pfade und
   Zahlen nennen, nie Namen oder Matrikelnummern.
3. **Nichts löschen, was gebraucht werden könnte.** Eine freigegebene oder in einer Klausur verwendete Frage wird
   mit `question retire` stillgelegt, nicht gelöscht. `question delete --yes` nur auf Anweisung.
4. **Eine eingefrorene Klausur nicht anfassen.** Markwise verweigert Änderungen ohnehin; `exam freeze --undo` nur
   auf Anweisung der prüfenden Person.
5. **Jede Sprache des Pools füllen.** Ein Text fehlt sonst, und die Prüfung meldet einen Fehler.
6. **Nach jeder Änderung prüfen.** Die Antwort von `question set` und `vignette set` enthält die Befunde der
   geänderten Datei; vor dem Abschluss `markwise check <pool> --json` über den ganzen Pool.

## Texte schreiben

- Inline-Markdown: `**fett**`, `*kursiv*`, `` `Code` ``.
- Formeln in LaTeX zwischen `$…$` (im Text) und `$$…$$` (abgesetzt); ein Dollarzeichen als Zeichen ist `\$`.
- Klausurfragen mit Auswahl brauchen mindestens vier Optionen (§ 5 Abs. 3 a AT). `single` hat genau eine richtige
  Option, `multiple` mindestens eine.
- Punkte stehen nicht in der Frage. Die Klausur leitet sie aus `time_seconds` ab.

## Typische Abläufe

### Eine Frage schreiben

```
markwise concept list <pool> --json
markwise question new <pool> --concept <thema> --type single --json
markwise question set <pool> <kennung> stem.de "Welche Zahl ist eine Primzahl?" --json
markwise question set <pool> <kennung> stem.en "Which number is a prime?" --json
markwise question set <pool> <kennung> options.a.text.de "4" --json
markwise question set <pool> <kennung> options.a.correct false --json
markwise question set <pool> <kennung> options.b.correct true --json
markwise question set <pool> <kennung> level understand --json
markwise question set <pool> <kennung> time_seconds 60 --json
markwise check <pool> --json
```

Die Optionen heißen `a`, `b`, `c` …; in der Vorlage ist `a` als richtig markiert, das muss also bewusst gesetzt
werden. `markwise question show <pool> <kennung>` zeigt die Datei. Felder mit Unterstruktur werden mit Punkten
adressiert (`options.c.feedback.en`, `expected.de`, `marking_notes.en`). Die Beschriftungen einer `labels`-Frage
sind eine Liste und lassen sich so nicht einzeln setzen; dort die Datei von Hand bearbeiten und danach prüfen.

### Eine Klausurvariante bilden

```
markwise question variant <pool> <quizfrage> --json
```

Die Variante übernimmt Typ, Niveau und Zeit von der Quizfrage; nur ihre Texte werden umformuliert.

### Eine Vignette mit Fragen

```
markwise vignette new <pool> --title "Der Malerbetrieb" --text "Ein kleiner Malerbetrieb …" --lang de --time 120 --json
markwise vignette set <pool> <vignette> title.en "The paint shop" --json
markwise vignette set <pool> <vignette> text.en text-en.txt --from-file --json
markwise question new <pool> --concept <thema> --vignette <vignette> --json
markwise question list <pool> --vignette <vignette> --json
```

Eine Vignette hat keine eigene Freigabe; eine Änderung erreicht auch freigegebene Fragen. In der Klausur stehen
ihre Fragen als Block. Eine Vignette hat keine Zeit; die Zeit zum Lesen gehört in die Zeit ihrer Fragen, und
die Bearbeitungszeit der Klausur ergibt sich allein aus den Fragen. Eine Vignette, auf die Fragen verweisen, lässt sich nicht löschen;
`question set <pool> <kennung> vignette ""` löst die Zuordnung. In `exam.toml` ist eine Vignette ein eigenes Element (`[[vignettes]]`),
das Markwise beim Hinzufügen einer ihrer Fragen selbst anlegt; `exam show --json` nennt sie unter `vignettes`.

### Bilder

```
markwise image add <pool> diagramm.svg --name "Balkendiagramm Umsatz" --json
markwise question set <pool> <kennung> image balkendiagramm-umsatz --json
markwise question set <pool> <kennung> images '["bild-a", "bild-b"]' --json
markwise image list <modul oder pool> --unused --json
markwise image rename <pool> <name> <neuer-name> --json
```

Ein Bild nie im Ordner `images` von Hand umbenennen: `image rename` zieht alle Verweise in Fragen und Vignetten mit.
`image replace` ändert, was auch freigegebene Fragen zeigen, ohne neue Freigabe; vorher die prüfende Person fragen,
wenn `image list` bei dem Bild freigegebene Fragen nennt (`released`). `image delete` geht nur bei unbenutzten Bildern.

### Den Bestand auswerten

```
markwise question list <modul oder pool> --json
markwise question list <pool> --findings errors --json
markwise question list <pool> --use exam --status released --json
markwise vignette list <modul oder pool> --json
markwise check <pool> --notes --json
```

`question list` auf einen Modulordner liefert alle Pools des Moduls. Jede Zeile trägt Kennung, Thema, Typ, Niveau,
Status, Verwendung (Klausur, Quiz), Vignette sowie die Zahl der Fehler und Warnungen.

### Eine Klausur zusammenstellen

```
markwise exam new <modul> --title "Klausur WS 2627" --date 2027-01-21 --lang de --json
markwise exam blueprint <klausur> --concept <thema> --count 3 --json
markwise exam draw <klausur> --json
markwise exam add <klausur> <pool> <kennung> --json
markwise exam settings <klausur> --duration 60 --shuffle groups --json
markwise exam show <klausur> --json
```

`exam show` meldet Punkte, Bearbeitungszeit und Befunde. Eine Frage, die noch nicht freigegeben ist, ist dort ein
Fehler; die Klausur lässt sich dann weder drucken noch einfrieren.

### Nach dem Scan

```
markwise exam scan <klausur> <scan.pdf> --json
markwise exam cases <klausur> --json
markwise exam grade <klausur> --json
```

`exam cases` nennt die Zweifelsfälle mit den Pfaden ihrer Bildausschnitte. Ein Agent kann sie ansehen und einen
Vorschlag machen; entscheiden (`exam decide`) und Noten schreiben (`exam grade --write`) nur nach Regel 1.

## Alle Befehle

| Befehl | Zweck |
|---|---|
| `markwise check <pool>` | alle Fragen und Vignetten eines Pools prüfen |
| `markwise import <alte pool.toml> <pool>` | Fragenbestand im früheren Format übernehmen |
| `markwise import-quiz <pool> <quizordner>…` | Quizze der Übungsplattform übernehmen |
| `markwise pool init <ordner> --name <name>` | leeren Pool anlegen |
| `markwise pool languages <pool> [de,en]` | Sprachen zeigen oder ändern |
| `markwise pool unwrap <pool> [--yes]` | von Hand umbrochene Zeilen zu Absätzen verbinden |
| `markwise question list <pool oder modul>` | Fragen suchen und filtern |
| `markwise question show <pool> <kennung>` | Fragedatei ausgeben |
| `markwise question new <pool> --concept <thema>` | Frage aus der Vorlage anlegen |
| `markwise question set <pool> <kennung> <feld> <wert>` | ein Feld ändern |
| `markwise question release <pool> <kennung> --by <name>` | als prüfende Person freigeben (Regel 1) |
| `markwise question withdraw <pool> <kennung> --by <name>` | eigene Freigabe zurücknehmen (Regel 1) |
| `markwise question variant <pool> <kennung>` | Klausurvariante einer Quizfrage anlegen |
| `markwise question retire <pool> <kennung>` | stilllegen |
| `markwise question restore <pool> <kennung>` | stillgelegte Frage als Entwurf zurückholen |
| `markwise question move <pool> <kennung> <thema>` | Frage samt Varianten in ein anderes Thema legen |
| `markwise question delete <pool> <kennung> --yes` | Entwurf löschen, sonst stilllegen (Regel 3) |
| `markwise concept list <pool>` | Themen mit Namen und Zahl der Fragen |
| `markwise concept add <pool> <name>` | Thema anlegen |
| `markwise concept edit <pool> <kennung>` | Thema umbenennen oder beschreiben |
| `markwise concept delete <pool> <kennung>` | leeres Thema löschen |
| `markwise vignette list <pool oder modul>` | Vignetten mit ihren Fragen |
| `markwise vignette show <pool> <kennung>` | Vignettendatei ausgeben |
| `markwise vignette new <pool>` | Vignette anlegen |
| `markwise vignette set <pool> <kennung> <feld> <wert>` | ein Feld ändern (`title.de`, `text.en`, `time_seconds`, `code.de` …) |
| `markwise vignette delete <pool> <kennung>` | Vignette ohne Fragen löschen |
| `markwise image list <pool oder modul>` | Bilder mit den Fragen und Vignetten, die sie zeigen; `--unused`, `--missing` |
| `markwise image add <pool> <datei>` | PNG, SVG oder JPEG in den Pool kopieren, optional mit `--name` |
| `markwise image rename <pool> <name> <neu>` | Bild umbenennen; alle Verweise folgen |
| `markwise image replace <pool> <name> <datei>` | anderes Bild unter demselben Namen |
| `markwise image delete <pool> <name>` | unbenutztes Bild löschen |
| `markwise module init <ordner> --name --short-name --name-en --pool` | Modul anlegen; `--name-en` ist die Bezeichnung, die eine englische Klausur druckt |
| `markwise module show <ordner>` | Pools und Klausuren eines Moduls |
| `markwise module set <ordner> --name --short-name --name-en` | Bezeichnungen ändern; `--name-en ""` entfernt die englische |
| `markwise module add-pool <ordner> <pool>` | weiteren Pool anbinden |
| `markwise module remove-pool <ordner> <pool>` | Pool lösen; der Pool bleibt |
| `markwise exam new <modul> --title --date` | Klausur anlegen |
| `markwise exam show <klausur>` | Fragen, Punkte, Zeit, Befunde |
| `markwise exam add <klausur> <pool> <kennung>` | Frage aufnehmen |
| `markwise exam remove <klausur> <kennung>` | Frage herausnehmen |
| `markwise exam section <klausur> --title [--concept <id> …]` | Abschnitt anlegen, wahlweise zu einem oder mehreren Themen (`--concept` mehrfach), oder mit `--remove` entfernen |
| `markwise exam rename <klausur>` | Titel oder Datum ändern |
| `markwise exam settings <klausur>` | Dauer, Mischen, Bewertung, Reserveexemplare, Prüfende |
| `markwise exam blueprint <klausur> --concept` | Zeile im Bauplan anlegen oder mit `--clear` leeren |
| `markwise exam draw <klausur>` | Fragen nach dem Bauplan ziehen |
| `markwise exam redraw <klausur> <kennung>` | eine Frage gegen eine andere ihres Themas tauschen |
| `markwise exam participants <klausur> [<export>]` | Teilnehmendenliste einlesen (Regel 2) |
| `markwise exam freeze <klausur> --by <name>` | Klausur einfrieren (Regel 1) |
| `markwise exam print <klausur>` | Hefte, Lösungsschlüssel und `layout.json` setzen; `--split` legt jedes Heft zusätzlich als eigene PDF in den Unterordner „Einzelne Hefte“ (die Klausur merkt es sich, `--no-split` nimmt es zurück) |
| `markwise exam scan <klausur> [<scan.pdf>…]` | Scans einlesen oder den Stand zeigen |
| `markwise exam cases <klausur>` | offene Zweifelsfälle mit Bildausschnitten (Regel 2) |
| `markwise exam decide <klausur> <fall> <wert> --by <name>` | Zweifelsfall entscheiden (Regel 1) |
| `markwise exam grade <klausur>` | Punkte, Noten und Itemanalyse; `--pass-share`, `--mean-less` und `--steps` setzen Bestehensgrenze und Notenstufen der Klausur, `--default-key` nimmt wieder die der Prüfungsordnung; `--write` schreibt die Ergebnistabelle (Regel 1) |
| `markwise assist review <pool> <kennung>` | Sprachmodell prüft eine Frage; ändert nichts |
| `markwise assist numbers <pool> <kennung>` | Sprachmodell schlägt andere Zahlen für eine Rechenaufgabe vor; ändert nichts |
| `markwise llm models` | Modelle, die der hinterlegte Schlüssel nutzen darf |
| `markwise llm use` | Sprachmodell ein- oder ausschalten |
| `markwise llm key` | API-Schlüssel hinterlegen — nur die Person selbst, nie ein Agent |
| `markwise app` | Fenster öffnen — nicht für Agenten |
| `markwise serve` | Entwicklungsserver für die Oberfläche — nicht für Agenten |
| `markwise shortcut` | Startmenü-Eintrag anlegen — nicht für Agenten |
