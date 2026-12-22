# Markwise

A desktop app for paper exams: keep a bank of questions, build exams from it, read the scanned answer sheets and turn them into grades. Multiple-choice answers are read automatically; free-text answers are marked by hand on paper, with the points ticked in a box strip that the scan reads as well, and so is each term written next to a marker of a labelling question, ticked right, half right or wrong.

Markwise runs natively on Windows, needs neither Linux nor LaTeX, and is meant to be used by examiners without any technical background. Agents (for example an AI assistant that drafts questions) work with the same data through a command-line interface, and later through a local HTTP interface.

> **Status (October 2026): phase 1 of the [plan](docs/concept.md#plan).** What works today is managing question pools from the command line (creating, listing, checking, importing and deleting questions, setting up modules) and the app window for setting up modules (creating a module with its question pool, opening module folders, adding pools, switching between modules) and for working with questions (search, filters, a preview with the check's findings, creating and editing questions with a live preview and checks while typing). Releasing and retiring questions, exam variants that inherit the settings of their parent, the languages of a pool, and an optional check by a language model are there as well. Building exams, printing, scanning and grading follow; [what is not there yet](#not-there-yet) lists them with their dates. This guide grows with every step, so it always describes what Markwise can do at the time.

## Contents

- [Installation](#installation)
- [Opening the app](#opening-the-app)
- [The four things Markwise works with](#the-four-things-markwise-works-with)
- [Getting started in ten minutes](#getting-started-in-ten-minutes)
- [Writing and editing questions](#writing-and-editing-questions)
- [Checking a pool](#checking-a-pool)
- [Deleting and retiring questions](#deleting-and-retiring-questions)
- [Importing an existing question bank](#importing-an-existing-question-bank)
- [Importing quizzes of the platform](#importing-quizzes-of-the-platform)
- [Modules](#modules)
- [Command reference](#command-reference)
- [Scan test](#scan-test)
- [Not there yet](#not-there-yet)
- [Privacy](#privacy)
- [Development](#development)
- [License](#license)

## Installation

### With the installer

`Markwise-Setup-<version>.exe` sets Markwise up in your own Windows account, in `%LOCALAPPDATA%\Programs\Markwise`, without administrator rights and without Python, with an entry in the Start menu (and on the desktop, if you like). Markwise needs the WebView2 runtime, which is part of Windows 11. Installing a newer version over an older one replaces the program and keeps your settings, which live in `%APPDATA%\Markwise`, and the API key in the Windows credential store. Uninstalling (Settings, Apps) removes only the program; pools, modules and exams are never touched.

The installer contains the app window only. The command line, used by scripts and agents, comes with the installation from the repository below.

To build the installer, in a copy of the repository with the development tools:

```
.venv\Scripts\python -m pip install -e .[build]
.venv\Scripts\python tools\build_installer.py
```

This builds the interface, then the app with PyInstaller into `dist\Markwise`, and, if Inno Setup 6 is installed, the setup file `dist\Markwise-Setup-<version>.exe` from `packaging\markwise.iss`. Without Inno Setup, the folder `dist\Markwise` can be copied to the other computer as it is and started with `Markwise.exe`. On the other computer, `Markwise.exe --selftest <folder>` typesets an invented exam in that folder without opening the window and writes `selftest.txt` there, which says `ok` or why printing failed.

Releases are built on GitHub rather than on a work computer: `.github/workflows/release.yml` runs the tests, builds the app with `toolsuild_installer.py --no-setup --zip`, checks it with `--selftest` and attaches `Markwise-<version>.zip`, with `Bitte zuerst lesen.txt` inside, to the release of the tag. Create the release with its notes first (a draft is fine), then push the tag, which must match the version in `src/markwise/__init__.py`.

A ZIP downloaded with a browser carries the mark of the web, and Explorer's **Extract All** passes it on to every file in it. .NET Framework then refuses to load the assemblies the window needs, and Markwise 0.2.0 stopped at start with *Failed to resolve Python.Runtime.Loader.Initialize*. Since 0.2.1, `Markwise.exe.config` next to the exe (from `packaging/`) lets .NET load them, and the workflow marks every built file this way before the self-test, which loads the window's components without opening it. For an older version, `Get-ChildItem <Markwise folder> -Recurse | Unblock-File` in PowerShell removes the mark. Keep the program folder outside OneDrive, for example in your user folder: Documents and Desktop are usually synchronised, and the program has about 500 files.

### From the repository

Markwise also runs from a copy of this repository with Python 3.12 or newer:

```
git clone https://github.com/winf-hsos/markwise.git C:\code\markwise
cd C:\code\markwise
python -m venv .venv
.venv\Scripts\python -m pip install -e .
```

After that the program is `C:\code\markwise\.venv\Scripts\markwise.exe`. Either call it with its full path, or activate the environment once per terminal, after which plain `markwise` works:

```
C:\code\markwise\.venv\Scripts\activate
markwise --version
```

In PowerShell the activation script is `.venv\Scripts\Activate.ps1`; if the execution policy blocks it, use the full path instead. All examples below assume an activated environment.

### New versions

At start, Markwise asks GitHub whether a newer release has been published and, if so, shows **Version … available** above **Settings** in the side menu. The button opens what is new, and **Update now** does the rest in about a minute (from version 0.6.0 on; an older version is updated by hand once more):

1. Markwise downloads `Markwise-<version>.zip` into the temporary folder and checks its size and the SHA-256 checksum GitHub gives for it.
2. It unpacks the ZIP next to the program folder, as `Markwise.neu`, without touching the running program. Unpacked by Markwise rather than by a browser, the files carry no mark of the web, so Windows asks nothing when they start.
3. It runs the new `Markwise.exe --selftest`, which typesets an invented exam and loads what the window needs. A version that fails it never replaces one that works.
4. It starts the new `Markwise.exe` and closes. The new program waits until the old one has ended, moves the contents of the program folder to `Markwise.alt` (the folder itself stays, since Windows refuses to rename a folder that a console or Explorer window has open), copies itself into the program folder (its own folder it cannot rename while it runs), deletes `Markwise.alt` and starts again from the program folder, which removes `Markwise.neu` and says which version is now running. If any of this fails, the old contents are put back and started, and Markwise says that the update did not work.

Markwise starts no script for this, neither PowerShell nor a batch file: a helper script writing into the program folder is exactly what endpoint protection software quarantines. The folder keeps its name and place, so a Markwise pinned to the taskbar starts the new version. `Markwise.exe --install-zip <zip>` does steps 2 to 4 with a ZIP already at hand; the release build uses it to test the update end to end.

Where nothing can be created next to the program folder, the update stops before it changes anything and the dialog offers to update by hand under **Update by hand instead**: **Download** saves the ZIP into your Downloads folder, writes a text file `Markwise <version> - so aktualisieren.txt` (or `… - how to update.txt`) with the same steps next to it, and shows both in Explorer, so the steps are at hand once Markwise is closed:

1. Close Markwise.
2. Rename the current program folder, for example `Markwise` to `Markwise alt` (right-click, **Rename**).
3. Unpack the ZIP with a right-click and **Extract All …**, entering the folder that held the program folder as the destination. A folder `Markwise` with `Markwise.exe` appears there again.
4. Start `Markwise.exe` in the new folder. A Markwise pinned to the taskbar or in the Start menu starts the new version, since the folder has the same name. If Windows says *Windows protected your PC*, click **More info** and then **Run anyway**.
5. When everything works, delete the renamed old folder.

The dialog and the text file fill in the folders of your computer. Settings, question pools, modules and exams are not touched: they live in `%APPDATA%\Markwise` and in the folders where you created them, not in the program folder. **Settings** shows the result of the last check under **New versions**, checks again on request and can switch the check at start off. When Markwise runs from the repository, it shows the new version too but offers neither update nor download; update with `git pull` and `pip install -e .` there.

## Opening the app

```
markwise app
```

opens Markwise in its own window (it uses the WebView2 runtime that is part of Windows 11). To keep it at hand, right-click the Markwise button in the taskbar while the window is open and choose **Pin to taskbar**: the window tells Windows how to start it again, so the pinned entry is called Markwise, has its icon and opens the window without a console, also when Markwise runs from Python. `markwise shortcut` creates an entry in the Start menu instead; on computers with strict endpoint protection, which may take a script that writes a shortcut for an attack, pinning is the safer way.

### Help and tour

The **?** at the right of the top bar, or **F1**, opens the help for the page that is open: what the page is for and its main steps in a few sentences. **Start the tour** in it darkens the page and shows its parts one after another, each framed and with a card that says what it does; **Next** and **Back**, or the arrow keys and Enter, move through it, **End** or Escape stop it. A part that is not on the page at the moment, such as a question when none is chosen, is skipped. The first time a page is opened on a computer, a small card at the bottom right offers its tour once.

The texts live in `frontend/src/lib/help.js`, in German and English, and each step names the element it points at by a `data-tour` mark in the pages; `tests/test_help.py` checks that every step still finds its mark, so that a changed page cannot leave a step pointing at nothing.

### Undo and redo

**Ctrl+Z** undoes the last change and **Ctrl+Y** (or **Ctrl+Shift+Z**) redoes it, step by step; the two arrows at the right of the top bar do the same and say, when pointed at, what they would take back, and a short message names what was undone. Every change made in the app counts: editing, creating, releasing, retiring or deleting questions, vignettes, concepts and images, everything about an exam (its settings, questions, sections, vignettes, a new title that moves its folder, drawing, freezing), participants read in or removed, decisions on doubtful cases and questions struck in grading. In a text field, Ctrl+Z takes back the typing in it as usual. The open page reads again what it shows.

Markwise keeps the history while it runs, for the last 50 changes, and in memory only. It watches the files a change writes in the current module and its pools, with their content before and after, and undoing writes the content before back. If one of those files was changed outside Markwise in the meantime (by another program, a colleague through OneDrive, or the command line), Markwise undoes nothing, says which file it was and drops the history, so that nothing done elsewhere is overwritten. Printing, reading scans and writing results are not part of it; their files stay as they are.

### Setting up a module

On the **Modules** page, **New module** asks for:

- the **name** and a **short name** (Markwise suggests one from the capitalised words of the name; type your own if you prefer, for example `DuP`),
- optionally an **English name**: an exam in English prints it on its cover and answer key instead of the name. Without it, an English exam prints the name and its check warns about it,
- the **module folder**: the folder where you keep the module's documents anyway, because the exams with names, scans and grades will go there later. It may already contain other files; Markwise only adds `module.toml`. A folder that does not exist yet is created.
- the **question pool**, in one of three ways:
  - **New pool**: an empty pool in a folder of its own, with a name and the languages of its questions (German, English or both).
  - **Existing pool**: a folder that already holds a `pool.toml`, for example a pool a colleague shared with you.
  - **Import an earlier pool**: the `pool.toml` of a question bank in the earlier YAML format, and a folder for the new pool. The questions are copied and converted; the earlier pool stays unchanged (see [Importing an existing question bank](#importing-an-existing-question-bank)).

**Browse …** next to each path opens the Windows folder dialog; you can also paste a path. Below the field Markwise says what the folder holds, for example that it will be created or already holds a pool. If something is missing or does not fit, the dialog says what to change, and nothing is created until everything fits.

The new module becomes the **current module**, shown in the top bar. Every module in the list shows its folder and its pools with their languages (DE, EN) and number of questions; pointing at a pool shows **Languages**, **Show in Explorer** and **Detach pool** (detaching leaves the pool's questions untouched).

**Languages of a pool.** All questions of a pool are written in the same languages, so the language is set at the pool, not at the single question. **Languages** at the pool changes them. A language you add needs texts in every question afterwards; until they are written, the check reports them as missing, and Markwise tells you how many questions are affected. A language you drop is no longer shown or checked, but its texts stay in the files, so that nothing is lost if you add it again. The **⋯** menu of a module offers **Change name** (name, short name and English name, also for modules created before), **Add pool** (the same three ways as above), **Show in Explorer** and **Remove from list**, which only removes the entry from the list and leaves the folder as it is.

**Open folder** adds a module folder that already has a `module.toml`, for example after copying it from another computer. If the folder turns out to be a question pool, Markwise offers to create a new module with that pool instead.

To switch modules, choose one in the menu of the top bar or click **Make this the current module** in the list.

### Browsing questions

The **Questions** page lists every question in the pools of the current module. The line under the title names the pools.

- **Search** looks for every word you type in the question text, the options, the feedback and the identifier, in all languages of the pool. `led farbe` finds questions that mention both.
- **Filters** narrow the list by pool (if the module has several), concept, level, status, type, use (exam or quiz), findings of the check (with errors, with warnings, without findings) and time to answer (15 s to 5 min, another time, or none yet). Each filter is a small button with its name (Pool, Concept, Level and so on, all in one line); it opens a list of check boxes, so that you can choose several values, and then shows what is chosen, highlighted: within one filter a question has to match one of them, across filters all of them, so *Understand* and *Apply* with *Draft* shows the drafts on either level. **Show all** in the list clears that filter. The line below says how many questions there are, or with a filter how many are shown out of how many, and how many exam variants are folded away; a click on that note shows them again. The crossed-out funnel next to it clears all filters at once.
- A small symbol in front of each identifier shows the type: a filled circle for single choice, a ticked box for multiple choice, lines for free text.
- A question with errors carries a red mark in the list, one with warnings a yellow one; questions meant for quizzes are marked **Quiz**, or **Exam and quiz** if they serve both, while a question meant for exams only carries no such mark.
- **Sort by** orders the list by identifier, concept, last change (newest first), level, status, or findings (questions with errors first). Markwise remembers the order on this computer.
- **Group by** gathers the questions under headings by concept, type, level, status, use, answering time or findings, and by pool where the module has several. Groups come in a sensible order (levels from remember to apply, times from short to long), each heading shows how many questions it holds, and a click on it folds the group away or opens it again; the button next to the choice folds or opens all groups at once. A variant stays below its question, in that question's group. The questions to add on the exam page offer the same choice. Markwise remembers the grouping on this computer and the folded groups per module.
- **Exam variants stand below the question they vary**, indented and in the order of their identifiers, whatever the list is sorted by; the parent shows how many variants it has. The small arrow to the left of a question with variants folds them away and shows them again; the button with the two arrows above the list does so for all questions at once. Markwise remembers what is folded. A variant whose parent is filtered out stands on its own with a note which question it varies.
- The **bar chart** symbol next to the number of questions shows or hides a short overview of the questions the filters and search let through: the total answering time (retired questions left out), how many have no time yet, how many exam variants there are and how many quiz questions still lack one, and as bars how many there are of each type, level, status, use, finding and time to answer. It shows at a glance what is still missing. Clicking a bar adds its value to the filter, clicking it again takes it out. Markwise remembers on this computer whether the overview is open.
- When a filter or the search drops the question shown on the right, the preview empties; undoing the filter brings it back.
- **Click** a question, or move through the list with the **arrow keys**, to see it on the right as it reads on paper: the text, any code, figure and formula, and the options with the correct ones ticked; errors and warnings of the check stand below. **Details** in its heading adds everything else below the question (see [Editing a question in place](#editing-a-question-in-place)). **DE** and **EN** switch the language of all questions at once, in the list and in the preview, and Markwise keeps the choice for the next visit; the same switch stands at the top of the page next to **Reload**. A yellow dot on a language at a question means a text is still missing there. In an exam a question is shown in the exam's language instead, and its switch changes only that one look.
- **Open in editor** in the **⋯** menu opens the question's file in the program Windows uses for YAML files; after saving there, click **Reload**.

### Creating and editing questions

**New question** on the Questions page asks for the pool (if the module has several), the concept and the type; with a concept filter set, that concept is already chosen. **New concept …** in the concept list asks for a name and a short description in plain words; Markwise makes the concept's identifier from the name (shown below the field). Markwise creates the question with the next free identifier and shows it at once, with its text open for typing; filters or a search that would hide it are cleared.

### Editing a question in place

The question chosen on the Questions page is shown as it reads, and all of it is changed right there; there is no separate form. At first it shows only what students see: the question text, its code, figures and formulas, and the answers (for a free-text question, the expected answer). A click on a text, or on program code, turns it into a field with its Markdown (`**bold**`, `*italic*`, `` `code` ``, `$formula$`). The tick, **Ctrl+Enter** or a click elsewhere renders it again and saves it at once; **Escape** keeps the old text. A click on an answer's box marks it as correct (for single choice, instead of the one before). The plus below the answers adds one and opens it for typing, the bin at the right of an answer, shown on pointing at it, removes it. Texts are changed in the language shown, which the DE/EN switch selects. Each change is saved on its own; a released question stays released.

The labels next to the identifier are the question's settings, and a click on one opens a small choice right below it, the same everywhere in Markwise: its **concept** (see below), **type** (single or multiple choice; free text stays free text), **level**, **time to answer** (15 s to 5 min, or **Other …** in minutes and seconds), **status** and **use** (exam, quiz, or exam and quiz, for an exam variant as for any other question). The status label holds the release: it says who has released the question and offers **Release**, **Release as well** or **Withdraw my release**. For an exam variant, a setting it takes from its parent is shown lighter, and its choice offers to take the parent's value again.

Choosing another **concept** puts the question there: its file moves to the concept's folder, and its exam variants go with it, because a variant belongs to the concept of the question it varies (a variant's concept label therefore offers no choice). The identifier stays, so that exams and variants still find the question; new questions carry no concept in their identifier anyway, and an imported one such as `al-007` keeps its prefix under *Compression*. The same label sits in the bar of each question in an exam.

**Details** in the heading shows everything else below the question, again changed in place and saved at once, and Markwise remembers on this computer whether the details are open:

- the rationale below each answer, and the marking notes of a free-text or labelling question;
- for a question meant for exams, and for any exam variant, the quiz question it is a **variant of**, for a free-text question the lines for the answer and whether half points are allowed, and for a labelling question whether a term may count as half right;
- **Add a figure or code**, and a card for each figure or code block the question carries, with **Change** and **Remove**: in dialogs of their own (see [Figures, code and the check with AI](#figures-code-and-the-check-with-ai));
- where the material is taught and the misconception the question targets, saved when the field is left;
- with the language model switched on, **Check with AI** and, for a free-text variant, **Propose other numbers**: the proposals appear right there, and **Apply** or **Apply all** saves them at once;
- all findings of the check, and where the question comes from: concept, exam variants, who released it, who created and last changed it, pool and file.

The arrows above the question page through the questions in the order of the list, with its filters and search, skipping folded variants, so that "3 of 24" counts what the list shows; **Alt+←/→** or **Page Up/Down** do the same from anywhere but a text field. The list itself can be hidden with the button beside the statistics; the question then takes the whole width, and Markwise remembers the choice. Shown, the list is narrow at first; dragging the edge between list and question makes it wider or narrower (the arrow keys do too when the edge has the focus), a double click on the edge gives the first width back, and Markwise keeps the width chosen.

### Releasing, exam variants, retiring

A question is written as a **draft**. When an examiner has read it and agrees, **Release** under the status label notes their name in `released_by` and makes the question **released** (`status: released`); a second examiner can **Release as well**, so that both names stand there, as § 5 (3) c of the general examination regulations asks for two examiners. A question with errors cannot be released. A release stays when the question is changed later; only the examiner who gave it can take it back. Only released questions are used anywhere: an exam takes a question only when its status is **released** or **piloted** (which presupposes a release), and the quiz export of the Hands-on Computer Science platform, a tool outside Markwise, applies the same rule to the questions with `quiz: true`, so a draft stays in the pool until examiners have read it.

Every change of status is made at the status label, after a click on it:

- **Release** and **Release as well**, as above.
- **Withdraw my release**: takes your name off; without any release left, the question is a draft again.
- **Retire**, after a confirmation: the question and its file stay, but it will not appear in any new exam, and its identifier is never given again. The list shows it struck through, and its status label then offers **Take back**, which makes it a draft again.

The **⋯** menu next to **Details** holds the other steps:

- **Create exam variant** (for quiz questions, multiple choice and free text alike): a new question for exams in the same concept, named after its parent with `-v1`, `-v2` and so on (`cp-005-v1`), and noting the parent in `variant_of`. Its texts start as a copy, and Markwise shows it with its details open, so that you can change its surface while keeping the learning goal.

  A variant **inherits the settings of its parent**: type, level, time to answer, where the material is taught and the misconception, and for a free-text question the lines for the answer and whether half points are allowed. A free-text variant suits a calculation of the same kind with other numbers: change the numbers in the text and the expected answer, and everything else stays as in the parent. With the language model switched on, **Propose other numbers** in the details of a free-text variant does that for you: the model chooses new numbers of a similar size, works out the result again and proposes the question text, expected answer and marking notes in every language of the pool. Its calculation is shown above the proposals, step by step, so that you can check it before applying anything. They are not copied but read from the parent, so a change there reaches every variant. In the labels and the details these settings are marked **inherited from cp-005** and shown in a lighter style; choosing another value gives the variant its own, marked with **inherit again** to go back to the parent's. A new variant is meant for exams; its use label can make it a quiz question as well, like any other question.
- **Open in editor**: opens the question's file in the program Windows uses for YAML files.
- **Delete** (drafts only): removes the file after a confirmation. Everything else is retired instead. If the question has exam variants, Markwise asks what becomes of them: **Delete with its variants** deletes them as well (a released variant is retired instead), **Keep the variants** makes them exam questions of their own. They then get an ordinary identifier, the next free number of the pool like a new question (`cp-005-v1` becomes, say, `lifi-018`), and the settings they inherited so far are written into their own file.

A tick in the list marks released questions.

### Concepts

Questions are grouped by concept, and the **Concepts** page in the side menu is where you look after them. The German interface calls them *Themen* (topics); files and the command line keep the word `concept`. On the left it lists the concepts of the current module's pools with their names, short descriptions and number of questions; a search narrows the list, and if the module has several pools, a filter shows the concepts of one pool (**New concept** then adds to that pool). Click a concept to see it on the right:

- its **name** and **short description**, which you can change and **Save** (the identifier below them, made from the name, names the folder of the questions and stays the same);
- an overview of its questions: how many there are by level, type and status, how many are meant for exams and for quizzes, how many quiz questions still lack an exam variant, and how many have errors or warnings;
- **Show questions** opens the question list filtered to the concept, and **New question** starts a question in it;
- a concept without questions can be **deleted**; one with questions cannot, so that nothing is lost.

**New concept** at the top asks for the pool (if the module has several), the name and the short description. Everywhere else, in the filter, the list and the preview, Markwise shows the names.

An imported question bank takes the concept names from the titles of its website's concept pages and the short descriptions from their subtitles or the first sentence of their summaries. From the command line:

```
markwise concept list "D:\Teaching\Statistics\pool"
markwise concept add "D:\Teaching\Statistics\pool" "Korrelation und Regression" --description "Zusammenhänge zwischen zwei Merkmalen"
markwise concept edit "D:\Teaching\Statistics\pool" regression --name "Lineare Regression"
```

### Vignettes

A **vignette** describes a situation, a case or a scenario that several questions refer to, in text and, if needed, figures and code. The **Vignettes** page in the side menu lists the vignettes of the current module's pools with the number of their questions; **New vignette** asks for the pool and a title, and the vignette opens on the right to be written in place like a question: title and text with a click, figures and code through **Attach**. A vignette has no time of its own: the time students need to read it belongs in the time of its questions. Below it stand the questions that refer to it; a click opens one of them on the Questions page, **Show questions** opens the list filtered to the vignette, and **New question** starts a question that refers to it. A vignette has no points and no release of its own; when released questions refer to it, a note says that a change reaches them without a new release. One that questions still refer to cannot be deleted.

A question gets its vignette in its heading on the Questions page (**Vignette: …**, or **no vignette**), and shows it in a grey box above its text, with **Edit vignette**. Questions without a vignette stay as they are. The question list can be filtered and grouped by vignette.

In an exam, a vignette is an element of its own, like a section, and its questions always follow it as one block. It comes in with its first question, or alone with **+ Vignette** above the exam, at the end or into the section being filled. Both views of the exam, the questions and the outline, show it with "Zu den Aufgaben 3–5", and its questions stand slightly in below it, as the questions of a section do below the section. Dragging the vignette moves its questions along; a question of a vignette can only be dragged within its block, and nothing else lands inside one. A question without a vignette dropped on a vignette, or into its block, is given to it after a question, since this changes the question in its pool; **Take from the vignette** in a question's menu undoes it, and the question then stands right behind the block. A question dropped on the heading of a section goes to the end of that section. Taking a vignette out of the exam takes its questions along; one without questions is shown with a warning and not printed. The menu of a vignette offers **Add all questions of this vignette**. In the list of questions to add on the left, the questions of a vignette stand slightly in below the vignette, which is a row of its own: drag it into the exam or add it with its plus, and if it is in the exam already, dragging it moves it with its block, and a click shows its questions and itself in the exam. A question of a vignette that is not in the exam yet brings the vignette along, whether it is dragged or added with the plus; if the vignette is there already, the plus puts the question at the end of its block. The questions to add can be filtered by vignette too, or to those without one. Choosing a question of a vignette in the exam, or clicking the vignette itself, sets that filter, so that the list shows the questions belonging to the vignette, with a note above it; closing the note, or choosing a question without a vignette, lifts the filter again. A vignette filter chosen by hand stays until you change it. The booklet prints it once in a grey box right before its questions, and shuffling moves the block as one unit while keeping its order. The exam's time comes from its questions alone. The file format is in [docs/question-format.md](docs/question-format.md#vignettes).

### Images

The **Images** page in the side menu shows the figures of all pools of the current module in one place, as tiles with the number of questions and vignettes that show each of them. A search finds an image by its name or by the identifier of a question showing it; **Unused** shows only images nothing shows, and **Missing** names that questions use but no file has. Click an image to see it large, with its size in pixels, and the questions and vignettes showing it; a click on one of them opens it.

- **Rename** changes the file name and every reference in the pool's questions and vignettes at the same time.
- **Replace** puts another picture under the same name (in the app window). Released questions then show the new image without a new release, which the page says before; frozen exams keep their own copy.
- **Delete** is offered only for an image nothing shows, so that no question loses its figure.
- **Add image** copies a PNG, SVG or JPEG file into the pool's `images` folder.

### Figures, code and the check with AI

These sit in the details below a question, on the Questions page and when a question is opened from an exam alike; there is one way of changing a question in Markwise.

- Texts are read as Markdown, as on the course websites: `**bold**`, `*italic*` and `` `code` `` work, a single line break is only a space, and a blank line starts a new paragraph; list items, code blocks and a line ending in two spaces keep their line breaks.
- **Add a figure or code** opens a menu of what a question can carry under its text, each added in a dialog of its own:
  - **Code**: a code block with syntax highlighting. Choose the language (Python, JavaScript, Java, C, C++, C#, SQL, R, Shell, JSON) or let Markwise detect it; **Tab** indents by four spaces. Code is usually the same in every language; where only its texts differ (`print("kalt")` and `print("cold")`), the file holds one version per language, and the code shown and changed is the one of the language shown.
  - **Figures**: the pool's images as small previews. Click one or several; the numbers on them show the order. With two or more, choose the **layout**: one below the other, side by side, or in 2 or 3 columns. **Add image from file …** copies a PNG, SVG or JPEG file into the pool's `images` folder, under a name made from the file name, and selects it.

  What a question carries appears as a small card, with **Change** and **Remove**.
- With the language model switched on (see [Help from a language model](#help-from-a-language-model)), **Check with AI** hands the whole question to the model, with all its options and feedback in every language of the pool and its figures as images, and does everything in one go:
  - it checks the question as a whole: is the text clear without the options, does every option answer what the text asks, are the options clear and mutually exclusive, are exactly the marked options correct, does one stand out by length, detail or wording, are the wrong ones plausible, and does each feedback fit (for a free-text question: the question text, the expected answer and the marking notes); with figures, it also checks that text, options and figure fit together, for example that values and labels agree;
  - it gets the errors and warnings Markwise's own check shows for the question (an option that is much longer than the others, a missing text and so on) and says for each what to do about it, proposing the change itself where a text can fix it;
  - it reports a text written in the wrong language (German in the English field, say);
  - it judges whether the level (remember, understand, apply) fits what the question and its options demand, and if not, says why and proposes another level, which you apply like a text (for an exam variant this sets its own level instead of the inherited one);
  - it proposes better wordings and fills in what is missing: texts in a language that is still empty, missing feedback, an empty wrong option;
  - if the question has fewer options than the pool requires, it proposes as many new wrong options as are missing, each with feedback and the misconception it plays on.

  While the model works, which usually takes a few seconds, a spinner shows next to the button. Then the proposals appear below it, under a bar with **Apply all**; **Apply missing only** fills only the texts that are still empty. The findings come first, naming the part they concern. Below them each proposed text shows the old one struck through, marked **DE** or **EN** in a pool with several languages, with **Apply** for that part alone; a new wrong option has **Add**. What you apply is saved at once. The model never changes which options are correct; if a mark looks wrong, it says so.

Below the options of a quiz question, the details also hold its **takeaway**: the one sentence a student should keep, which the quiz shows after the answer and an exam never prints.

Every change writes only what changed: every other line of the file stays as it was, including comments and fields Markwise does not know. If someone else saved the same file in the meantime, for example a colleague in a shared folder, Markwise says so and shows their version instead of saving over it. A **released** question stays released when you change it. Every question notes who created it and who changed it last, with the date, using your name from the settings or else your Windows user name; the details show both.

### Markwise remembers where you were

A page you have opened stays open in the background while you work on another one, so switching back finds it exactly as you left it: on **Questions** the search, filters, sort order, chosen question and scroll position; on **Concepts** the search, pool filter and chosen concept; on **Exams** the open exam, the search and filters for adding questions, and a question being edited.

Markwise reads the questions of a module once and keeps them in memory for all pages. After you save a question, it reads them again in the background, while every page keeps showing what it has, and then updates the list, the concept counts and the checks of an open exam. **Reload** on the Questions page reads them anew, for changes made outside Markwise. After a restart Markwise opens on the page you used last, with its filters and selection. The window keeps no copy of the interface from one start to the next, so after an update the next start shows the new version.

### Settings

**Settings** switches the interface between German and English and stores your name, which Markwise notes on questions you create, change or release (without a name, it takes your Windows user name). **Ctrl+B** collapses and expands the side menu. Your settings and the list of modules live in `%APPDATA%\Markwise\settings.toml`, on your computer only and never in a pool or module folder.

When the interface is German, new modules file their exams under `01 - Semester\<semester>\Klausur\`, otherwise under `…\Exam\`; `exam_path` in `module.toml` changes that.

### Help from a language model

Markwise can ask a language model from OpenAI to check question texts and to propose wrong answers. It is off until you switch it on, and it needs an API key of your own from OpenAI (platform.openai.com, under API keys; using it costs a little per request).

1. In **Settings**, under **Language model**, switch on **Help from a language model**.
2. Paste the key into **OpenAI API key** and click **Check and save**. Markwise asks OpenAI whether the key works and only then stores it, in the Windows credential store (Control Panel → Credential Manager → Windows Credentials, entry *Markwise*), never in a file. **Remove key** deletes it from there.

   If the environment variable `OPENAI_API_KEY` is set on your computer, Markwise offers that key first, showing only its beginning and end; **Use this one** checks it and stores it the same way.
3. Under **Model**, choose one of the models your key may use. Markwise suggests a small, inexpensive one; a larger model checks more thoroughly but takes longer and costs more. For questions with figures the model has to read images, as the models of the gpt-4o, gpt-4.1 and gpt-5 series do; Markwise sends figures as PNG images (SVG figures rendered first) of at most 1280 pixels, and says so if the chosen model cannot read them.

The details below a question then show **Check with AI** (see [Figures, code and the check with AI](#figures-code-and-the-check-with-ai)), and for a free-text exam variant **Propose other numbers**. Only the text, figures, code, options and feedback (or, for a free-text question, the expected answer and marking notes) of the question you are working on are sent, and only when you press one of the buttons; never names, participants, scans or grades, and never who wrote the question. The model's answer is a suggestion: nothing changes until you apply it.

### Putting an exam together

The **Exams** page lists the exams of the current module, newest first. **New exam** asks for the title, the date, the language the exam is set in (one per exam) and where the answers go:

- **Answer sheet**: a separate sheet with the tick boxes of all questions; only the sheet is scanned.
- **Below the questions**: the boxes stand right below each question in the booklet; the whole booklet is scanned.

Markwise creates a folder for the exam in the module, in the semester the date falls in (`01 - Semester\2026-27 - WS\Klausur\2026-12-10 - Probeklausur` with a German interface), and writes the exam into `exam.toml` there.

Clicking an exam opens it. At the top are its title, date, language, answer form, examiners (names separated by commas), duration in minutes, how it is shuffled and its participant list, all changeable; a new title or date renames the exam's folder, and a date in another semester moves it there, with everything printed so far. **Hide details** at the right end of the totals folds these settings and the blueprint away, so that the questions get more of the window, while the bar with title, date and semester and the totals stay; **Show details** brings them back, and Markwise remembers the choice for the module. Below them are the number of questions, the points and the total answering time; **Points for several** next to the points gives every choice question, every question of another kind (free text or labelling) or all questions at once the same points, which can still be changed one by one afterwards. On the left, **Add questions** shows the questions of the module's pools with search and the usual filters, at first only those meant for exams; The plus puts a question at the end of the exam. Questions already in the exam have a light green background and a minus instead, which takes them out again; **Hide questions in the exam** below the filters takes them off the list, so that it shows only what is still to choose from, and says how many it hides. Markwise remembers the choice. A click on a question, in the exam or in the list (a click, not a drag), chooses it: the other side scrolls to it, both frame it, the list unfolds its text and answers, and the exam shows its answers even while they are hidden. The whole page shows the questions in the exam's language, whatever language the interface speaks; a question without a text in that language is marked, for example "no EN", and shown in another one. On the right the exam shows its questions in order as the printed booklet shows them, in the exam's language: number and points, what kind of answer is expected, the text, code and figures, the options with empty boxes, or the lines and point strip of a free-text question. Each question is one white card: at its top are its details, with concept, level and time as labels that open their choice as on the Questions page (saved with the question in its pool), and its points, suggested as one point per minute of answering time (rounded to half points, at least one) and changeable, and a bin to take it out of the exam (the question stays in its pool). Every change is saved at once.

To change the order, grab a question by the dotted handle at the left of its bar. While you hold it, the exam folds into one line per question, so that even a long exam fits on the screen; the others make room where the question would land, and that place already shows the number it will have. Near the upper or lower edge the exam scrolls by itself. Letting go unfolds the exam with the question in view and briefly framed; Escape puts everything back. A question from the list on the left can be dragged the same way straight to its place in the exam. With the handle focused, the arrow keys move the question up and down. The folded exam lines up so that the grabbed question stays right under the pointer, also when the folded list is much shorter than the unfolded one.

An exam can be divided into **sections** such as "Teil A: Auswahlfragen" and "Teil B: Rechnen". **Section** at the top of the exam adds one: the first opens the exam, so that every question belongs to it; any further one comes at the end and is dragged by its handle to where it begins. A section runs from its heading to the next one, the questions are numbered straight through. Each heading shows its title and an optional note for the students, both editable in place, and the points and time of its questions; while a question is being dragged, the points of the sections follow it. The bin removes a heading, its questions stay. In the booklet, each section starts with its title, its points and its note, and never stands alone at the foot of a page; the cover lists the sections with their points, unless **Parts on the cover** in the exam's details says **Leave out**, and the answer key has the headings too. A section without a title or without questions is pointed out, and an empty one is left out of the booklet.

A section can name the concepts its questions come from, none, one or several, chosen with check boxes in its heading (**No concept** empties the choice). The plus in a heading makes that section the one being filled: the list on the left then says so at its top, shows only the questions of the section's concepts, if it has any, and its plus puts a question at the end of that section instead of the end of the exam; choosing a concept does the same. A question in the section that is about none of them is pointed out. The arrow in a heading folds the section away: its questions disappear, and the heading still shows how many there are, their points and their time. Folded sections stay folded, also in the outline, until they are opened again; a question that lands in a folded section opens it. A question without an answering time is marked "no time". A click on that label, or on the time of a question that has one, opens a small choice of the usual times (15 s to 5 min) or any other in minutes and seconds; the time is saved with the question in its pool. Points that are still those Markwise suggested (one per minute, or one without a time) follow the new time, points set by hand stay. Each question in the exam shows its solution in green while the exam is put together: ticked boxes at the correct options, the expected answer of a free-text question and the answer on each marker's line; the compact view keeps it to one line. The booklets that are printed never show it. A right-click on a question, in the exam or among the questions to add, or the ⋯ at the end of its row, opens a menu of what can be done with it: **Preview**, **Edit**, **Release** (or withdraw your release), add it or take it out, and in the exam swap it for another question of the same concept. A draft carries a yellow label, so that it is plain what still needs releasing before the exam can be printed. **Preview** shows the question in a dialog with its correct answers, feedback, findings and details, in the exam's language; **Edit** there opens it for changing. **Edit** in the menu does the same right there: the question appears exactly as on the Questions page, with its labels and details, and every change is saved at once; **Back to the exam** returns to the exam as it was, which shows the changes at once in its list and checks.

**Outline** at the top of the exam, next to **Questions**, shows the whole exam on one screen: each section as a bar with its points and time, below it one line per question with its number, kind, identifier, the beginning of its text, its time (or "no time") and its points, and a dot where the check found an error or a warning. A click on a line opens the questions at that one; the lines can be dragged into a new order, and questions from the left can be dragged straight into the outline. In the view with the questions, the button with the two arrows next to it hides the answers: each question then shows only its number, points and text, with figures as small thumbnails and code cut short, and takes about a quarter of the room. Markwise remembers which view was open and whether the answers were hidden.

The exam checks itself as you go and says what needs a look: a question not released yet, a question not meant for exams, a question with errors or without a text in the exam's language, a retired one, two variants of the same question, points of zero, fewer than two examiners, questions that take longer than the exam lasts, and a blueprint row the exam does not match. A question that is not released yet counts as an error, and an exam with errors cannot be printed.

### Drawing questions by a blueprint

Below the settings of an exam is its **blueprint**: one row per concept, each with a level (or any level), how many questions it asks for, and optionally fixed points per question (otherwise the points follow each question's time). **Row** adds one, the bin at its end removes it. Next to each row stands how many questions of the exam fit it, against how many it asks for; a row the exam does not match is marked.

**Draw questions** replaces the exam's questions by questions drawn at random by the blueprint, after asking if the exam has questions already. Only questions meant for exams that are released (or piloted), free of errors, have enough options and a text in the exam's language are drawn, and of the variants of one question at most one. With **Avoid other exams** (on by default), a question stays out when it, the question it varies or another variant of that question is already in another exam of the module in the same semester, so that the mock exam and the exam share none. The sections stay: questions of a concept go into the first section that names that concept, the others before the first section, and within a row they are ordered by level. If the pool has too few questions for a row, Markwise says which. The circling arrows on a question in the exam swap it for another question of the same concept (and the level its row asks for); its points stay.

### Shuffling and participants

**Shuffle** decides whether all booklets are alike or not:

- **Groups A–D**: four versions, handed out in turn; each booklet carries its group next to its number.
- **Each booklet**: every booklet has its own order.
- **Options only**: the questions keep their order, only the options are shuffled per booklet.

Questions are shuffled only within their section, so that Part A stays before Part B, and the questions of a vignette move as one block behind their vignette. The options of a question are shuffled and lettered a, b, c in the order they are printed, unless the question sets "Don't shuffle the options" in its details (for options such as "all of the above"). The order is fixed by a seed in `exam.toml`, so that printing again gives the same booklets.

**Participants** reads the participant list from the examination system's export, a CSV, tab-separated text or Excel file, such as the exam registrations HISinOne exports as `…-Prüfungsleistung.txt`; lines above the column headings, like the exam number and title HISinOne puts first, are skipped, and a middle name is added to the first name. Markwise guesses which columns hold the student number, last and first name, or the whole name in one column ("Doe, Jane" is split at the comma), shows the first rows as it reads them, and remembers the choice per module. The list is saved as `Teilnehmende.csv` (`Participants.csv` in English) in the exam folder, never anywhere else. Booklets are numbered in the order of the names; reading a newer export later keeps everyone's booklet number, gives new names the next numbers and drops those no longer listed. **Remove list** makes the booklets anonymous again.

### Freezing an exam

**Freeze** at the top of an exam copies its questions as they are now, with their figures and the settings of their pools, into the folder `Fragen` of the exam (`Questions` in English), and the exam reads them from there from then on. Questions, points, order, examiners, duration, shuffling and the scoring of multiple-choice questions are then fixed, as § 5 (3) of the general examination regulations requires for multiple-choice exams, and changes in the pools no longer touch the exam. Only an exam without errors whose questions are all released (or piloted) can be frozen; **Freeze** first names the questions that are not released yet, so that examiners know which ones still need their release. A frozen exam shows when and by whom it was frozen; answer form, participant list and spare booklets stay open until printing. **Unfreeze** removes the copies again, for an exam that needs a change before it is written.

### Previewing an exam

**Preview** at the top of an exam opens one sample booklet in the browser while you put the exam together: without a
name, the questions unshuffled in the order of the exam, with the boxes below the questions or the question booklet
followed by the answer sheet, as the exam is set. Each page carries a red "Preview, not for handing out" with the time
it was typeset. Reloading the page, or **Refresh** at its top, typesets it again from the current state; the button
turns blue with "The exam has changed" as soon as the exam or one of its questions has been saved since, and
**Automatically** refreshes by itself instead; either way the page stays where you scrolled to. **Answer key** next
to **Booklet** shows the answer key. Markwise shows the pages as images it renders itself, so that the preview works in
any browser, also one that hands PDF files to Acrobat or another program; **Open as PDF** gives the file. The preview
also shows an exam that still has errors, with a note how many keep it from being printed. It writes nothing into the
exam's folder, so the last print stays as it is. The page is served by Markwise on 127.0.0.1 under an address with a
random part, only while Markwise runs, and no other computer can reach it.

### Printing an exam

**Print** at the top of an exam typesets its booklets as PDF into the folder `Druck` of the exam (`Print` for an exam in English). With a participant list, every participant gets a booklet with name and student number printed on its first page, and the dialog asks how many spare booklets without a name to add for latecomers; without a list it asks how many anonymous booklets to make (as many as participants, plus a few spare). With a list, **Anonymous** in the dialog makes booklets without names all the same, as many as are registered plus the spares by default; the exam remembers the choice, and the names come from the list by the student number when the scans are read. The grid for the student number has seven columns: the cover asks to start at the far left and to leave the columns on the right empty for a shorter number. Below the line for the name, the cover asks for it in block letters as "last name, first name", so that the examiners can read it. An exam that is not frozen yet can be printed for a trial, and the dialog says so.

- With an **answer sheet**: `Klausurheft.pdf`, the question booklet, which is not scanned and is the same for everyone; `Antwortbogen.pdf`, one numbered answer sheet per copy with the tick boxes of all multiple-choice questions and, on its own page, an answer area with lines and a grey point strip "for examiners only" for each free-text question, and with a line and grey boxes per marker for each labelling question.
- With the boxes **below the questions**: `Klausurheft mit Antworten.pdf`, one numbered booklet per copy, in which each multiple-choice question has its tick boxes right below it and each free-text question its lines and point strip; a labelling question has a line per marker with grey boxes for the examiner beside it.
- `Lösungsschlüssel.pdf`, the answer key: every question with its correct options, the expected answer and marking notes of the free-text questions, and the term for each marker of a labelling question with the other terms that count as well. For a shuffled exam it adds the correct letters per group or per booklet.
- `layout.json`: where every box landed on every page of every version, and which option each printed letter stands for, for reading the scans later. It holds booklet numbers but no names.

Cover and answer key give the date as it is written in the exam's language, 21.01.2027 in a German exam and January 21, 2027 in an English one; the ISO form 2027-01-21 stays in `exam.toml`, the folder name and the exam code. The cover of the booklet, and the answer sheet if there is one, say how to answer, with a small ticked box and a small blackened box as examples: tick a box to choose an answer, blacken it completely to take the answer back. They also ask for a dark ballpoint pen or fineliner in blue or black, and no pencil, felt-tip or erasable pen: a felt tip fills a box so far that it may need a look, pencil and erasable ink scan pale.

The booklet is set to need as few pages as it can. Each question begins with its number in bold at the left, beside its text, instead of a heading line of its own; its points stand on the right of the text's first line. Options that each fit on half a line stand in two columns, read row by row (a and b, then c and d); as soon as one is longer, all options of that question stand one below the other. What kind of answer a question expects is said once on the cover instead of at every question: "One or more answers are correct" (or "Exactly one") when all choice questions of the exam are of the same kind; in an exam that mixes them every choice question keeps its own hint, so that the cover never gives away more than the question. For labelling questions the cover says to write the term on the line, and what the grey boxes beside the lines mean for the examiner: from left to right ✓ right, ½ half right (only where allowed) and ✗ wrong; the answer sheet repeats it, and small signs ✓, ½ and ✗ above each question's boxes say it again where the examiner marks. A labelling question with a portrait figure has its rows to the right of the figure, so that it takes no more height than the figure.

Every page that is scanned carries four corner marks and, in the footer between the lower two, the page code: a row of 56 black and white cells of 1.4 mm that names the exam, the copy and the page, with a check sum. The reader finds its cells from the corner marks, as it finds the tick boxes, and since the row reads only one way round, it also tells an upside-down page; so the page code takes no room from the questions, and its cells are larger than the modules of a QR code, which makes it read even from blurred scans at 150 dpi. Pages printed before December 2026 carry a QR code top right instead, which is still read. The first page of each anonymous copy has the tick grid for the student number and a field for the name, that of a personalised copy the name and student number. All copies have the same even number of pages, so that double-sided printing starts each copy on a new sheet. A choice question is never split across two pages. **Each booklet also as a PDF of its own**, a choice the exam remembers, writes every booklet into a file of its own as well, in the subfolder `Einzelne Hefte` (`Single booklets` for an English exam): `Heft 001.pdf`, `Heft 002.pdf` … for booklets with the boxes below the questions; with an answer sheet `Antwortbogen 001.pdf` … and, when shuffled, each booklet's own question booklet beside it (unshuffled, the one question booklet is printed as often as needed). The files carry numbers only, never names. A printer that staples each job by itself then staples each booklet when they are printed as single jobs, for example by selecting them in Explorer and choosing Print, which Windows offers for up to 15 files at a time and which uses the printer's default settings, so duplex and stapling are best set there first; a printer that can staple a job every so many pages needs only the one PDF. Nothing printed names Markwise: the footer gives only the exam code and the folding note, and the answer sheet is headed "Antwortbogen". Each print replaces the last one in the folder; a PDF still open in another program stops it with a message. Once printed, the dialog lists the PDFs of the last print to open.

### Reading the scans

After the exam, scan the completed booklets (or answer sheets) at the copier as PDF, best at 300 dpi in greyscale (200 dpi still reads), and open **Scans** in the menu on the left, the step after **Exams** and before **Results**; the exam to read is chosen at the top of the page, preset to the one open under Exams, and **Scans** at the top of an exam leads there too. Reading is possible once the exam has been printed. **Read a scan** copies the PDF into the folder `Scans` of the exam and reads every page: the page code says which page of which booklet it is, and the boxes of exactly that page, as `layout.json` of the last print lists them, are measured. The order of the pages does not matter, and further batches can be read one after the other; a file that has been read already is refused, and the button next to a file forgets its pages again, for a PDF read by mistake. Before the first exam on a copier that has not been used with Markwise yet, a test is worth the few minutes: print a page, tick a few boxes, scan it on that copier and read it.

Markwise then puts every booklet together by the options of the exam, whatever letters a shuffled booklet printed, takes name and student number of a personalised booklet from the participant list, and reads the student number of an anonymous or spare booklet from its tick grid, columns left empty at either end not counting, and then looks its name up in the participant list. Only what is not clear becomes a **doubtful case**, shown one at a time with an image crop of the question or the grid:

- a box that is filled in completely (perhaps a correction), marked heavily without a clear cross, only partly marked, or very faint (perhaps erased): decide **ticked** (key X) or **empty** (key L);
- a student number with a place that is ticked twice or not at all, or shorter than five digits: the number comes with its question mark selected, so typing the digit and Enter decides it; the crop shows the name line of the cover beside the grid, which tells whose booklet it is when the number is missing;
- with a participant list, a student number that is not on it or that another booklet carries as well: compare it with the crop, then confirm it with Enter or correct it;
- a point strip of a free-text answer with no box or several boxes ticked: type the points (halves allowed) and Enter; the crop shows the whole handwritten answer with the strip, and an answer that began on the page before shows its first lines from there above it, and above the crop stand the question, the expected answer and the marking notes (for a labelling question the expected term), so that it can be marked on the screen; a strip with only "½" ticked is a case too;
- a marker of a labelling question with no box or several boxes ticked: the crop shows the written term, decide **right** (key R), **half right** (key H) or **wrong** (key F).

The arrow keys move between cases, Backspace takes a decision back, and **Show decided** lists the decided cases again. Decisions go into `Scans/decisions.json` with the name of whoever decided, and every decision is also appended to `Scans/decisions.log`; reading further scans leaves them alone. Problems no decision can solve are listed on the right as notes: a page without a readable page code (skewed, blank, or from somewhere else), a page of a booklet that is not in the last print, a page scanned twice (the first one counts), and a booklet with pages missing. A file of another exam read by mistake makes a single note with the number of its pages and the button **Remove from this exam**, which forgets its pages and leaves the PDF in the `Scans` folder; if only some pages of a file belong to another exam, one note lists them. The table below shows each booklet read with its person and what is still open, followed by the booklets that were printed but not scanned. Scans, crops and decisions are personal data and stay in the exam folder.

**Booklets**, beside **Doubtful cases** at the top of the page, shows each booklet page by page as it was read: straightened, upright and in the order of its pages, with what was read drawn on the pages, which **Show what was read** hides again. Blue marks a box ticked, green an examiner's tick, a dashed yellow box an open doubtful case, an orange frame a decided one, a red frame a box corrected in the booklet, and a dotted red frame the boxes of a choice question with no tick at all. Pointing at a box tells what was read there and what counts. A click on an answer box corrects it, even one Markwise read clearly; such a correction is a decision like any other, logged and undone with Ctrl+Z, and clicking it back takes it back. **Show in the booklet** at a doubtful case goes to its place. The filter on the left shows all booklets, the booklets with **corrections** by kind (a student's unclear tick, the student number, an examiner's tick missing, an examiner's tick unclear, corrected in the booklet), the booklets with **open cases**, or the **questions without a tick**: choice questions in which nothing is ticked once everything is decided, which is unlikely since guessing never costs and may point to a tick too faint to read. What matches in the chosen booklet stands above its pages, and a click goes there. Each page is kept as an image in `Scans/pages` when it is read; pages read before this was the case are straightened once more from their scan the first time they are shown.

### Grading

**Results** in the menu, after **Scans**, works out points, pass mark and grades of the chosen exam from the scans read so far, anew each time the page is opened, by § 5 (3) of the general examination regulations (AT):

- A single-choice question scores its points when exactly the correct option is ticked. A question with several correct options scores as the exam's **Multiple choice** setting says: **all or nothing** (the default) gives the points only when the ticks match the correct options exactly; **partial points** gives a share per correct tick and takes a share back per wrong tick, never below zero for the question and never across questions (letter c). The setting is fixed by freezing.
- A free-text answer scores the points ticked in its strip, or decided as a doubtful case.
- A labelling question shares its points equally among its markers: each scores its share when ticked right, half of it when ticked half right, nothing when ticked wrong, or as decided as a doubtful case.
- The **pass mark** is 60 % of the maximum or 80 % of the mean, whichever is lower (letter e). Above it, the grade follows from the share of the points between pass mark and maximum: 85 % or more gives 1.0, then 75 % 1.3, 67 % 1.7, 59 % 2.0, 50 % 2.3, 42 % 2.7, 34 % 3.0, 25 % 3.3, 12 % 3.7 and below that 4.0; below the pass mark 5.0 (letter f). These are the defaults; see **Grading key** below.

While doubtful cases are open, pages are missing, booklets have no student number or free-text answers have no points, the result says **provisional** and lists what is still open; printed booklets that have not been read do not count.

**Grading key** sets the pass mark and the grade steps of this exam: the share of the points needed to pass, whether and how far below the mean one still passes, and from which share of the points above the pass mark each grade from 1.0 to 3.7 is given. The dialog shows the points each step comes to while you type, and **Values of the regulations** brings the defaults back. The key can be set before anything has been scanned. A key of its own is marked on the page and in the workbook, because § 5 (3) prescribes its values for exams that are more than half multiple choice. It is kept in `Scans/grading.json` with the name of whoever set it, logged in `Scans/decisions.log`, and can be undone.

The page has five tabs. **Overview** shows the key figures with the grade and the points distribution. **Grades** lists each booklet with points, per cent, the share above the pass mark, grade and notes. **Points per question** sets every booklet against every question, each cell shaded the stronger the more of the question's points it got. **Item analysis** comes next, and **Charts** last. Every table sorts by a click on a column head, again for the other direction, and filters with a search field and switches above it (passed or failed, with notes, flagged or struck questions, question type). As long as no booklet has been read the page says so; an exam printed by a Markwise whose booklets cannot be read yet (before 0.4.0) is named as such, with the advice to print it again.

**Figures explained**, and the small question mark beside each figure and column head, tells what the figure means, how it is worked out and how to read it, with the usual ranges and, where it helps, a sentence about the exam that is open, for example how far discrimination strays by chance with that many booklets. The texts live in `frontend/src/lib/metrics.js`.

**Charts** shows four charts, each with its title, the exam, its date and the number of participants in the picture, so that a copy stands on its own in slides or a report: the grade distribution, the points distribution with failed booklets in red and the pass mark and mean as lines, the facility of every question with the 20 % and 95 % marks and flagged questions in amber, and facility against discrimination with the zones that do not discriminate or are very hard or very easy shaded. Pointing at a bar or dot tells its values. **Copy** puts the chart on the clipboard as a picture (PNG and bitmap, 1280 × 760 pixels); where the browser engine refuses, Markwise puts it there itself through Windows. **Save** writes it as a PNG into the exam folder's `Grafiken` (`Charts`) folder, named by its title.

The **item analysis** lists every question with its facility (the mean share of its points) and its discrimination (the correlation of the question with the rest of the exam), for a labelling question also the facility of each marker, so that you see which term was hard, and marks questions that nearly nobody or nearly everybody solved, that do not discriminate or that discriminate the wrong way. Before the results are settled, both examiners check them (letter d); a question they find faulty is **struck** with the box in the last column; the number at the tab counts the flagged questions. It then counts for nobody, so maximum, pass mark and grades are worked out again, and whoever would end up with a worse grade keeps the grade without the strike. Strikes are kept in `Scans/grading.json` with the name of whoever struck, logged in `Scans/decisions.log`, and can be taken back.

**Results (Excel)** writes `Ergebnisse.xlsx` (`Results.xlsx` when the interface is in English; the workbook follows the interface, not the exam, because the examiners read it) into the exam folder and opens it. It has four sheets, each with a title, a header in the university blue, a filter and the header frozen: the grades per booklet with share, grade and passed, failed booklets in red; the points of every booklet per question; the item analysis with facility in per cent, discrimination and the odd questions marked; and an overview of the key figures with the grade distribution as a table and a chart. The workbook holds names and grades and stays in the exam folder. The overview also lists from which share and how many points each grade is given. The rules of other examination regulations are not there yet, beyond what the grading key covers.

## The four things Markwise works with

| What | Where it lives | Contains |
|---|---|---|
| **Question pool** | a folder of its own, for example next to the teaching material | `pool.toml` with the pool's settings and one YAML file per question, sorted into one folder per concept. No personal data, so a pool can be shared with colleagues. |
| **Question** | `questions/<concept>/<id>.yaml` in a pool | the question text in every language of the pool, the options with feedback, the type, level, status, and whether it is meant for exams, for quizzes, or both |
| **Module** | `module.toml` in the folder where you keep the module's exam documents | name, short name, English name for exams in English, examination regulations, and the pools the module draws from. One pool can serve several modules. |
| **Exam** | a folder of its own below the module folder | `exam.toml` with blueprint, questions, points and settings; once frozen, the copies of its questions; the participant list, printouts, and later scans and results |

A typical layout:

```
Teaching material\Statistics\pool\        question pool, shareable
  pool.toml
  questions\regression\r-001.yaml
  questions\regression\r-002.yaml
  images\scatter-plot.svg

Modules\Statistics 1\                     module folder, examiners only
  module.toml
  01 - Semester\2026-27 - WS\Exam\2027-02-05 - Exam\   an exam
    exam.toml
    Questions\  Participants.csv  Print\
```

## Getting started in ten minutes

**1. Create a pool.** Choose a folder and a name; the languages default to German and English.

```
markwise pool init "D:\Teaching\Statistics\pool" --name "Statistics"
```

To use only one language, pass `--languages de` (or `en`). Every question then needs its texts in exactly those languages; `markwise pool languages` changes them later.

**2. Create a question.** Give the concept it belongs to and the type: `single` (one correct option), `multiple` (one or more correct options), `free_text` or `labels` (a figure whose markers students label with the right terms).

```
markwise question new "D:\Teaching\Statistics\pool" --concept regression --type single
```

Markwise answers with the new identifier and the file it wrote, for example `stat-001 created: …\questions\regression\stat-001.yaml`. New questions are numbered per pool, whatever their concept: a short prefix made from the pool's name (`Statistics` → `stat`, `Artificial Intelligence` → `ai`, `LiFi Project` → `lifi`) and a running number. The prefix is made the first time it is needed and then kept in `pool.toml` as `id_prefix`, so that renaming the pool does not change it; it never equals a prefix the pool's questions already use. Questions imported from an earlier pool keep their identifiers, which start with a prefix of their concept, such as `cs-001`.

**3. Fill in the question.** Open the file in any text editor (Notepad works, Visual Studio Code is more comfortable) and fill in the empty texts. The next section shows a complete question.

**4. Check the pool.**

```
markwise check "D:\Teaching\Statistics\pool"
```

As long as the texts are empty, the check reports errors such as `question text missing in de, en`. Once everything is filled in, it reports `0 errors`.

**5. Set up the module** that will draw its exams from the pool:

```
markwise module init "D:\Modules\Statistics 1" --name "Statistics 1" --short-name ST1 --pool "D:\Teaching\Statistics\pool"
markwise module show "D:\Modules\Statistics 1"
```

## Writing and editing questions

A complete single-choice question:

```yaml
id: r-001
concept: regression
type: single              # single | multiple | free_text | labels
level: understand         # remember | understand | apply
status: draft             # draft | released | piloted | retired
exam: true                # may be used in an exam (true when missing)
quiz: true                # may be used in quizzes as well (false when missing)
stem:
  de: |
    Was gibt die Steigung einer Regressionsgeraden an?
  en: |
    What does the slope of a regression line tell you?
options:
  - id: a
    correct: true
    text: {de: "Um wie viel sich y im Mittel ändert, wenn x um eins steigt", en: "How much y changes on average when x rises by one"}
    feedback: {de: "Richtig.", en: "Correct."}
  - id: b
    correct: false
    text: {de: "Wie stark x und y zusammenhängen", en: "How strongly x and y are related"}
    feedback: {de: "Das ist der Korrelationskoeffizient.", en: "That is the correlation coefficient."}
  # … at least four options in total
```

Things worth knowing:

- **Texts over several lines** are written as a block after `|`, indented by two spaces more than the key, as in `stem` above. Short texts can stay in quotes on one line.
- **Multiple choice** marks every correct option with `correct: true`. One correct option is allowed, so the number of correct answers cannot be guessed.
- **Feedback** explains for an option why it is right or wrong. It is optional, and Markwise does not report an option without it. Students see it in the quiz; in exams it is never printed.
- **Uses:** `exam` and `quiz` say whether a question may be used in an exam and in quizzes (the practice platform and the live quiz of Classroom Live); a new question has `exam: true` and `quiz: false`. Either way it is used only once it is released, with the status `released` or `piloted`. Files written before 2 December 2026 say `public` instead of `quiz`; Markwise reads them as described in [docs/question-format.md](docs/question-format.md) and writes the new names the next time it saves the question.
- **Exam variants** are questions with `variant_of: <id of the quiz question>`: the same learning goal at the same level, but a different surface. Their file holds only their own texts and any setting they set themselves; type, level, time, coverage, misconception, lines and half points otherwise come from the parent. Students who understood the quiz question can solve the variant; students who only memorised it cannot. A variant is meant for exams and may be used in quizzes as well.
- **Optional fields:** `image` (a file name from the pool's `images` folder), `code` (a code block below the question text), `coverage` (where the material is taught), `misconception`, `session`, `released_by`. Files written before 27 October 2026 may still say `status: reviewed` and `reviewed_by`; Markwise reads them as `released` and writes the new names the next time it saves the question.
- **Free-text questions** have no options but `points`, `half_points`, `lines` (size of the answer area), `expected` and `marking_notes`.
- **Labelling questions** have no options but a figure, `half_points`, `marking_notes` and `labels`, see [Labelling questions](#labelling-questions).
- **Fields Markwise does not know are kept.** You may add your own fields and comments; Markwise preserves them, and when it saves a file, the parts it did not change stay exactly as they were.
- **Working together:** if a colleague changed the same file in a shared folder after Markwise loaded it, Markwise refuses to save over it instead of silently overwriting their work.

The full format, including `pool.toml`, is in [docs/question-format.md](docs/question-format.md).

To find questions, use `question list` with filters, and `question show` to print one:

```
markwise question list "D:\Teaching\Statistics\pool" --concept regression --status draft
markwise question list "D:\Teaching\Statistics\pool" --use quiz          # questions meant for quizzes (also those for both)
markwise question list "D:\Modules\Statistics 1" --search "slope line"   # all pools of a module, searched
markwise question list "D:\Teaching\Statistics\pool" --findings errors     # questions the check rejects
markwise question show "D:\Teaching\Statistics\pool" r-001
```

Single fields can also be changed from the command line, with the same rules as in the window (only what changes is written; a release stays):

```
markwise question set "D:\Teaching\Statistics\pool" r-001 level apply
markwise question set "D:\Teaching\Statistics\pool" r-001 stem.en "What does the slope tell you?"
markwise question set "D:\Teaching\Statistics\pool" r-001 options.b.correct true
markwise question set "D:\Teaching\Statistics\pool" r-001 quiz false
```

The command prints the check's findings for the question afterwards and ends with exit code 1 if there are errors.

### Labelling questions

A labelling question shows a figure, say from a textbook, whose labels are replaced by markers such as a), b), c) or
1), 2), 3); students write the right term next to each marker instead of ticking. You prepare the figure with its
markers yourself and add it like any other figure; Markwise prints below it, or beside a portrait figure, one line
per marker, in the order of the file, with grey boxes for the examiner beside it. The question lists for each marker the expected term and, if you
like, other terms that count as well:

```yaml
type: labels
exam: true
quiz: false              # quizzes show choice questions only
half_points: true        # the examiner may tick ½ for a term that is nearly right
image: heart.png
labels:
  - {id: a, answer: {de: Vorhof, en: atrium}, accept: {de: Atrium, en: ''}}
  - {id: b, answer: {de: Kammer, en: ventricle}, accept: {de: Ventrikel, en: ''}}
  - {id: c, answer: {de: Aorta, en: aorta}, accept: {de: '', en: ''}}
marking_notes: {de: Rechtschreibung zählt nicht., en: Spelling does not count.}
```

A marker `id` is one to three letters or digits, printed as `a)`; a question has 1 to 12 of them. In the editor the
plus below the markers adds the next letter (or the next number when the figure is numbered), the field on the left
renames a marker and the bin removes it. The exam suggests one point per marker and warns when the points do not
split into halves per marker. A figure is printed at most 10 cm high. A portrait figure stands left of the rows; any
other figure stands above them and gets smaller the more markers there are, so that the whole question fits on
one page.
Labelling questions are meant for exams, because quizzes (the practice platform and the live quiz) show
only choice questions; the check notes a labelling question that is marked for quizzes.

### Formulas

Formulas are LaTeX math between dollar signs, as Markdown with Pandoc and Quarto knows it: `$E = mc^2$` stands in the running text, and a formula on lines of its own is set apart with `$$`:

```yaml
stem:
  de: |-
    Für welche Werte von $x$ gilt
    $$
    \frac{x^2 - 1}{x + 1} = 0 ?
    $$
```

So that a dollar sign as a character does not start a formula by chance, the opening `$` must be followed right away by something other than a space, and the closing one preceded by something other than a space and not followed by a digit; `5 $` or `$10` stay text, `\$` is a dollar sign as such, and code between backticks never holds a formula. Texts with a formula are written to the file as a block (`|-`), so that every backslash stands there once, exactly as typed; within double quotes YAML would need it twice.

The window sets formulas with KaTeX, also while typing below the field, where a formula that cannot be read is named with the reason. The printed booklet and the answer key set them with the Typst package [mitex](https://github.com/mitex-rs/mitex), which comes with Markwise, so that printing needs no internet. The check reports a formula with unbalanced braces or an open environment, and a `$$` not closed, as an error. The help from a language model keeps formulas as they are when it translates or improves a text, and writes new ones the same way.

## Checking a pool

`markwise check <pool>` reads every question and reports three kinds of findings:

| Kind | Meaning | Examples |
|---|---|---|
| **error** | the question cannot be used in an exam | a required field is missing; the identifier differs from the file name; a language is missing; fewer than four options in a question that may go into an exam; a single-choice question with two correct options; an image file is missing; an exam variant that points to a missing question; a question meant neither for exams nor for quizzes |
| **warning** | the question should be looked at | an option much longer than the others, which may give the answer away; feedback or an expected answer missing in a language |
| **note** | worth knowing | a quiz question without an exam variant; two or three options in a question not meant for exams, which is enough for a quiz but not for an exam (§ 5 (3) a AT); a labelling question meant for quizzes, which show choice questions only; a concept without questions |

Notes are counted but not listed unless you add `--notes`. Retired questions are checked only for their identifier, concept and the basic fields, not for their content. The command ends with exit code 1 if there is at least one error, so it can be used in scripts.

## Deleting and retiring questions

```
markwise question delete "D:\Teaching\Statistics\pool" r-002 --yes
```

Without `--yes` nothing happens. A **draft** that was never in an exam is deleted, and its identifier becomes free again. **Every other question is retired instead**: its status becomes `retired` and its file stays, so that past exams and their statistics remain traceable and the identifier is never given to another question. Add `--used-in-exam` to retire a draft that was used in an exam.

A draft with exam variants is only deleted together with a decision about them: `--variants delete` deletes or retires them as well, `--variants detach` makes them questions of their own with new identifiers and with the settings they inherited written into their files. Without `--variants` the command lists the variants and changes nothing.

## Importing an existing question bank

Question banks in the earlier YAML format (a `pool.toml` with German keys such as `fragen`, `sprachen`, and questions with `konzept`, `niveau`, `frage`, `richtig`, `optionen`) are converted with:

```
markwise import "D:\Teaching\Statistics\pool.toml" "D:\Teaching\Statistics\markwise-pool"
```

The import creates the pool if it does not exist yet, converts every question, copies the images and keeps fields it does not know. Texts wrapped by hand in the earlier files, so that they read well in an editor, become one line per paragraph; a pool imported before that can be tidied with `markwise pool unwrap <pool>` (it first counts, `--yes` rewrites), which keeps questions the import wrote and nobody changed counting as untouched. Concepts get their names and short descriptions from the website's concept pages, where the earlier `pool.toml` points to them. The import reports how many questions it **created** and which concepts it **named**.

The import can be run again at any time, for example while the old question bank is still being edited. It never overwrites a question silently, and sorts every question into one of these groups:

| Group | Meaning | What happens |
|---|---|---|
| unchanged | the source file has not changed since the last import | nothing |
| changed in source | the source changed, the Markwise copy did not | listed; taken over only with `--update` |
| updated | as above, run with `--update` | the Markwise copy is replaced |
| conflicts | the question was also edited in Markwise, or a file with its identifier already existed | nothing; decide by hand |

The import remembers what it did in the file `.import.toml` inside the pool; leave it there.

## Importing quizzes of the platform

The quizzes of the Hands-on Computer Science platform hold their questions as Markdown, one file per language (`de.md`, `en.md`) in a folder per quiz. `markwise import-quiz` takes them into a pool:

```
markwise pool init "D:\Pools\computer-science" --name "Computer Science" --prefix hcs
markwise import-quiz "D:\Pools\computer-science" "D:\platform\content\python-loops-quiz" --levels-from "D:\Teaching\LiFi\questions"
```

Each heading becomes a question, joined across the languages by its `{#id}` or, where a quiz has none, by its position; a question without an identifier gets a new one from the pool's prefix. The concept is the folder's name without `-quiz`, named after the quiz unless `--name` says otherwise. A hint such as *(Several answers may be correct.)* is taken out of the text, because the type says it; a code block below the text becomes the question's code, per language where the languages differ; the quote after the options becomes the **takeaway**. Every question arrives as a draft meant for quizzes only (`exam: false`, `quiz: true`), which the quiz export of the platform takes only once examiners have released it. Its level comes from a question with the same identifier in a folder of the earlier format (`--levels-from`), otherwise it is *apply* for a question with code and *understand* for any other; its time is a minute, half a minute more for several correct answers and half a minute more for code. A question already in the pool, by identifier or by its text, code and options, is left as it is, so the import can run again.

## Modules

```
markwise module init <module folder> --name "<name>" --short-name <short name> [--name-en "<English name>"] --pool <pool> [--pool <another pool>]
markwise module show <module folder>
markwise module set <module folder> [--name "<name>"] [--short-name <short name>] [--name-en "<English name>"]
```

`module init` writes `module.toml` into the folder. The pools are stored relative to the module folder when they are on the same drive, so module and pools can move together. `module show` lists the module's pools and every exam found below the module folder. `module set` changes the names; `--name-en ""` removes the English one. An exam in English prints `name_en` where there is one, and `name` otherwise. The examination regulations are `hsos-at-2026` (§ 5 (3) of the general examination regulations of Hochschule Osnabrück) for now. The place where new exams go is set by `exam_path` in `module.toml`; edit it to follow your own filing scheme.

## Command reference

Every command accepts `--json` and then answers in JSON instead of text, for scripts and agents. `markwise <command> --help` shows the options of a command. Agents find how to use it, with the rules they have to keep, in the skill [skills/markwise/SKILL.md](skills/markwise/SKILL.md) (in German); a test makes sure it names every command.

| Command | What it does |
|---|---|
| `markwise pool init <folder> --name <name> [--languages de,en]` | create an empty pool |
| `markwise pool languages <pool> [de,en]` | show the languages of a pool, or change them |
| `markwise pool init <folder> --name <name> [--languages de,en] [--prefix <prefix>]` | create an empty pool; `--prefix` fixes the prefix of new identifiers |
| `markwise pool unwrap <pool> [--yes]` | count, and with `--yes` join, text lines that were wrapped by hand into paragraphs |
| `markwise question new <pool> --concept <concept> [--type single\|multiple\|free_text\|labels] [--vignette <id>]` | create a question from the template of its type, referring to a vignette if given |
| `markwise question list <pool or module> [--search] [--concept] [--status] [--type] [--level] [--use exam\|quiz] [--vignette <id>] [--findings errors\|warnings\|none]` | list questions, searched and filtered; a module folder lists all its pools |
| `markwise question show <pool> <id>` | print a question file |
| `markwise question release <pool> <id> [--by <name>]` | release a question as examiner; a second examiner adds their name |
| `markwise question withdraw <pool> <id> [--by <name>]` | take back your release |
| `markwise question variant <pool> <id> [--by <name>]` | create an exam variant of a quiz question (`<id>-v1`, …): its texts as a copy to vary, its settings inherited |
| `markwise question retire <pool> <id>` / `restore` | take a question out of new exams / back in, as a draft |
| `markwise question move <pool> <id> <concept>` | put a question, with its exam variants, under another concept; the identifiers stay |
| `markwise question set <pool> <id> <field> <value> [--from-file]` | change one field by a dotted path (`level`, `exam`, `quiz`, `vignette`, `stem.de`, `options.b.correct`); `true`, `false` and numbers are understood; with `--from-file` the value is a UTF-8 file whose text is set |
| `markwise question delete <pool> <id> --yes [--used-in-exam] [--variants delete\|detach]` | delete a draft, retire anything else; for a question with variants, delete them too or detach them |
| `markwise check <pool> [--notes]` | check every question and vignette of a pool |
| `markwise import <old pool.toml> <pool> [--update]` | import a question bank in the earlier format |
| `markwise import-quiz <pool> <quiz folder>… [--concept] [--name] [--levels-from <folder>]` | import quizzes of the Hands-on Computer Science platform |
| `markwise concept list <pool>` | list the concepts with name, description and number of questions |
| `markwise concept add <pool> <name> [--description]` | add a concept; its identifier is made from the name |
| `markwise concept edit <pool> <id> [--name] [--description]` | rename or describe a concept; identifier and folder stay |
| `markwise concept delete <pool> <id>` | delete a concept that has no questions |
| `markwise vignette list <pool or module> [--search] [--lang]` | list the vignettes with their questions; a module folder lists all its pools |
| `markwise vignette show <pool> <id>` | print a vignette file |
| `markwise vignette new <pool> [--title] [--text] [--lang] [--time]` | create a vignette (`<prefix>-vig-001`, …), with title and text in one language |
| `markwise vignette set <pool> <id> <field> <value> [--from-file]` | change one field by a dotted path (`title.en`, `text.de`, `time_seconds`, `code.de`, `image`) |
| `markwise vignette delete <pool> <id>` | delete a vignette that no question refers to |
| `markwise image list <pool or module> [--search] [--unused] [--missing]` | list the figures with the questions and vignettes showing them; exit code 1 if a name has no file |
| `markwise image add <pool> <file> [--name]` | copy a PNG, SVG or JPEG file into the pool; the same picture is not copied twice |
| `markwise image rename <pool> <name> <new>` | rename a figure; every question and vignette of the pool follows |
| `markwise image replace <pool> <name> <file>` | put another picture behind a figure, keeping its name |
| `markwise image delete <pool> <name>` | delete a figure that nothing shows |
| `markwise module init <folder> --name <name> --short-name <short> --pool <pool>` | create a module |
| `markwise module show <folder>` | show a module's pools and exams |
| `markwise module add-pool <folder> <pool>` | let a module draw from another pool |
| `markwise module remove-pool <folder> <pool>` | detach a pool from a module; the pool stays |
| `markwise llm key [--key <key>] [--from-env]` | check an OpenAI API key and store it in the Windows credential store; `--from-env` takes it from `OPENAI_API_KEY`, without either it is asked for without showing it |
| `markwise llm models` | list the models the stored key may use |
| `markwise llm use [--model <model>] [--off]` | switch the language model on (and choose the model) or off |
| `markwise assist review <pool> <id> [--lang de]` | let the model check the question with its answers and complete it; prints findings, proposed texts per field and language, and new wrong options if some are missing; changes nothing |
| `markwise assist numbers <pool> <id>` | let the model propose other numbers for a free-text calculation, with its worked-out answer; changes nothing |
| `markwise exam new <module> --title <title> --date <YYYY-MM-DD> [--lang de\|en] [--answers sheet\|inline]` | create an exam in its folder below the module |
| `markwise exam add <exam> <pool> <id> [--points]` | add a question; its points follow from its time unless given |
| `markwise exam remove <exam> <id>` | take a question out of the exam |
| `markwise exam section <exam> --title <title> [--note <text>] [--before <id>] [--concept <id> …] [--pool <pool>]` | add a section that starts before a question, or at the end, optionally about one or more concepts (`--concept` repeated) |
| `markwise exam section <exam> --remove <section>` | remove a section; its questions stay |
| `markwise exam rename <exam> [--title <title>] [--date <YYYY-MM-DD>]` | give an exam a new title or date; its folder follows |
| `markwise exam show <exam>` | show an exam with its questions, points and what the check finds |
| `markwise exam settings <exam> [--duration <min>] [--shuffle none\|groups\|individual\|options] [--scoring all\|partial] [--spares N] [--examiner <name>]…` | set duration, shuffling, the scoring of questions with several correct options, spare booklets and examiners |
| `markwise exam blueprint <exam> --concept <id> [--count N] [--level] [--points] [--pool]` / `--clear` | add a row to the blueprint, or clear it |
| `markwise exam draw <exam> [--allow-other-exams] [--seed N]` | replace the questions by questions drawn by the blueprint; sections stay |
| `markwise exam redraw <exam> <id>` | swap one question for another of its concept |
| `markwise exam participants <exam> [<export>] [--number <column>] [--last-name] [--first-name] [--name]` / `--remove` | read the participant list from a CSV or Excel export, or show how many are listed |
| `markwise exam freeze <exam> [--by <name>]` / `--undo` | copy the questions into the exam folder and fix the exam, or unfreeze it |
| `markwise exam print <exam> [--booklets N] [--anonymous\|--named] [--split\|--no-split]` | typeset the booklets (one per participant plus the spares, or N anonymous ones, also with a list when `--anonymous` is given, which the exam remembers), the answer key and `layout.json` into the exam's print folder; `--split` (remembered too) also writes each booklet as a PDF of its own into a subfolder |
| `markwise exam scan <exam> [<scan.pdf>…]` / `--forget <file>` | read scanned PDFs into the exam, or forget the pages of one; without files, show booklets, open cases and problems |
| `markwise exam cases <exam> [--all]` | list the open doubtful cases (with `--all` the decided ones too) with the paths of their image crops |
| `markwise exam decide <exam> <case> <value> [--by <name>]` / `--undo` | decide a case: `ticked` or `empty` for a box, the digits of a student number, the points of a free-text answer |
| `markwise exam grade <exam> [--strike N] [--unstrike N] [--pass-share P] [--mean-less P\|off] [--steps P,P,…] [--default-key] [--by <name>] [--write]` | points, pass mark, grades and item analysis by § 5 (3) AT; strike question N for everybody or count it again; set the exam's own pass mark and the nine grade steps from 1.0 to 3.7, or go back to those of the regulations; `--write` writes the results workbook |
| `markwise app` | open the app window |
| `markwise shortcut [--folder <folder>]` | create the Start menu entry (or put it into another folder) |
| `markwise serve [--port 8765]` | serve the core on 127.0.0.1 for developing the interface in a browser |

Exit codes: `0` success, `1` the check found errors or the import found conflicts or problems, `2` wrong input (for example a folder without `pool.toml`, or a missing `--yes`).

## Scan test

Before the first exam, a test sheet shows whether Markwise reads the ticks from the university's copier reliably. The tool for it is a script in this repository:

```
python tools\scan_test.py make work\scan-test
```

writes two test sheets, a one-page instruction sheet in German that says how to fill in which box, and the layout. Print the sheets without scaling, fill them in as the instructions say, and scan them at the copier as a PDF at 300 dpi in greyscale. Then:

```
python tools\scan_test.py read <scan.pdf> work\scan-test\results
```

prints for each sheet whether the page code, the orientation, the student number and every box were read as expected, and saves image crops of the uncertain boxes and a control image per page. The `work` folder is never part of the repository.

For a first test without a pen, Markwise can fill in the sheets itself, with marks that look handwritten (crosses and ticks in ballpoint blue and black, small and oversized crosses, blackened boxes, half strokes, faint, normal and erased pencil, a circled box, felt-tip crosses, the student numbers written and ticked), exactly as the instruction sheet asks:

```
python tools\fill_test_sheet.py fill work\scan-test\scan-test-sheets.pdf work\scan-test\filled.pdf
```

Print the filled sheets without scaling and scan them as above; this tests printer, paper and copier, though not real pens. `python tools\fill_test_sheet.py simulate <filled.pdf> <scan.pdf>` imitates such a scan (slightly turned and shifted, blurred, noisy, grey paper, the second sheet upside down), to check the reader before anything is printed.

## Not there yet

| What | Planned for |
|---|---|
| Exports for the examinations office, inspection copies | 15 Jan 2027 |
| A grade scheme of one's own for exams outside § 5 (3) AT | when such an exam comes up |
| Marking free-text answers on screen; more help from a language model (drafting expected answers, other providers and local models) | after the first exams in early 2027 |

## Privacy

Markwise runs on your computer and sends nothing anywhere except two kinds of request. At start it asks the public GitHub API for the releases of this repository (see [New versions](#new-versions)); the request carries only what every web request carries, the address of your computer, and names Markwise and its version, and **Settings** switches it off. And if you switch on the language model, then the text and figures of the question you are working on go to OpenAI when you press **Check with AI** or **Propose other numbers**, and nothing else. Question pools contain no personal data. Names, student numbers, scans and grades exist only in the exam folders below a module folder, which belongs where only authorised people have access, as exam documents do today.

This repository holds code, documentation and invented test data only. Real exams, scans, participant lists and grades never go into it.

## Development

```
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

The interface is a Svelte app in `frontend/`. Its build goes into `src/markwise/app/static/` and is part of the repository, so running Markwise needs no Node.js. To work on the interface (Node.js 20 or newer):

```
cd frontend
npm install
npm run dev          # http://localhost:5173, with markwise serve running in a second terminal
npm run build        # before committing: updates src/markwise/app/static
```

In the browser the interface reaches the core through `markwise serve`, which listens on 127.0.0.1 only and refuses requests that do not come from the interface. `markwise app --dev` opens the window on the development server instead of the build, and `--debug` allows the developer tools.

The logo, a white tick on a rounded square in the blue of Hochschule Osnabrück (#009ee3), the accent colour of the interface, is drawn by `python tools\make_icon.py`, which writes the favicon of the interface and the Windows icon `src/markwise/app/markwise.ico`.

The concept is in [docs/concept.md](docs/concept.md), the question format in [docs/question-format.md](docs/question-format.md). A clickable prototype of the interface (look and feel only, sample data, no logic) is in [prototype/](prototype/): open `prototype/index.html` in a browser.

Developed at Hochschule Osnabrück by Prof. Dr. Nicolas Meseth.

## License

Copyright © 2026 Nicolas Meseth

Markwise is free software: you can redistribute it and/or modify it under the terms of the [GNU Affero General Public License, version 3](LICENSE), as published by the Free Software Foundation. It is distributed in the hope that it will be useful, but without any warranty, without even the implied warranty of merchantability or fitness for a particular purpose; see the license for details.

Whoever passes Markwise on, changed or unchanged, as a file or as a service over a network, has to offer its complete source code under the same license. This repository is that source code for every published version.

Markwise uses libraries with their own licenses, among them PyMuPDF (AGPL-3.0), Typst, KaTeX, mitex, highlight.js and Source Serif 4; the licenses of the fonts and scripts in the interface are in `src/markwise/app/static/licenses/`. From version 0.1.1 on, the app built with PyInstaller carries this license and the metadata with the license of each Python library in its folder `_internal`; for version 0.1.0, the license is attached to the release.
