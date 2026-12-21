// Help for every page, behind the "?" in the top bar, and the tour that shows the parts of a page one by one.
// `points` are the short paragraphs of the help, `tour` the steps of the tour. A step points at the element that
// carries `data-tour="<target>"`; a step whose element is not on the page at the moment (no question chosen, no
// exam open) is skipped. tests/test_help.py checks that every target is marked somewhere in the interface, so that
// a step cannot point at something that was renamed or removed.

export const HELP = {
  "/modules": {
    de: {
      title: "Module",
      intro: "Ein Modul ist eine Lehrveranstaltung mit ihren Klausuren. Es zieht seine Fragen aus einem oder mehreren Fragenpools; ein Pool kann mehreren Modulen dienen.",
      points: [
        "„Neues Modul“ legt einen Modulordner an und verbindet ihn mit einem Pool, „Ordner öffnen“ nimmt ein vorhandenes Modul auf, etwa nach dem Kopieren von einem anderen Rechner.",
        "Das aktuelle Modul steht oben in der Leiste; die Seiten Themen, Fragen und Klausuren zeigen immer dessen Pools und Klausuren. Oben in der Leiste wechselst du es auch.",
        "Wird eine Klausur auf Englisch gestellt, druckt sie die englische Bezeichnung des Moduls. Du trägst sie beim Anlegen ein oder später im Menü des Moduls unter „Bezeichnung ändern“; fehlt sie, warnt die Klausur.",
        "An jedem Pool stehen seine Sprachen und die Zahl seiner Fragen. Beim Zeigen auf einen Pool erscheinen „Sprachen“, „Im Explorer zeigen“ und „Pool lösen“; das Lösen lässt die Fragen unberührt.",
      ],
      tour: [
        { target: "modules-new", title: "Neues Modul", text: "Legt einen Modulordner an und verbindet ihn mit einem vorhandenen oder neuen Fragenpool." },
        { target: "modules-open", title: "Ordner öffnen", text: "Nimmt einen Modulordner auf, der schon eine module.toml hat, zum Beispiel aus einem geteilten Ordner." },
        { target: "module-row", title: "Ein Modul", text: "Name, Kürzel und Ordner des Moduls. Das grüne „aktuell“ zeigt, mit welchem Modul die anderen Seiten arbeiten." },
        { target: "module-pools", title: "Seine Pools", text: "Jeder Pool mit Sprachen und Fragenzahl. Beim Zeigen darauf änderst du die Sprachen oder öffnest den Ordner im Explorer." },
        { target: "module-menu", title: "Weitere Schritte", text: "Hier änderst du Name, Kürzel und englische Bezeichnung, fügst einen weiteren Pool hinzu, öffnest den Modulordner oder entfernst das Modul aus der Liste, ohne Dateien zu löschen." },
        { target: "module-switch", title: "Aktuelles Modul", text: "Hier oben wechselst du jederzeit das Modul, mit dem Themen, Fragen und Klausuren arbeiten." },
      ],
    },
    en: {
      title: "Modules",
      intro: "A module is a course with its exams. It draws its questions from one or several question pools; a pool can serve several modules.",
      points: [
        "“New module” creates a module folder and connects it to a pool; “Open folder” adds an existing module, for example one copied from another computer.",
        "The current module is shown in the top bar; the Concepts, Questions and Exams pages always show its pools and exams. You switch it in the top bar too.",
        "An exam in English prints the module's English name. You enter it when creating the module or later in the module's menu under “Change name”; without it, the exam warns.",
        "Each pool shows its languages and its number of questions. Pointing at a pool shows “Languages”, “Show in Explorer” and “Detach pool”; detaching leaves the questions untouched.",
      ],
      tour: [
        { target: "modules-new", title: "New module", text: "Creates a module folder and connects it to an existing or a new question pool." },
        { target: "modules-open", title: "Open folder", text: "Adds a module folder that already has a module.toml, for example from a shared folder." },
        { target: "module-row", title: "A module", text: "Its name, short name and folder. The green “current” shows which module the other pages work with." },
        { target: "module-pools", title: "Its pools", text: "Every pool with its languages and number of questions. Point at one to change its languages or open its folder." },
        { target: "module-menu", title: "More steps", text: "Change the name, short name and English name, add another pool, open the module folder, or take the module off the list without deleting any file." },
        { target: "module-switch", title: "Current module", text: "Up here you switch the module that Concepts, Questions and Exams work with, at any time." },
      ],
    },
  },

  "/concepts": {
    de: {
      title: "Themen",
      intro: "Jede Frage gehört zu einem Thema. Hier pflegst du Namen und Kurzbeschreibungen der Themen und siehst auf einen Blick, wie es um ihre Fragen steht.",
      points: [
        "Links stehen die Themen der Pools des aktuellen Moduls mit der Zahl ihrer Fragen; die Suche und, bei mehreren Pools, der Poolfilter grenzen die Liste ein.",
        "Rechts änderst du Name und Kurzbeschreibung eines Themas und speicherst sie; die Kennung darunter benennt den Ordner der Fragen und bleibt gleich.",
        "Die Übersicht zeigt die Fragen eines Themas nach Niveau, Typ und Status, dazu, wie viele Quizfragen noch keine Klausurvariante haben. „Fragen zeigen“ öffnet die Fragenliste mit diesem Thema als Filter.",
        "Ein Thema ohne Fragen lässt sich löschen, eines mit Fragen nicht, damit nichts verloren geht.",
      ],
      tour: [
        { target: "concepts-search", title: "Suchen", text: "Grenzt die Liste nach Name und Beschreibung ein." },
        { target: "concepts-list", title: "Die Themen", text: "Jedes Thema mit der Zahl seiner Fragen; ein roter Punkt zählt Fragen mit Fehlern. Ein Klick zeigt es rechts." },
        { target: "concept-form", title: "Name und Beschreibung", text: "Hier änderst du, wie das Thema überall heißt. „Speichern“ übernimmt es; die Kennung bleibt." },
        { target: "concept-questions", title: "Seine Fragen", text: "„Fragen zeigen“ springt zur Fragenliste mit diesem Thema, „Neue Frage“ legt gleich eine darin an." },
        { target: "concepts-new", title: "Neues Thema", text: "Fragt nach Name und Kurzbeschreibung; die Kennung macht Markwise aus dem Namen." },
      ],
    },
    en: {
      title: "Concepts",
      intro: "Every question belongs to a concept. Here you look after the names and short descriptions of the concepts and see at a glance how their questions stand.",
      points: [
        "On the left are the concepts of the current module's pools with their number of questions; the search and, with several pools, the pool filter narrow the list.",
        "On the right you change a concept's name and short description and save them; the identifier below names the folder of its questions and stays the same.",
        "The overview shows the questions of a concept by level, type and status, and how many quiz questions still lack an exam variant. “Show questions” opens the question list filtered to the concept.",
        "A concept without questions can be deleted, one with questions cannot, so that nothing is lost.",
      ],
      tour: [
        { target: "concepts-search", title: "Search", text: "Narrows the list by name and description." },
        { target: "concepts-list", title: "The concepts", text: "Each concept with its number of questions; a red dot counts questions with errors. A click shows it on the right." },
        { target: "concept-form", title: "Name and description", text: "Change what the concept is called everywhere. “Save” takes it over; the identifier stays." },
        { target: "concept-questions", title: "Its questions", text: "“Show questions” jumps to the question list for this concept, “New question” starts one in it." },
        { target: "concepts-new", title: "New concept", text: "Asks for a name and a short description; Markwise makes the identifier from the name." },
      ],
    },
  },

  "/vignettes": {
    de: {
      title: "Vignetten",
      intro: "Eine Vignette beschreibt eine Situation, einen Fall oder ein Szenario, auf das sich mehrere Fragen beziehen. Im Heft steht sie einmal in einem grauen Kasten direkt vor ihren Fragen.",
      points: [
        "Links stehen die Vignetten der Pools des aktuellen Moduls mit der Zahl der Fragen, die sich auf sie beziehen.",
        "Rechts bearbeitest du Titel, Text, Abbildungen und Code direkt an Ort und Stelle; jede Änderung wird sofort gespeichert.",
        "Eine Frage ordnest du in ihrer Kopfzeile auf der Seite Fragen einer Vignette zu, oder du legst hier mit „Neue Frage“ gleich eine dazu an.",
        "In der Klausur stehen die Fragen einer Vignette immer zusammen und werden beim Mischen als ein Block bewegt. Eine Vignette hat keine eigene Zeit: Die Zeit zum Lesen steckt in der Zeit ihrer Fragen, und die Bearbeitungszeit der Klausur ergibt sich allein aus den Fragen.",
        "Eine Vignette hat keine eigene Freigabe und keine Punkte. Eine Vignette, auf die sich noch Fragen beziehen, lässt sich nicht löschen.",
      ],
      tour: [
        { target: "vig-search", title: "Suchen", text: "Grenzt die Liste nach Titel und Text ein." },
        { target: "vig-list", title: "Die Vignetten", text: "Jede Vignette mit der Zahl ihrer Fragen. Ein Klick zeigt sie rechts." },
        { target: "vig-sheet", title: "Bearbeiten", text: "Titel und Text ändern sich mit einem Klick darauf; Abbildungen und Code kommen über „Anhängen“ dazu. Darunter stehen die Fragen, die sich auf die Vignette beziehen." },
        { target: "vig-new", title: "Neue Vignette", text: "Fragt nach Pool und Titel und öffnet die Vignette zum Schreiben." },
      ],
    },
    en: {
      title: "Vignettes",
      intro: "A vignette describes a situation, a case or a scenario that several questions refer to. The booklet prints it once in a grey box right before its questions.",
      points: [
        "On the left are the vignettes of the current module's pools with the number of questions that refer to them.",
        "On the right you change title, text, figures and code in place; every change is saved at once.",
        "You give a question its vignette in the question's heading on the Questions page, or start a new question for it here with “New question”.",
        "In an exam the questions of a vignette always stand together and move as one block when shuffled. A vignette has no time of its own: the time for reading it is part of the time of its questions, and the exam's time comes from the questions alone.",
        "A vignette has no release and no points of its own. One that questions still refer to cannot be deleted.",
      ],
      tour: [
        { target: "vig-search", title: "Search", text: "Narrows the list by title and text." },
        { target: "vig-list", title: "The vignettes", text: "Each vignette with the number of its questions. A click shows it on the right." },
        { target: "vig-sheet", title: "Editing", text: "Title and text change with a click on them; figures and code come in through “Attach”. Below are the questions that refer to the vignette." },
        { target: "vig-new", title: "New vignette", text: "Asks for the pool and a title and opens the vignette for writing." },
      ],
    },
  },

  "/images": {
    de: {
      title: "Bilder",
      intro: "Hier verwaltest du die Abbildungen aller Pools des aktuellen Moduls an einer Stelle. Fragen und Vignetten verweisen auf ein Bild über seinen Namen; die Datei liegt im Ordner images des Pools.",
      points: [
        "Links stehen die Bilder als Kacheln; die Zahl in der Ecke sagt, wie viele Fragen und Vignetten das Bild zeigen. „Unbenutzt“ zeigt nur Bilder, die nirgends vorkommen, „Fehlt“ Namen, zu denen es keine Datei gibt.",
        "Rechts siehst du das Bild groß, seine Größe und die Fragen und Vignetten, die es zeigen; ein Klick öffnet sie.",
        "Umbenennen ändert den Namen der Datei und zugleich jeden Verweis in den Fragen und Vignetten des Pools.",
        "Ersetzen legt ein anderes Bild unter denselben Namen. Freigegebene Fragen zeigen dann das neue Bild ohne neue Freigabe; eingefrorene Klausuren behalten ihre Kopie.",
        "Löschen geht nur bei einem Bild, das nirgends verwendet wird, damit keine Frage ihr Bild verliert.",
      ],
      tour: [
        { target: "img-search", title: "Suchen", text: "Nach dem Namen des Bildes oder der Kennung einer Frage, die es zeigt." },
        { target: "img-filter", title: "Unbenutzt und fehlend", text: "Zeigt nur Bilder, die nirgends vorkommen, oder Namen, zu denen die Datei fehlt." },
        { target: "img-grid", title: "Die Bilder", text: "Jede Kachel mit der Zahl der Fragen und Vignetten, die das Bild zeigen. Ein Klick zeigt es rechts." },
        { target: "img-sheet", title: "Ein Bild", text: "Groß, mit Größe und Verwendung; hier benennst du es um, ersetzt oder löschst es." },
        { target: "img-add", title: "Bild hinzufügen", text: "Kopiert eine PNG-, SVG- oder JPEG-Datei in den Pool." },
      ],
    },
    en: {
      title: "Images",
      intro: "Here you look after the figures of all pools of the current module in one place. Questions and vignettes refer to an image by its name; the file is in the pool's images folder.",
      points: [
        "On the left are the images as tiles; the number in the corner says how many questions and vignettes show the image. “Unused” shows only images nothing uses, “Missing” names without a file.",
        "On the right you see the image large, its size, and the questions and vignettes showing it; a click opens them.",
        "Renaming changes the file name and every reference in the pool's questions and vignettes at the same time.",
        "Replacing puts another picture under the same name. Released questions then show the new one without a new release; frozen exams keep their copy.",
        "Only an image nothing uses can be deleted, so that no question loses its figure.",
      ],
      tour: [
        { target: "img-search", title: "Search", text: "By the image's name or the identifier of a question showing it." },
        { target: "img-filter", title: "Unused and missing", text: "Shows only images nothing uses, or names whose file is missing." },
        { target: "img-grid", title: "The images", text: "Each tile with the number of questions and vignettes showing the image. A click shows it on the right." },
        { target: "img-sheet", title: "One image", text: "Large, with size and use; here you rename, replace or delete it." },
        { target: "img-add", title: "Add image", text: "Copies a PNG, SVG or JPEG file into the pool." },
      ],
    },
  },

  "/questions": {
    de: {
      title: "Fragen",
      intro: "Hier schreibst und pflegst du die Fragen der Pools des aktuellen Moduls. Eine Frage steht rechts so da, wie sie im Heft aussieht, und wird genau dort bearbeitet.",
      points: [
        "Suche und Filter grenzen die Liste ein; mehrere Werte in einem Filter gelten als „oder“, mehrere Filter als „und“. Klausurvarianten stehen eingerückt unter ihrer Quizfrage und lassen sich einklappen.",
        "Ein Klick auf einen Text der Frage macht ihn zu einem Feld mit seinem Markdown; der Haken, Strg+Enter oder ein Klick daneben speichert, Escape verwirft. Formeln schreibst du als LaTeX zwischen $ und $, abgesetzt zwischen $$ und $$.",
        "Die Labels neben der Kennung sind die Einstellungen der Frage: Thema, Typ, Niveau, Zeit, Status und Verwendung. Ein Klick öffnet die Auswahl; im Status liegen Freigeben, Freigabe zurücknehmen und Ausmustern. „Entwürfe freigeben“ über der Liste gibt alle Entwürfe frei, die die Liste gerade zeigt, etwa nach einem Filter; Fragen mit Fehlern bleiben Entwurf. Ein neues Thema verschiebt die Frage mit ihren Klausurvarianten dorthin, die Kennung bleibt.",
        "„Details“ zeigt Begründungen, den Merksatz für das Quiz, Bewertungshinweise, Abbildungen und Code, die Herkunft, die Prüfung mit KI und alle Befunde.",
        "Eine Beschriftungsfrage zeigt eine Abbildung, in der die Beschriftungen durch Markierungen wie a), b), c) ersetzt sind; die Studierenden schreiben zu jeder den Begriff. Du legst je Markierung den erwarteten Begriff und andere, die auch zählen, fest; im Heft kreuzt die Korrektur je Markierung richtig, falsch oder halb richtig an. Die Abbildung mit den Markierungen bereitest du selbst vor.",
        "Mit den Pfeilen über der Frage, Alt+←/→ oder Bild ↑/↓ blätterst du durch die Liste, auch wenn sie ausgeblendet ist.",
      ],
      tour: [
        { target: "q-search", title: "Suchen", text: "Sucht in Fragetext, Antworten, Begründungen und Kennung, in allen Sprachen." },
        { target: "q-language", title: "Sprache", text: "Zeigt alle Fragen in einer Sprache, in der Liste und beim Bearbeiten. Die Wahl bleibt, bis du sie änderst; DE und EN an einer Frage stellen dasselbe um." },
        { target: "q-filters", title: "Filter", text: "Jeder Filter nennt seinen Namen und zeigt blau, was gewählt ist. Mehrere Werte in einem Filter bedeuten „oder“." },
        { target: "q-count", title: "Anzahl und Ansicht", text: "Wie viele Fragen die Liste zeigt und wie viele Varianten eingeklappt sind. Daneben: Filter zurücksetzen, alle Varianten ein- und ausklappen, Liste und Statistik ein- und ausblenden." },
        { target: "q-group", title: "Gruppieren", text: "Fasst die Fragen nach Thema, Typ, Niveau, Status, Verwendung, Zeit oder Befunden zusammen. Ein Klick auf eine Gruppe klappt sie ein oder aus, der Knopf daneben alle auf einmal. Dieselbe Wahl gibt es bei „Fragen hinzufügen“ in der Klausur." },
        { target: "q-list", title: "Die Liste", text: "Ein Klick zeigt eine Frage rechts; die Pfeiltasten wandern durch die Liste. Die Kante rechts lässt sich ziehen, um die Liste breiter oder schmaler zu machen." },
        { target: "q-nav", title: "Blättern", text: "Vor und zurück in der Reihenfolge der Liste, auch mit Alt+←/→ oder Bild ↑/↓." },
        { target: "q-labels", title: "Einstellungen als Labels", text: "Thema, Typ, Niveau, Zeit, Status und Verwendung. Ein Klick auf ein Label öffnet seine Auswahl; jede Wahl ist sofort gespeichert." },
        { target: "q-status", title: "Status und Freigabe", text: "Hier gibst du die Frage als prüfende Person frei, nimmst deine Freigabe zurück oder musterst sie aus. Eine Freigabe bleibt, auch wenn die Frage später geändert wird." },
        { target: "q-stem", title: "In der Frage bearbeiten", text: "Ein Klick auf einen Text öffnet sein Markdown. Der Haken oder Strg+Enter speichert, Escape verwirft. Das Kästchen einer Antwort markiert sie als richtig." },
        { target: "q-details", title: "Details", text: "Blendet unter der Frage alles Weitere ein: Begründungen, Merksatz, Abbildungen und Code, Abdeckung, KI-Prüfung, Befunde und Herkunft." },
        { target: "q-more", title: "Weitere Aktionen", text: "Klausurvariante anlegen, die Datei im Editor öffnen oder einen Entwurf löschen." },
        { target: "q-new", title: "Neue Frage", text: "Fragt nach Pool, Thema und Typ und öffnet die neue Frage gleich zum Schreiben." },
      ],
    },
    en: {
      title: "Questions",
      intro: "Here you write and look after the questions of the current module's pools. A question is shown on the right as it reads in the booklet, and it is edited right there.",
      points: [
        "Search and filters narrow the list; several values in one filter count as “or”, several filters as “and”. Exam variants stand indented below their quiz question and can be folded away.",
        "A click on a text of the question turns it into a field with its Markdown; the tick, Ctrl+Enter or a click elsewhere saves, Escape discards. Formulas are LaTeX between $ and $, set apart between $$ and $$.",
        "The labels next to the identifier are the question's settings: concept, type, level, time, status and use. A click opens the choice; the status holds release, withdrawing your release and retiring. “Release drafts” above the list releases every draft the list shows right now, for example after a filter; questions with errors stay drafts. Another concept moves the question there with its exam variants; the identifier stays.",
        "“Details” shows rationales, the takeaway for the quiz, marking notes, figures and code, where the question comes from, the check with AI and all findings.",
        "A labelling question shows a figure whose labels are replaced by markers such as a), b), c); students write the term for each. For each marker you set the expected term and others that count as well; in the booklet the examiner ticks right, wrong or half right per marker. You prepare the figure with its markers yourself.",
        "The arrows above the question, Alt+←/→ or Page Up/Down page through the list, also while it is hidden.",
      ],
      tour: [
        { target: "q-search", title: "Search", text: "Searches question texts, answers, rationales and identifiers, in all languages." },
        { target: "q-language", title: "Language", text: "Shows every question in one language, in the list and while editing. The choice stays until you change it; DE and EN at a question switch the same." },
        { target: "q-filters", title: "Filters", text: "Each filter names itself and shows in blue what is chosen. Several values in one filter mean “or”." },
        { target: "q-count", title: "Count and view", text: "How many questions the list shows and how many variants are folded away. Next to it: clear filters, fold all variants, show or hide the list and the statistics." },
        { target: "q-group", title: "Group", text: "Gathers the questions by concept, type, level, status, use, time or findings. A click on a group folds it away or opens it, the button next to the choice does so for all of them. The same choice is there under “Add questions” in an exam." },
        { target: "q-list", title: "The list", text: "A click shows a question on the right; the arrow keys move through the list. Drag its right edge to make it wider or narrower." },
        { target: "q-nav", title: "Paging", text: "Back and forth in the order of the list, also with Alt+←/→ or Page Up/Down." },
        { target: "q-labels", title: "Settings as labels", text: "Concept, type, level, time, status and use. A click on a label opens its choice; every choice is saved at once." },
        { target: "q-status", title: "Status and release", text: "Release the question as an examiner, withdraw your release or retire it. A release stays when the question is changed later." },
        { target: "q-stem", title: "Edit in the question", text: "A click on a text opens its Markdown. The tick or Ctrl+Enter saves, Escape discards. An answer's box marks it as correct." },
        { target: "q-details", title: "Details", text: "Shows everything else below the question: rationales, the takeaway, figures and code, coverage, the AI check, findings and origin." },
        { target: "q-more", title: "More actions", text: "Create an exam variant, open the file in an editor, or delete a draft." },
        { target: "q-new", title: "New question", text: "Asks for pool, concept and type and opens the new question for writing." },
      ],
    },
  },

  "/exams": {
    de: {
      title: "Klausuren",
      intro: "Hier stellst du die Klausuren des aktuellen Moduls zusammen, druckst sie und liest danach die Scans ein: als Klausurheft mit Antwortbogen oder mit Kästchen direkt unter den Fragen, dazu den Lösungsschlüssel.",
      points: [
        "„Neue Klausur“ fragt nach Titel, Datum, Sprache und Antwortform; ein Klick auf eine Klausur öffnet sie.",
        "Links stehen die Fragen der Pools, anfangs nur die für Klausuren. Das Plus hängt eine Frage an, ziehen setzt sie an eine bestimmte Stelle; Fragen in der Klausur sind grün hinterlegt und lassen sich mit „Fragen der Klausur ausblenden“ aus der Liste nehmen.",
        "Rechts steht die Klausur so, wie das Heft sie zeigt. Am Griff ziehst du eine Frage an einen anderen Platz; Niveau und Zeit sind Labels, die Punkte folgen der Zeit, bis du sie selbst setzt.",
        "Ein Klick auf eine Frage, rechts in der Klausur oder links in der Liste, findet sie auf der anderen Seite und rahmt sie auf beiden; links klappt sie ihre Antworten aus, rechts zeigt sie sie auch dann, wenn die Antworten ausgeblendet sind.",
        "„Abschnitt“ teilt die Klausur in Teile, etwa Teil A und Teil B, wahlweise mit einem oder mehreren Themen, die die Liste links filtern. Die Gliederung zeigt die ganze Klausur auf einem Bildschirm.",
        "Der Bauplan legt fest, wie viele Fragen welches Themas und Niveaus die Klausur haben soll. „Fragen ziehen“ füllt die Klausur danach mit freigegebenen Fragen, jede geht in den Abschnitt ihres Themas, und von den Varianten einer Frage kommt höchstens eine hinein. Fragen, die schon in einer anderen Klausur des Semesters stehen, etwa der Probeklausur, bleiben draußen. Der Pfeil an einer Frage tauscht sie gegen eine andere desselben Themas.",
        "„Mischen“ gibt jedem Heft eine eigene Reihenfolge der Fragen innerhalb ihres Abschnitts und der Antwortoptionen, entweder in vier Gruppen A bis D oder für jedes Heft eigen; Fragen, deren Antworten aufeinander aufbauen, behalten ihre Reihenfolge. Ohne Mischen und mit Antworten unter den Fragen lassen sich unter „Buchstaben“ die Buchstaben a, b, c … neben den Antworten weglassen.",
        "Mit der Teilnehmendenliste aus dem Prüfungssystem bekommt jede Person ein Heft mit Name und Matrikelnummer, dazu kommen Reserveexemplare ohne Namen. Liest du später einen neueren Export ein, behalten alle ihre Heftnummer. Im Druckdialog lassen sich trotz Liste anonyme Hefte wählen; dann sucht Markwise beim Einlesen die angekreuzte Matrikelnummer in der Liste und legt Nummern, die dort fehlen oder doppelt vorkommen, als Zweifelsfall vor. Kürzere Matrikelnummern beginnen im Raster links, die Spalten rechts bleiben leer.",
        "„Einfrieren“ kopiert die freigegebenen Fragen, wie sie jetzt sind, in den Klausurordner; danach stehen Fragen, Punkte, Prüfende und Mischung fest, wie es § 5 Abs. 3 AT verlangt, und Änderungen in den Pools berühren die Klausur nicht mehr.",
        "„Drucken“ setzt die Hefte als PDF in den Klausurordner, mit Eckmarken und einem Seitencode in der Fußzeile zum Einlesen der Scans. Mit „Jedes Heft zusätzlich als eigene PDF“ liegt jedes Heft außerdem als eigene Datei im Unterordner „Einzelne Hefte“; als einzelne Aufträge gedruckt, heftet der Drucker jedes Heft für sich.",
        "„Scans“ führt nach dem Druck zur Seite Scans, wo du die ausgefüllten Hefte einliest; die Noten stehen danach unter Ergebnisse. Beide Seiten arbeiten mit der Klausur, die hier geöffnet ist.",
      ],
      tour: [
        { target: "exams-new", title: "Neue Klausur", text: "Fragt nach Titel, Datum, Sprache und ob die Antworten auf einen eigenen Bogen oder unter die Fragen kommen." },
        { target: "exams-list", title: "Die Klausuren", text: "Jede Klausur des Moduls mit Datum, Sprache, Fragen und Punkten. Ein Klick öffnet sie." },
        { target: "exam-settings", title: "Angaben zur Klausur", text: "Titel, Datum, Sprache, Antwortform und Prüfende. Ein neuer Titel oder ein neues Datum benennt den Ordner der Klausur mit um." },
        { target: "exam-shuffle", title: "Mischen", text: "Nicht mischen, vier Gruppen A bis D, jedes Heft eigen oder nur die Antwortoptionen. Gemischt wird innerhalb der Abschnitte; der Lösungsschlüssel nennt die Antworten je Gruppe oder Heft." },
        { target: "exam-scoring", title: "Mehrfachwahl", text: "Wie eine Frage mit mehreren richtigen Antworten zählt: alles oder nichts, oder Teilpunkte je richtigem Kreuz, wobei ein falsches Kreuz einen Anteil zurücknimmt, nie unter null. Steht mit dem Einfrieren fest, wie es § 5 Abs. 3 c AT verlangt, und das Deckblatt nennt die Regel unter „So wird bewertet“." },
        { target: "exam-participants", title: "Teilnehmende", text: "Liest den Export des Prüfungssystems (CSV, Text oder Excel, auch die Prüfungsanmeldungen aus HISinOne mit ihrer Titelzeile). Markwise errät die Spalten für Matrikelnummer und Name und merkt sich deine Wahl je Modul." },
        { target: "exam-blueprint", title: "Bauplan", text: "Je Zeile ein Thema, wahlweise ein Niveau, die Anzahl und feste Punkte. „Fragen ziehen“ füllt die Klausur danach; rechts steht, wie viele sie schon hat." },
        { target: "exam-totals", title: "Summen und Prüfung", text: "Fragen, Punkte und Bearbeitungszeit, dazu Hinweise, wenn etwas nicht stimmt, etwa zwei Varianten derselben Frage oder eine noch nicht freigegebene Frage." },
        { target: "exam-compact", title: "Angaben ein- und ausblenden", text: "Blendet Angaben und Bauplan aus, damit die Fragen mehr Platz haben; die Leiste mit Titel und Datum und die Summen bleiben stehen. Markwise merkt sich die Wahl." },
        { target: "exam-picker", title: "Fragen hinzufügen", text: "Suche und Filter wie auf der Fragenseite, auch nach Vignette. Wählst du in der Klausur eine Frage einer Vignette oder die Vignette selbst, zeigt die Liste die Fragen dieser Vignette, bis du den Hinweis darüber schließt. Das Plus hängt eine Frage an, ziehen setzt sie an die gewünschte Stelle. Die Fragen einer Vignette stehen leicht eingerückt unter ihr; die Vignette ziehst oder fügst du wie eine Frage ein. Eine Frage, deren Vignette noch fehlt, bringt sie mit, und steht die Vignette schon in der Klausur, kommt die Frage an das Ende ihres Blocks. „Gruppieren nach“ fasst die Fragen etwa nach Thema oder Typ zusammen, die Gruppen klappen einzeln oder alle auf einmal ein. Ein Rechtsklick auf eine Zeile oder ihr ⋯ öffnet ein Menü mit Vorschau, Bearbeiten und Freigeben; ein Entwurf trägt ein gelbes Etikett. Darunter blendest du Fragen aus, die schon in der Klausur stehen." },
        { target: "exam-list", title: "Die Klausur", text: "So sieht das Heft aus, dazu in Grün die Lösung jeder Frage. Am Griff links ziehst du eine Frage an einen anderen Platz; Thema, Niveau und Zeit öffnen per Klick ihre Auswahl, die Punkte änderst du direkt. Rechtsklick oder ⋯ bietet Vorschau, Bearbeiten, Freigeben und Tauschen." },
        { target: "exam-section", title: "Abschnitte", text: "Teilt die Klausur in Teile mit Titel, Hinweis und optional einem oder mehreren Themen; die Summen stehen an jedem Abschnitt." },
        { target: "exam-vignette", title: "Vignetten", text: "Nimmt eine Vignette in die Klausur; Fragen, die man auf sie zieht, gehören danach zu ihr, und sie wandert mit ihnen als Block." },
        { target: "exam-view", title: "Fragen oder Gliederung", text: "Die Gliederung zeigt eine Zeile je Frage, gut zum Ordnen der ganzen Klausur. Der Pfeil daneben blendet die Antworten aus." },
        { target: "exam-freeze", title: "Einfrieren", text: "Kopiert die Fragen in den Klausurordner, damit die Klausur feststeht. „Auftauen“ nimmt das zurück, solange sie nicht geschrieben ist." },
        { target: "exam-scans", title: "Scans", text: "Nach der Klausur: führt zur Seite Scans, um die gescannten Hefte einzulesen. Geht erst, wenn die Klausur gedruckt ist." },
        { target: "exam-preview", title: "Vorschau", text: "Öffnet ein Musterheft im Browser, ohne Namen und ungemischt. Neu laden setzt es mit dem aktuellen Stand neu; der Knopf dort wird blau, sobald sich die Klausur geändert hat. Der Lösungsschlüssel ist einen Klick entfernt." },
        { target: "exam-print", title: "Drucken", text: "Setzt Klausurheft, Antwortbogen und Lösungsschlüssel als PDF in den Klausurordner." },
      ],
    },
    en: {
      title: "Exams",
      intro: "Here you put together the exams of the current module, print them and afterwards read the scans: as a booklet with an answer sheet or with the boxes right below the questions, together with the answer key.",
      points: [
        "“New exam” asks for title, date, language and answer form; a click on an exam opens it.",
        "On the left are the questions of the pools, at first only those meant for exams. The plus adds a question at the end, dragging puts it at a chosen place; questions in the exam have a green background, and “Hide questions in the exam” takes them off the list.",
        "On the right the exam is shown as the booklet shows it. Drag a question by its handle to another place; level and time are labels, and the points follow the time until you set them yourself.",
        "A click on a question, on the right in the exam or on the left in the list, finds it on the other side and frames it on both; on the left it unfolds its answers, on the right it shows them even while the answers are hidden.",
        "“Section” divides the exam into parts such as Part A and Part B, optionally with one or more concepts that filter the list on the left. The outline shows the whole exam on one screen.",
        "The blueprint says how many questions of which concept and level the exam should have. “Draw questions” fills the exam by it with released questions: each goes into the section about its concept, and of the variants of one question at most one gets in. Questions already in another exam of the semester, such as the mock exam, stay out. The arrows on a question swap it for another of the same concept.",
        "“Shuffle” gives each booklet its own order of the questions within their section and of the options, either in four groups A to D or for every booklet; questions whose options build on each other keep their order. Without shuffling and with the answers below the questions, “Letters” can leave out the letters a, b, c … beside the options.",
        "With the participant list from the examination system every person gets a booklet with name and student number, followed by spare booklets without a name. If you read a newer export later, everyone keeps their booklet number. The print dialog can make anonymous booklets despite the list; Markwise then looks the ticked student number up in the list when reading the scans and shows numbers missing there or carried twice as doubtful cases. Shorter student numbers start at the left of the grid, and the columns on the right stay empty.",
        "“Freeze” copies the released questions as they are now into the exam folder; from then on questions, points, examiners and shuffling are fixed, as § 5 (3) of the general examination regulations requires, and changes in the pools no longer touch the exam.",
        "“Print” typesets the booklets as PDF files in the exam folder, with corner marks and a page code in the footer for reading the scans. With “Each booklet also as a PDF of its own”, each booklet also lies as a file of its own in the subfolder “Single booklets”; printed as single jobs, the printer staples each booklet by itself.",
        "“Scans” leads, once the exam is printed, to the page Scans, where you read the completed booklets; the grades are then under Results. Both pages work on the exam that is open here.",
      ],
      tour: [
        { target: "exams-new", title: "New exam", text: "Asks for title, date, language and whether the answers go on an answer sheet or below the questions." },
        { target: "exams-list", title: "The exams", text: "Every exam of the module with date, language, questions and points. A click opens it." },
        { target: "exam-settings", title: "About the exam", text: "Title, date, language, answer form and examiners. A new title or date renames the exam's folder too." },
        { target: "exam-shuffle", title: "Shuffle", text: "Don't shuffle, four groups A to D, each booklet its own, or the options only. Shuffling stays within the sections; the answer key gives the answers per group or booklet." },
        { target: "exam-scoring", title: "Multiple choice", text: "How a question with several correct answers scores: all or nothing, or partial points per right tick, where a wrong tick takes a share back, never below zero. Fixed by freezing, as § 5 (3) c AT requires, and the cover states the rule under “How answers are scored”." },
        { target: "exam-participants", title: "Participants", text: "Reads the examination system's export (CSV, text or Excel, also the exam registrations from HISinOne with their title line). Markwise guesses the columns for student number and name and remembers your choice per module." },
        { target: "exam-blueprint", title: "Blueprint", text: "One row per concept, optionally a level, the count and fixed points. “Draw questions” fills the exam by it; on the right you see how many it has already." },
        { target: "exam-totals", title: "Totals and checks", text: "Questions, points and answering time, and notes when something is wrong, such as two variants of the same question or a question not released yet." },
        { target: "exam-compact", title: "Show and hide the details", text: "Hides the details and the blueprint, so that the questions get more room; the bar with title and date and the totals stay. Markwise remembers the choice." },
        { target: "exam-picker", title: "Add questions", text: "Search and filters as on the Questions page, also by vignette. When you choose a question of a vignette in the exam, or the vignette itself, the list shows the questions of that vignette until you close the note above it. The plus adds a question, dragging puts it where you want it. The questions of a vignette stand slightly in below it, and the vignette is dragged or added like a question. A question whose vignette is not in the exam yet brings it along, and if the vignette is there already, the question goes to the end of its block. “Group by” gathers the questions by concept, type and more, and the groups fold away one by one or all at once. A right-click on a row, or its ⋯, opens a menu with preview, edit and release; a draft carries a yellow label. Below them you hide questions already in the exam." },
        { target: "exam-list", title: "The exam", text: "This is how the booklet looks, with each question's solution in green. Drag a question by the handle on its left; concept, level and time open their choice on a click, the points are changed right there. A right-click or ⋯ offers preview, edit, release and swapping." },
        { target: "exam-section", title: "Sections", text: "Divides the exam into parts with a title, a note and optionally one or more concepts; each section shows its totals." },
        { target: "exam-vignette", title: "Vignettes", text: "Takes a vignette into the exam; questions dropped on it belong to it, and it moves with them as one block." },
        { target: "exam-view", title: "Questions or outline", text: "The outline shows one line per question, handy for ordering the whole exam. The arrow next to it hides the answers." },
        { target: "exam-freeze", title: "Freeze", text: "Copies the questions into the exam folder so that the exam is fixed. “Unfreeze” takes that back as long as it has not been written." },
        { target: "exam-scans", title: "Scans", text: "After the exam: leads to the page Scans to read the scanned booklets. Possible once the exam has been printed." },
        { target: "exam-preview", title: "Preview", text: "Opens a sample booklet in the browser, without a name and unshuffled. Reloading typesets it again with the current state; the button there turns blue as soon as the exam has changed. The answer key is one click away." },
        { target: "exam-print", title: "Print", text: "Typesets booklet, answer sheet and answer key as PDF files in the exam folder." },
      ],
    },
  },

  "/scans": {
    de: {
      title: "Scans",
      intro: "Nach der Klausur liest du hier die gescannten Hefte ein und entscheidest, was Markwise nicht sicher lesen konnte. Der Schritt zwischen Klausuren und Ergebnissen.",
      points: [
        "Oben wählst du die Klausur; voreingestellt ist die, die unter Klausuren offen ist. „Zur Klausur“ springt zu ihr zurück.",
        "Liest die ausgefüllten Hefte als PDF vom Kopierer ein, in beliebiger Reihenfolge und in mehreren Stapeln. Jede Seite findet über ihren Seitencode ihr Heft, Seiten aus älteren Drucken über ihren QR-Code; was nicht eindeutig ist, etwa ein ausgefülltes Kästchen, eine unklare Matrikelnummer oder eine Punkteleiste ohne Kreuz, kommt als Zweifelsfall mit Bildausschnitt, den du mit der Tastatur entscheidest; bei einer Freitextantwort zeigt er die ganze Antwort, sodass du sie am Bildschirm bewerten kannst. Seiten ohne Heft, doppelte und fehlende Seiten stehen rechts als Hinweise.",
        "Rechts steht je Heft, ob alle Seiten da sind und wie viele Fälle noch offen sind, darunter die eingelesenen Dateien. Eine Datei lässt sich wieder entfernen; deine Entscheidungen bleiben.",
        "„Hefte“ zeigt jedes Heft Seite für Seite, gerade gerückt und aufrecht, mit dem, was gelesen wurde; das lässt sich ausblenden. Filter zeigen die Hefte mit Korrekturen, nach Art getrennt (Kreuz der Studierenden unklar, Matrikelnummer, Prüferkreuz fehlt oder unklar, am Heft korrigiert), mit offenen Fällen oder mit Auswahlfragen ganz ohne Kreuz, was unwahrscheinlich ist, weil sich Raten immer lohnt. Ein Klick auf ein Antwortkästchen korrigiert es, auch wenn Markwise es klar gelesen hat; die Korrektur ist eine Entscheidung wie jede andere.",
      ],
      tour: [
        { target: "scans-exam", title: "Die Klausur", text: "Welche Klausur du einliest. Die Wahl gilt auch für Ergebnisse und für die Klausurseite." },
        { target: "scans-read", title: "Scans einlesen", text: "Wählt eine PDF vom Kopierer. Mehrere Stapel nacheinander gehen, in beliebiger Reihenfolge." },
        { target: "scans-cases", title: "Zweifelsfälle", text: "Ein Fall nach dem anderen mit Bildausschnitt. X für angekreuzt, L für leer, Ziffern für Punkte, R, H und F für richtig, halb und falsch bei Beschriftungen; die Pfeile blättern." },
        { target: "scans-booklets", title: "Hefte und Dateien", text: "Je Heft, ob es vollständig ist und was offen ist, dazu die eingelesenen Dateien und Hinweise auf fehlende oder doppelte Seiten." },
        { target: "scans-mode", title: "Zweifelsfälle oder Hefte", text: "„Hefte“ zeigt jedes Heft Seite für Seite, so wie es eingelesen wurde: gerade gerückt, aufrecht und in der Reihenfolge der Seiten. „Im Heft zeigen“ an einem Zweifelsfall springt an seine Stelle." },
        { target: "scans-filter", title: "Hefte filtern", text: "Alle Hefte, Hefte mit Korrekturen, getrennt nach unklarem Kreuz der Studierenden, Matrikelnummer, fehlendem oder unklarem Prüferkreuz und Korrekturen am Heft, Hefte mit offenen Fällen oder Auswahlfragen ganz ohne Kreuz. Die Treffer im gewählten Heft stehen über den Seiten; ein Klick springt hin." },
        { target: "scans-marks", title: "Erkennung", text: "Zeichnet ein, was gelesen wurde: blau angekreuzt, grün die Kreuze der Prüfenden, gelb gestrichelt offen, orange entschiedene Zweifelsfälle, rot am Heft korrigiert, rot gepunktet eine Frage ohne Kreuz. Ein Klick auf ein Antwortkästchen korrigiert es; Strg+Z nimmt das zurück." },
      ],
    },
    en: {
      title: "Scans",
      intro: "After the exam you read the scanned booklets here and decide what Markwise could not read for certain. The step between Exams and Results.",
      points: [
        "At the top you choose the exam; preset is the one open under Exams. “To the exam” goes back to it.",
        "Reads the completed booklets as PDF from the copier, in any order and in several batches. Each page finds its booklet by its page code, pages of older prints by their QR code; whatever is not clear, such as a filled-in box, an unclear student number or a point strip without a cross, comes as a doubtful case with an image crop that you decide with the keyboard; for a free-text answer it shows the whole answer, so that you can mark it on the screen. Pages without a booklet, pages scanned twice and missing pages are listed on the right as notes.",
        "On the right, each booklet shows whether all its pages are there and how many cases are still open, with the files read below. A file can be removed again; your decisions stay.",
        "“Booklets” shows each booklet page by page, straightened and upright, with what was read drawn on it; that can be hidden. Filters show the booklets with corrections, by kind (student's tick unclear, student number, examiner's tick missing or unclear, corrected in the booklet), with open cases, or with choice questions with no tick at all, which is unlikely since guessing always pays. A click on an answer box corrects it, even where Markwise read it clearly; the correction is a decision like any other.",
      ],
      tour: [
        { target: "scans-exam", title: "The exam", text: "Which exam you read. The choice holds for Results and the exam page too." },
        { target: "scans-read", title: "Read scans", text: "Chooses a PDF from the copier. Several batches one after the other are fine, in any order." },
        { target: "scans-cases", title: "Doubtful cases", text: "One case after the other with an image crop. X for ticked, L for empty, digits for points, R, H and F for right, half and wrong in labelling; the arrows page." },
        { target: "scans-booklets", title: "Booklets and files", text: "For each booklet whether it is complete and what is open, with the files read and notes on missing or doubled pages." },
        { target: "scans-mode", title: "Doubtful cases or booklets", text: "“Booklets” shows each booklet page by page as it was read: straightened, upright and in the order of its pages. “Show in the booklet” at a doubtful case goes to its place." },
        { target: "scans-filter", title: "Filter the booklets", text: "All booklets, booklets with corrections, by a student's unclear tick, the student number, an examiner's missing or unclear tick and corrections made in the booklet, booklets with open cases, or choice questions with no tick at all. What matches in the chosen booklet stands above the pages; a click goes there." },
        { target: "scans-marks", title: "What was read", text: "Draws what was read: blue ticked, green the examiners' ticks, yellow dashed open, orange decided doubtful cases, red corrected in the booklet, red dotted a question without a tick. A click on an answer box corrects it; Ctrl+Z takes that back." },
      ],
    },
  },

  "/results": {
    de: {
      title: "Ergebnisse",
      intro: "Punkte, Bestehensgrenze und Noten der Klausur, die Aufgabenanalyse und die Ergebnisliste für Excel. Die Seite rechnet jedes Mal neu, wenn du sie öffnest.",
      points: [
        "Oben wählst du die Klausur, wie unter Scans.",
        "Markwise rechnet nach § 5 Abs. 3 AT: Bestehensgrenze 60 % der Punkte oder 80 % des Durchschnitts, je nachdem, was niedriger ist, und die Noten aus dem Anteil der Punkte über der Grenze. Solange Zweifelsfälle offen sind oder Seiten fehlen, ist das Ergebnis als vorläufig markiert. Die Aufgabenanalyse zeigt auffällige Fragen; eine gestrichene zählt für niemanden, und wer dadurch schlechter würde, behält die Note ohne Streichung. „Ergebnisliste“ schreibt eine Excel-Datei in den Klausurordner, in der Sprache der Oberfläche: Noten je Heft, Punkte je Frage, Aufgabenanalyse und einen Überblick mit Notenverteilung.",
        "„Ergebnisliste (Excel)“ schreibt Ergebnisse.xlsx in den Klausurordner, in der Sprache der Oberfläche, und öffnet sie: Noten je Heft, Punkte je Frage, Aufgabenanalyse und Überblick mit Notenverteilung.",
      ],
      tour: [
        { target: "results-exam", title: "Die Klausur", text: "Welche Klausur ausgewertet wird. Die Wahl gilt auch für Scans und die Klausurseite." },
        { target: "results-view", title: "Kennzahlen, Noten, Analyse", text: "Oben die Kennzahlen, links die Noten je Heft und die Verteilung, rechts die Aufgabenanalyse. Ein Häkchen unter „gestrichen“ streicht eine fehlerhafte Frage für alle." },
        { target: "results-write", title: "Ergebnisliste", text: "Schreibt die Excel-Datei in den Klausurordner. Nach einer Streichung noch einmal klicken." },
      ],
    },
    en: {
      title: "Results",
      intro: "Points, pass mark and grades of the exam, the item analysis and the results workbook for Excel. The page works them out again each time you open it.",
      points: [
        "At the top you choose the exam, as on Scans.",
        "Markwise works by § 5 (3) AT: the pass mark is 60 % of the points or 80 % of the mean, whichever is lower, and the grades follow from the share of points above the mark. While doubtful cases are open or pages are missing, the result is marked provisional. The item analysis shows odd questions; a struck one counts for nobody, and whoever would end up worse keeps the grade without the strike. “Results (Excel)” writes an Excel workbook into the exam folder, in the language of the interface: grades per booklet, points per question, item analysis and an overview with the grade distribution.",
        "“Results (Excel)” writes Results.xlsx into the exam folder, in the language of the interface, and opens it: grades per booklet, points per question, item analysis and an overview with the grade distribution.",
      ],
      tour: [
        { target: "results-exam", title: "The exam", text: "Which exam is graded. The choice holds for Scans and the exam page too." },
        { target: "results-view", title: "Figures, grades, analysis", text: "At the top the key figures, on the left the grades per booklet and the distribution, on the right the item analysis. A tick under “struck” strikes a faulty question for everybody." },
        { target: "results-write", title: "Results workbook", text: "Writes the Excel file into the exam folder. Click again after striking a question." },
      ],
    },
  },

  "/settings": {
    de: {
      title: "Einstellungen",
      intro: "Die Einstellungen gelten für diesen Rechner: die Sprache der Oberfläche, dein Name als prüfende Person und, wenn du möchtest, die Hilfe durch ein Sprachmodell.",
      points: [
        "Die Sprache der Oberfläche ist unabhängig von der Sprache einer Klausur; die Hefte stehen immer in der Sprache der Klausur.",
        "Dein Name steht an jeder Freigabe und an den Fragen, die du anlegst oder änderst. Ohne Namen nimmt Markwise deinen Windows-Benutzernamen.",
        "Strg+Z macht die letzte Änderung rückgängig, Strg+Y (oder Strg+Umschalt+Z) wiederholt sie; dasselbe tun die beiden Pfeile oben rechts, die beim Zeigen sagen, was sie zurücknehmen. Das gilt für Fragen, Vignetten, Themen, Bilder, Klausuren, Teilnehmende und Entscheidungen zu Zweifelsfällen, bis Markwise geschlossen wird. In einem Textfeld nimmt Strg+Z das Getippte zurück. Wurde eine Datei inzwischen außerhalb von Markwise geändert, macht Markwise nichts rückgängig und überschreibt nichts. Strg+B klappt das Seitenmenü ein und aus.",
        "Das Sprachmodell ist standardmäßig aus. Eingeschaltet prüft es Fragen und schlägt Übersetzungen, Begründungen und falsche Antworten vor; es sieht nur die Frage selbst mit ihren Abbildungen, nie Scans, Namen oder Noten. Der Schlüssel liegt in der Windows-Anmeldeinformationsverwaltung.",
        "Gibt es eine neuere Fassung, steht im Seitenmenü über den Einstellungen „Version … verfügbar“. Der Dialog zeigt, was neu ist, und „Jetzt aktualisieren“ lädt die neue Fassung herunter, prüft sie und startet Markwise darin neu, was etwa eine Minute dauert. Geht dabei etwas schief, läuft die bisherige Fassung weiter; von Hand aktualisieren geht im selben Dialog. Einstellungen, Pools, Module und Klausuren bleiben dabei unberührt. Beim Start fragt Markwise bei GitHub nach und sendet nichts über dich oder deine Klausuren; abschalten lässt sich das hier.",
      ],
      tour: [
        { target: "settings-language", title: "Sprache", text: "Deutsch oder Englisch für die Oberfläche." },
        { target: "settings-examiner", title: "Dein Name", text: "Steht an deinen Freigaben und an den Fragen, die du anlegst oder änderst." },
        { target: "settings-llm", title: "Sprachmodell", text: "Schaltet die Hilfe durch ein Sprachmodell ein, mit Schlüssel und Modell. Standardmäßig ist sie aus." },
        { target: "settings-updates", title: "Neue Versionen", text: "Markwise fragt beim Start bei GitHub nach einer neueren Fassung; „Jetzt prüfen“ fragt sofort." },
      ],
    },
    en: {
      title: "Settings",
      intro: "The settings apply to this computer: the language of the interface, your name as examiner and, if you like, help from a language model.",
      points: [
        "The interface language is independent of an exam's language; booklets are always in the exam's language.",
        "Your name stands at every release and at the questions you create or change. Without a name, Markwise uses your Windows user name.",
        "Ctrl+Z undoes the last change, Ctrl+Y (or Ctrl+Shift+Z) redoes it; the two arrows at the top right do the same and say, when pointed at, what they take back. This covers questions, vignettes, concepts, images, exams, participants and decisions on doubtful cases, until Markwise is closed. In a text field, Ctrl+Z takes back the typing. If a file was changed outside Markwise in the meantime, Markwise undoes nothing and overwrites nothing. Ctrl+B collapses and expands the side menu.",
        "The language model is off by default. Switched on, it checks questions and proposes translations, rationales and wrong answers; it sees only the question itself with its figures, never scans, names or marks. The key is kept in the Windows Credential Manager.",
        "When there is a newer version, “Version … available” appears in the side menu above Settings. The dialog shows what is new, and “Update now” downloads the new version, tests it and restarts Markwise in it, which takes about a minute. If anything fails, the current version keeps running; updating by hand is offered in the same dialog. Settings, pools, modules and exams are not touched. At start, Markwise asks GitHub and sends nothing about you or your exams; you can switch that off here.",
      ],
      tour: [
        { target: "settings-language", title: "Language", text: "German or English for the interface." },
        { target: "settings-examiner", title: "Your name", text: "Stands at your releases and at the questions you create or change." },
        { target: "settings-llm", title: "Language model", text: "Switches on help from a language model, with key and model. It is off by default." },
        { target: "settings-updates", title: "New versions", text: "At start, Markwise asks GitHub for a newer version; “Check now” asks at once." },
      ],
    },
  },
};

export const helpFor = (path, lang) => HELP[path]?.[lang] ?? HELP[path]?.de ?? null;
