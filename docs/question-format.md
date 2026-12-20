# Question pool format

A question pool is a folder with a `pool.toml` and one YAML file per question. It holds no personal data and can be shared as it is.

```
pool.toml
questions/<concept>/<id>.yaml
images/<name>.svg | .png
```

## `pool.toml`

```toml
name = "LiFi Project"
languages = ["de", "en"]   # every question needs stem, options and feedback in each
min_options = 4            # never below 4 (§ 5 (3) a of the general examination regulations)
max_options = 5
id_prefix = "lifi"         # prefix of new identifiers, made from the name when first needed; then it stays

# The concepts, each with a name and a short description in plain words. The key is the identifier
# Markwise makes from the name; it names the folder of the concept's questions and never changes.
# Without any [concepts] table, the folder names under questions/ are the concepts.
[concepts.code-systems]
name = "Code Systems"
description = "A code system is a table that assigns symbols to meanings."

[concepts.zahlensysteme-und-codes]
name = "Zahlensysteme und Codes"
description = "Wie Zahlen in verschiedenen Basen geschrieben werden."
```

The identifier is the name in lower case, with umlauts written out (`ä` becomes `ae`) and everything that is not a letter or digit turned into a hyphen. Renaming a concept changes only its name. An earlier `concepts = ["code-systems", …]` list of identifiers is still read; such concepts show a name made from the identifier until someone names them.

## A question

```yaml
id: lifi-007               # prefix of the pool and a running number (imported questions keep theirs, e.g. cs-001)
concept: code-systems      # the concept's identifier, equal to the folder name
type: single               # single | multiple | free_text
level: understand          # remember | understand | apply
time_seconds: 60           # how long answering takes, in seconds (5 to 3600); the exam turns it into points
status: draft              # draft | released | piloted | retired; only released or piloted questions are used anywhere
exam: true                 # may be used in an exam; without the field: true
quiz: false                # may be used in quizzes (the practice platform and the live quiz of Classroom Live); without the field: false
variant_of: cs-001         # exam variants only (id cs-001-v1, cs-001-v2 …): the quiz question they vary
vignette: cs-vig-001       # optional: the vignette (situation, case, scenario) the question refers to
released_by: [Examiner A, Examiner B]   # the examiners who released it; releasing makes a draft released
created_by: Examiner A     # written by Markwise: who created the question, and when
created_at: 2026-10-24
changed_by: Examiner B     # written by Markwise: who changed it last, and when
changed_at: 2026-10-25
coverage: "Deck 08, frames 5 to 7"   # optional: where the material is taught
misconception: code-equals-encryption # optional
session: 6                 # optional

stem:
  de: |
    Fragetext.
  en: |
    Question text.
image: decision-levels     # optional: one figure, a file in images/ (.svg, .png or .jpg), named without extension
# images: [ipo-chain, layer-stack]   # several figures instead, in this order
# image_columns: 2                   # how several figures are laid out: 1 one below the other (default), n in n columns
code: |                    # optional: a code block below the stem
  led.set_color(255, 0, 0)
code_language: python      # optional: the language of the code, for highlighting; without it Markwise guesses
# code: {de: 'print("kalt")', en: 'print("cold")'}   # code per language, where only its texts differ

options:                   # single and multiple only
  - id: a
    correct: false
    text:     {de: "...", en: "..."}
    feedback: {de: "Why this is wrong.", en: "..."}
  - id: b
    correct: true
    text:     {de: "...", en: "..."}
    feedback: {de: "Why this is right.", en: "..."}
keep_order: true           # optional: a shuffled exam leaves the options in this order
```

Identifiers are never reused: a question that is not a draft is retired instead of deleted, and its file stays. Only a deleted draft frees its identifier.

A question can be meant for exams, for quizzes, or for both, and a new question starts as `exam: true` and `quiz: false`. Whatever its use, a question appears in an exam or a quiz only once it is released: its status has to be `released` or `piloted`, since a piloted question has been released before. Exam variants are created from quiz questions, and a variant may itself be used in quizzes as well.

Files written before 2 December 2026 say `public` instead of `quiz`, and a missing `exam` meant there that the question was for exams exactly when it was not public. Markwise reads `public` as `quiz` at the same place in the file, writes out `exam` with the old meaning where the field was missing, and saves the new names the next time it saves the question.

An exam variant inherits `type`, `level`, `time_seconds`, `coverage`, `misconception` and, for free text, `lines` and `half_points` from the question named in `variant_of` whenever its own file does not set them. Markwise writes a new variant without these fields, so that a change at the parent reaches it; a variant that sets one of them keeps its own value until the field is removed again. Its identifier is the parent's with `-v` and a running number, which is never given twice.

In a shuffled exam the options of every choice question are shuffled per booklet and lettered a, b, c … in the order they are printed. `keep_order: true` keeps them in the order of the file, for options that build on each other, such as "all of the above" or numbers in ascending order.

