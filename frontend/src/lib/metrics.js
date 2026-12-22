// What the figures on the results page mean, how they are worked out and how to read them (Nicolas, 2026-12-22).
// The rules here mirror grading.py; whoever changes a threshold there changes the text here. `here` adds what the
// figure says about the exam that is open: it gets the results and a number formatter and may answer null.

export const METRICS = ["discrimination", "rate", "flags", "mark", "above", "maximum", "mean", "passed", "scoring", "struck"];

const percent = (x) => Math.round(100 * x);
// how far a correlation strays from zero by chance alone in 95 of 100 cases, roughly
const chance = (n) => Math.min(1, 2 / Math.sqrt(n));
const known = (result, key) => result.analysis.filter((a) => !a.struck && a[key] !== null && a[key] !== undefined);

const TEXTS = {
  de: {
    discrimination: {
      name: "Trennschärfe",
      short: "Unterscheidet die Frage zwischen starken und schwachen Prüflingen?",
      what: "Die Trennschärfe sagt, ob eine Frage dasselbe misst wie der Rest der Klausur. Sie ist hoch, wenn vor allem diejenigen die Frage lösen, die auch sonst viele Punkte haben, und niedrig, wenn das Lösen der Frage mit dem übrigen Ergebnis nichts zu tun hat.",
      how: "Für jedes Heft nimmt Markwise zwei Zahlen: die Punkte in dieser Frage und die Summe der Punkte in allen anderen Fragen. Die Trennschärfe ist die Korrelation (nach Pearson) zwischen beiden und liegt zwischen −1 und +1. Die Frage selbst bleibt aus der Summe heraus, weil sie sonst mit sich selbst zusammenhinge. Fachlich heißt das korrigierte Item-Skala-Korrelation. Fehlt eine Antwort, zählt sie mit 0 Punkten.",
      scale: [["ab 0,3", "gut, die Frage trennt deutlich"], ["0,2 bis 0,3", "brauchbar"], ["0,1 bis 0,2", "schwach, bei Gelegenheit überarbeiten"],
        ["0 bis 0,1", "trennt nicht, Markwise markiert die Frage"], ["unter 0", "trennt verkehrt: Schwächere lösen sie eher als Stärkere"],
        ["–", "nicht berechenbar: alle haben gleich viele Punkte, oder es sind weniger als drei Hefte"]],
      read: "Sieh dir bei einem negativen Wert zuerst die hinterlegte Lösung an, denn oft ist die falsche Option als richtig markiert oder der Text ist missverständlich. Bei Werten um 0 kann die Frage zu leicht oder zu schwer sein, denn wenn fast alle dasselbe ankreuzen, gibt es kaum etwas zu trennen. Eine niedrige Trennschärfe allein ist noch kein Grund zum Streichen, sie sagt nur, wo sich das Hinsehen lohnt.",
      here: (r, num) => {
        const items = known(r, "discrimination");
        if (r.participants < 3 || !items.length) return null;
        const low = items.filter((a) => a.discrimination < 0.1).length;
        return `${low} von ${items.length} berechneten Fragen ${low === 1 ? "liegt" : "liegen"} unter 0,1. Bei ${r.participants} Heften schwankt der Wert allein durch Zufall um etwa ±${num(chance(r.participants), 1)}${r.participants < 50 ? "; kleine Unterschiede bedeuten hier also wenig" : ""}.`;
      },
    },
    rate: {
      name: "Lösungsquote",
      short: "Wie leicht oder schwer war die Frage?",
      what: "Die Lösungsquote ist der Anteil der Punkte einer Frage, den alle Hefte zusammen erreicht haben. Je höher sie ist, desto leichter war die Frage. In der Literatur heißt sie Schwierigkeitsindex, was leicht in die Irre führt, weil ein hoher Index eine leichte Frage bedeutet.",
      how: "Durchschnitt der erreichten Punkte in dieser Frage, geteilt durch ihre Höchstpunktzahl. Bei einer Frage mit alles oder nichts ist das einfach der Anteil der Hefte mit richtiger Antwort. Bei Beschriftungsfragen steht darunter zusätzlich die Quote je Markierung.",
      scale: [["über 95 %", "sehr leicht, Markwise markiert die Frage"], ["80 bis 95 %", "leicht"], ["40 bis 80 %", "mittel, hier trennen Fragen meist am besten"],
        ["20 bis 40 %", "schwer"], ["unter 20 %", "sehr schwer, Markwise markiert die Frage"]],
      read: "Vergleiche die Quote mit dem, was reines Raten bringt: Bei vier Optionen mit einer richtigen sind das 25 %. Liegt eine solche Frage darunter, zieht eine falsche Option die Leute gezielt an. Prüfe dann die Lösung und die Formulierung und ob der Stoff wirklich dran war. Sehr leichte Fragen sind in Ordnung, wenn sie Grundlagen abfragen, tragen aber wenig zur Unterscheidung bei.",
      here: (r) => {
        const items = known(r, "rate");
        if (!items.length) return null;
        const by = [...items].sort((a, b) => a.rate - b.rate);
        return `Am schwersten war Frage ${by[0].number} mit ${percent(by[0].rate)} %, am leichtesten Frage ${by.at(-1).number} mit ${percent(by.at(-1).rate)} %.`;
      },
    },
    flags: {
      name: "Auffällig",
      short: "Welche Fragen solltest du vor dem Feststellen der Noten prüfen?",
      what: "Markwise markiert Fragen, deren Zahlen aus dem Rahmen fallen. Das ist ein Hinweis zum Nachsehen und kein Urteil: Die Frage zählt weiter, bis du sie streichst.",
      how: "Geprüft werden Lösungsquote und Trennschärfe mit festen Schwellen. Eine Frage kann mehrere Markierungen tragen.",
      scale: [["sehr schwer", "Lösungsquote unter 20 %"], ["sehr leicht", "Lösungsquote über 95 %"], ["trennt nicht", "Trennschärfe von 0 bis unter 0,1"], ["trennt verkehrt", "Trennschärfe unter 0"]],
      read: "Am dringendsten ist „trennt verkehrt“, vor allem zusammen mit „sehr schwer“, denn das deutet auf eine falsche Lösung hin. „Sehr leicht“ und „trennt nicht“ treten oft gemeinsam auf und sind dann meist harmlos. § 5 Abs. 3 d AT verlangt, dass auffällige Fragen vor dem Feststellen der Ergebnisse geprüft werden.",
      here: (r) => { const n = r.analysis.filter((a) => a.flags.length).length; return `${n} von ${r.analysis.length} Fragen ${n === 1 ? "ist" : "sind"} auffällig.`; },
    },
    mark: {
      name: "Bestehensgrenze",
      short: "Ab wie vielen Punkten ist die Klausur bestanden?",
      what: "Wer mindestens so viele Punkte hat, besteht mit 4,0 oder besser; darunter gibt es eine 5,0.",
      how: "Nach § 5 Abs. 3 e AT rechnet Markwise zwei Werte aus, nämlich 60 % der erreichbaren Punkte und 80 % des Durchschnitts, und nimmt den niedrigeren. Unter „Notenschlüssel“ lassen sich beide Werte für diese Klausur ändern.",
      read: "Greift der Wert aus dem Durchschnitt, war die Klausur im Mittel schwer, und die Grenze sinkt zugunsten der Prüflinge. Weil der Durchschnitt von allen Heften abhängt, kann sich die Grenze noch verschieben, solange Hefte fehlen oder Zweifelsfälle offen sind.",
      here: (r, num) => `${num(r.pass_mark)} von ${num(r.maximum)} Punkten${r.key.own ? " nach eigenem Notenschlüssel" : ""}, bestimmt durch ${r.pass_by_mean !== null && r.pass_by_mean < r.pass_by_share ? "den Durchschnitt" : "den Anteil der erreichbaren Punkte"}.`,
    },
    above: {
      name: "Über der Grenze",
      short: "Woraus folgt die Note?",
      what: "Die Note hängt nicht vom Anteil an allen Punkten ab, sondern davon, wie weit jemand über der Bestehensgrenze liegt.",
      how: "Punkte über der Bestehensgrenze, geteilt durch die Punkte, die über ihr erreichbar waren. Ein Beispiel: Bei 60 Punkten Maximum und einer Grenze von 36 sind 24 Punkte darüber erreichbar. Wer 48 Punkte hat, liegt 12 darüber, also bei 50 %, und bekommt nach § 5 Abs. 3 f AT eine 2,3.",
      read: "0 % heißt gerade bestanden, 100 % volle Punktzahl. Wer unter der Grenze liegt, hat hier einen Strich. Ab welchem Anteil es welche Note gibt, steht unter „Notenschlüssel“, dort auch in Punkten.",
    },
    maximum: {
      name: "Erreichbare Punkte",
      short: "Wie viele Punkte gab es höchstens?",
      what: "Die Summe der Punkte aller Fragen, die zählen. Der Anteil in Prozent in der Notentabelle bezieht sich auf diese Zahl.",
      how: "Punkte aller Fragen der Klausur ohne die gestrichenen.",
      read: "Streichst du eine Frage, sinkt das Maximum, und Bestehensgrenze und Noten werden neu berechnet.",
    },
    mean: {
      name: "Durchschnitt",
      short: "Wie viele Punkte wurden im Mittel erreicht?",
      what: "Das arithmetische Mittel der Punkte aller eingelesenen Hefte, auch der nicht bestandenen.",
      how: "Summe der Punkte aller Hefte, geteilt durch ihre Zahl. Gestrichene Fragen zählen nicht mit, gedruckte, aber nicht eingelesene Hefte auch nicht.",
      read: "Der Durchschnitt kann die Bestehensgrenze senken. Bei wenigen Heften verschiebt ihn schon ein einzelnes sehr gutes oder leeres Heft; ein leeres Reserveheft gehört deshalb nicht in den Scan.",
      here: (r, num) => (r.maximum ? `${num(r.mean)} von ${num(r.maximum)} Punkten, das sind ${percent(r.mean / r.maximum)} %.` : null),
    },
    passed: {
      name: "Bestanden",
      short: "Wie viele haben bestanden?",
      what: "Die Zahl der Hefte mit einer Note von 4,0 oder besser, bezogen auf alle eingelesenen Hefte.",
      how: "Gezählt werden alle Hefte ab der Bestehensgrenze, dazu Hefte, die nur ohne eine Streichung bestanden hätten: Niemand wird durch das Streichen schlechter gestellt.",
      read: "Solange oben „Vorläufig“ steht, kann sich die Zahl noch ändern, weil Kreuze, Freitextpunkte oder Seiten fehlen.",
    },
    scoring: {
      name: "Mehrfachwahl",
      short: "Wie werden Fragen mit mehreren richtigen Antworten bewertet?",
      what: "Die Einstellung der Klausur, was eine nur teilweise richtige Antwort wert ist. Fragen mit genau einer richtigen Option sind davon nicht betroffen, dort gibt es immer alle Punkte oder keine.",
      how: "Bei „Alles oder nichts“ gibt es die Punkte nur, wenn genau die richtigen Optionen angekreuzt sind. Bei „Teilpunkte“ zählt jedes richtige Kreuz einen Anteil, und jedes falsche nimmt einen zurück; weniger als 0 Punkte gibt es nie.",
      read: "Alles oder nichts macht Fragen mit mehreren richtigen Antworten deutlich schwerer. Deren niedrige Lösungsquote ist dann zum Teil Folge der Regel und nicht der Frage.",
    },
    struck: {
      name: "Gestrichen",
      short: "Was passiert, wenn du eine Frage streichst?",
      what: "Eine gestrichene Frage war fehlerhaft und zählt für niemanden.",
      how: "Maximum, Durchschnitt, Bestehensgrenze und Noten werden ohne die Frage neu berechnet. Wer dadurch eine schlechtere Note bekäme, behält die Note ohne Streichung (§ 5 Abs. 3 d AT); in der Notentabelle steht das als Hinweis.",
      read: "Streichen sollten nur beide Prüfenden gemeinsam, und nur wegen eines Fehlers in der Frage, nicht weil sie schwer war. Die Streichung wird mit deinem Namen protokolliert und lässt sich zurücknehmen.",
    },
  },
  en: {
    discrimination: {
      name: "Discrimination",
      short: "Does the question tell strong from weak students?",
      what: "Discrimination says whether a question measures the same as the rest of the exam. It is high when mostly those solve the question who also score well elsewhere, and low when solving it has nothing to do with the rest of the result.",
      how: "For each booklet Markwise takes two numbers: the points in this question and the sum of the points in all other questions. Discrimination is the (Pearson) correlation between the two and lies between −1 and +1. The question itself is left out of the sum, because it would otherwise correlate with itself. The technical term is corrected item-total correlation. A missing answer counts as 0 points.",
      scale: [["0.3 and more", "good, the question discriminates clearly"], ["0.2 to 0.3", "usable"], ["0.1 to 0.2", "weak, revise when you get the chance"],
        ["0 to 0.1", "does not discriminate, Markwise flags the question"], ["below 0", "the wrong way: weaker students solve it more often than stronger ones"],
        ["–", "cannot be worked out: everybody has the same points, or there are fewer than three booklets"]],
      read: "With a negative value, look at the stored solution first, because often the wrong option is marked as correct or the text is misleading. Values around 0 can mean that the question is too easy or too hard, since there is little to tell apart when nearly everybody ticks the same. Low discrimination alone is no reason to strike a question, it only says where a closer look pays off.",
      here: (r, num) => {
        const items = known(r, "discrimination");
        if (r.participants < 3 || !items.length) return null;
        const low = items.filter((a) => a.discrimination < 0.1).length;
        return `${low} of ${items.length} questions worked out ${low === 1 ? "is" : "are"} below 0.1. With ${r.participants} booklets the value strays by about ±${num(chance(r.participants), 1)} through chance alone${r.participants < 50 ? ", so small differences mean little here" : ""}.`;
      },
    },
    rate: {
      name: "Facility",
      short: "How easy or hard was the question?",
      what: "Facility is the share of a question's points that all booklets together reached. The higher it is, the easier the question was. The literature also calls it the difficulty index, which is misleading, because a high index means an easy question.",
      how: "The mean of the points reached in this question, divided by its maximum. For an all-or-nothing question that is simply the share of booklets with the correct answer. Labelling questions also show the share of each marker below.",
      scale: [["above 95 %", "very easy, Markwise flags the question"], ["80 to 95 %", "easy"], ["40 to 80 %", "medium, where questions usually discriminate best"],
        ["20 to 40 %", "hard"], ["below 20 %", "very hard, Markwise flags the question"]],
      read: "Compare the figure with what pure guessing gives: 25 % with four options and one correct. If such a question is below that, a wrong option attracts people. Check the solution, the wording and whether the topic was really covered. Very easy questions are fine when they ask for basics, but add little to telling results apart.",
      here: (r) => {
        const items = known(r, "rate");
        if (!items.length) return null;
        const by = [...items].sort((a, b) => a.rate - b.rate);
        return `The hardest was question ${by[0].number} with ${percent(by[0].rate)} %, the easiest question ${by.at(-1).number} with ${percent(by.at(-1).rate)} %.`;
      },
    },
    flags: {
      name: "Flagged",
      short: "Which questions should you check before the grades are fixed?",
      what: "Markwise flags questions whose figures are out of the ordinary. That is a hint to take a look and no verdict: the question keeps counting until you strike it.",
      how: "Facility and discrimination are checked against fixed thresholds. A question can carry several flags.",
      scale: [["very hard", "facility below 20 %"], ["very easy", "facility above 95 %"], ["does not discriminate", "discrimination from 0 to below 0.1"], ["discriminates the wrong way", "discrimination below 0"]],
      read: "The most urgent one is “discriminates the wrong way”, above all together with “very hard”, because that points to a wrong solution. “Very easy” and “does not discriminate” often come together and are then mostly harmless. § 5 (3) d AT requires flagged questions to be checked before the results are fixed.",
      here: (r) => { const n = r.analysis.filter((a) => a.flags.length).length; return `${n} of ${r.analysis.length} questions ${n === 1 ? "is" : "are"} flagged.`; },
    },
    mark: {
      name: "Pass mark",
      short: "From how many points is the exam passed?",
      what: "Whoever has at least this many points passes with 4.0 or better; below it the grade is 5.0.",
      how: "By § 5 (3) e AT Markwise works out two values, 60 % of the points to reach and 80 % of the mean, and takes the lower one. Under “Grading key” you can change both for this exam.",
      read: "If the value from the mean decides, the exam was hard on average and the mark drops in the students' favour. Because the mean depends on all booklets, the mark can still move while booklets are missing or doubtful cases are open.",
      here: (r, num) => `${num(r.pass_mark)} of ${num(r.maximum)} points${r.key.own ? " by the exam's own grading key" : ""}, decided by ${r.pass_by_mean !== null && r.pass_by_mean < r.pass_by_share ? "the mean" : "the share of the points to reach"}.`,
    },
    above: {
      name: "Above the mark",
      short: "What does the grade follow from?",
      what: "The grade does not depend on the share of all points but on how far somebody is above the pass mark.",
      how: "The points above the pass mark, divided by the points that could be reached above it. An example: with a maximum of 60 points and a mark of 36, 24 points can be reached above it. Whoever has 48 points is 12 above, that is 50 %, and gets a 2.3 by § 5 (3) f AT.",
      read: "0 % means just passed, 100 % full points. Whoever is below the mark has a dash here. From which share each grade is given is under “Grading key”, in points as well.",
    },
    maximum: {
      name: "Points to reach",
      short: "How many points were there at most?",
      what: "The sum of the points of all questions that count. The percentage in the grades table refers to this number.",
      how: "The points of all questions of the exam without those struck.",
      read: "When you strike a question the maximum drops, and pass mark and grades are worked out again.",
    },
    mean: {
      name: "Mean",
      short: "How many points were reached on average?",
      what: "The arithmetic mean of the points of all booklets read, including those that failed.",
      how: "The sum of the points of all booklets, divided by their number. Struck questions do not count, nor do booklets that were printed but not read.",
      read: "The mean can lower the pass mark. With few booklets a single very good or empty one shifts it; an empty spare booklet therefore does not belong in the scan.",
      here: (r, num) => (r.maximum ? `${num(r.mean)} of ${num(r.maximum)} points, that is ${percent(r.mean / r.maximum)} %.` : null),
    },
    passed: {
      name: "Passed",
      short: "How many have passed?",
      what: "The number of booklets with a grade of 4.0 or better, out of all booklets read.",
      how: "All booklets from the pass mark on count, and those that would only have passed without a strike: striking leaves nobody worse off.",
      read: "While “Provisional” stands at the top, the number can still change, because ticks, free-text points or pages are missing.",
    },
    scoring: {
      name: "Multiple choice",
      short: "How are questions with several correct answers scored?",
      what: "The exam's setting for what a partly correct answer is worth. Questions with exactly one correct option are not affected, they always score all points or none.",
      how: "With “All or nothing” the points are given only when exactly the correct options are ticked. With “Partial points” each correct tick counts a share and each wrong one takes a share back; there are never fewer than 0 points.",
      read: "All or nothing makes questions with several correct answers clearly harder. Their low facility is then partly due to the rule and not to the question.",
    },
    struck: {
      name: "Struck",
      short: "What happens when you strike a question?",
      what: "A struck question was faulty and counts for nobody.",
      how: "Maximum, mean, pass mark and grades are worked out again without the question. Whoever would get a worse grade keeps the grade without the strike (§ 5 (3) d AT); the grades table says so in a note.",
      read: "Only both examiners together should strike a question, and only because of a fault in it, not because it was hard. The strike is logged with your name and can be taken back.",
    },
  },
};

export const metric = (key, lang) => (TEXTS[lang] ?? TEXTS.de)[key];