`single` has exactly one correct option. `multiple` has at least one; one correct option is allowed, so that the number of correct answers cannot be guessed.

A free-text question has no options and instead:

```yaml
type: free_text
time_seconds: 300
half_points: true
lines: 10                  # size of the answer area
expected: {de: "...", en: "..."}
marking_notes: {de: "...", en: "..."}
```

Points are not part of a question. They belong to an exam, which suggests them from the questions' times and fixes them when it is frozen (§ 5 (3) c of the general examination regulations); how difficult a question really is, the item analysis measures after an exam.

A choice question may end in a `takeaway: {de: "...", en: "..."}`: the sentence a student should keep, shown in the quiz after the answer and never printed in an exam.

A question not meant for exams (`exam: false`) may have two or three options; one that may go into an exam needs at least four (§ 5 (3) a of the general examination regulations).

Texts may use inline Markdown: `**bold**`, `*italic*` and `` `code` ``.

Markwise notes who created a question and who changed it last, with the name from its settings or else the Windows user name, so that several people can work on one pool in a shared folder. It keeps no further history.

Fields Markwise does not know stay in the file when Markwise saves it, together with comments and the layout of the untouched parts.

## Vignettes

A vignette describes a situation, a case or a scenario that several questions refer to. It is a file of its own in
the pool's `vignettes` folder, named after its identifier, and a question names it in its optional field
`vignette`. Questions without the field stay as they are, so a pool without a `vignettes` folder is fine.

```yaml
# vignettes/cs-vig-001.yaml
id: cs-vig-001
title: {de: "Der Online-Shop", en: "The online shop"}
created_by: Examiner A
created_at: 2026-12-17
text:
  de: |
    Ein kleiner Online-Shop verkauft …
  en: |
    A small online shop sells …
# image, images, image_columns, code and code_language as in a question
```

A vignette has no points, no time, no status and no release of its own. The time students need to read it belongs
in the `time_seconds` of its questions, so that an exam's time comes from its questions alone; an older vignette
file with a `time_seconds` of its own is read without it, and Markwise drops the field the next time it saves the
vignette. Only its questions are released and scored, and a
change to the vignette reaches released questions without a new release. In an exam its questions stand together
as a block where the first of them stands; the booklet prints the vignette once, in a grey box right before them,
with a line saying which questions it belongs to, and shuffling moves the block as one unit while keeping its order.
With an answer sheet the vignette stands in the question booklet. A vignette that questions still refer to cannot
be deleted. Freezing an exam copies its vignettes along with its questions.

## Checks

`markwise check <pool>` reports errors (the question cannot be used), warnings (it should be looked at) and notes (worth knowing):

- errors: required fields missing or of the wrong kind, identifier differs from the file name, concept differs from the folder or is unknown, a language missing, too few or too many options, duplicate option ids, the number of correct options does not fit the type, image file missing, `variant_of` pointing to a missing question or another concept, `vignette` naming a vignette the pool does not have (`vignette_missing`), a question meant neither for exams nor for quizzes (`no_use`), duplicate identifiers;
- errors also: a time outside 5 seconds to one hour;
- warnings: an option much longer than the others (it may give itself away), an expected answer missing in a language; the feedback on an option is optional and never reported;
- notes: a question without a time, a quiz question without an exam variant (`quiz` true and `exam` false, `no_variant`), two or three options in a question not meant for exams (`option_count_quiz`), a labelling question meant for quizzes, which show choice questions only (`label_quiz`), a concept without questions.

Whether a question is released is not part of this check, because a draft is a normal state in a pool. An exam checks it for every question it holds: a question that is not released yet is an error there (`exam_not_released`), so that the exam can be neither printed nor frozen, and a question not meant for exams is a warning (`exam_not_for_exams`).

Retired questions only have to stay readable.

A vignette needs a text in every language of the pool (`vignette_text_missing`, an error) and should have a title in each (`vignette_title_missing`, a warning); its figures must exist. In an exam, a vignette without text in the exam's language is an error (`exam_vignette_language`), and a question standing apart from the others of its vignette is a warning (`exam_vignette_split`), which Markwise itself avoids by keeping them together.

## Importing the earlier YAML format

`markwise import <old pool.toml> <new pool folder>` converts a question bank in the earlier format (German keys: `konzept`, `niveau`, `oeffentlich`, `frage`, `richtig`, `optionen` with `kennung`, `text`, `begruendung`) into this format. It maps the keys and values, derives `type` from `richtig` (a single letter is `single`, a list is `multiple`), copies the images and keeps unknown fields. `oeffentlich` becomes `quiz`, and `exam` is set to true exactly when the question was not `oeffentlich`, as the earlier format meant it. Concepts take their names from the concept pages of the website (`title`) and their short descriptions from the `subtitle` or else the first sentence of the summary; a later import fills in names that are still missing and never overwrites one given in Markwise. It never overwrites an existing question: questions that changed in the source since the last import are listed instead.
