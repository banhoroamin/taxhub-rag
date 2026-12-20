/** Minimal German text processing for lexical retrieval.
 *
 *  Deliberately dependency-free and deterministic: a reviewer can read this file
 *  and know exactly why a given chunk was retrieved. No embeddings vendor, no
 *  vector store, nothing that can be flaky during a live demo.
 *
 *  The exported vocabulary is mirrored by hand in the Python service: general German (FALTUNG,
 *  STOPWORTER_LISTE, SUFFIX_STUFEN, FUGEN) in services/rag/rag/lang/de.py, tax words (BAUSTEINE,
 *  GESETZE, GLIEDERUNG, ABSATZWOERTER, BEZUGSWOERTER) in services/rag/domains/steuer/pack.toml. The rules are
 *  in services/rag/rag/retrieval/tokenizer.py. Change one, change the other, then run
 *  `npm run export:parity`: the Python parity test fails if they drift apart.
 */

const maskieren = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const oder = (woerter: string[]) => woerter.map(maskieren).join("|");

// Checked against folded words (see tokenisieren), so the list is folded too: "für" must match
// "fuer", the form it has after falten(). Unfolded, every umlaut stopword counted as content.
export const STOPWORTER_LISTE = [
  "aber","alle","allem","allen","aller","alles","als","also","am","an","ander","andere","anderem",
  "anderen","anderer","anderes","auch","auf","aus","bei","bin","bis","bist","da","damit","dann",
  "der","den","des","dem","die","das","dass","dasselbe","dazu","dein","deine","denn","derselbe",
  "dich","dir","du","dies","diese","diesem","diesen","dieser","dieses","doch","dort","durch","ein",
  "eine","einem","einen","einer","eines","einig","einige","einigem","einigen","er","ihn","ihm","es",
  "etwas","euer","eure","fur","für","gegen","gewesen","hab","habe","haben","hat","hatte","hatten",
  "hier","hin","hinter","ich","mich","mir","ihr","ihre","ihrem","ihren","ihrer","ihres","euch","im",
  "in","indem","ins","ist","jede","jedem","jeden","jeder","jedes","jene","jenem","jenen","jener",
  "jenes","jetzt","kann","kein","keine","keinem","keinen","keiner","keines","konnen","können",
  "konnte","könnte","machen","man","manche","manchem","manchen","mancher","manches","mein","meine",
  "mit","muss","musste","nach","nicht","nichts","noch","nun","nur","ob","oder","ohne","sehr","sein",
  "seine","seinem","seinen","seiner","seines","selbst","sich","sie","sind","so","solche","solchem",
  "solchen","solcher","solches","soll","sollte","sondern","sonst","uber","über","um","und","uns",
  "unse","unsere","unter","viel","vom","von","vor","wahrend","während","war","waren","warst","was",
  "weg","weil","weiter","welche","welchem","welchen","welcher","welches","wenn","werde","werden",
  "wie","wieder","will","wir","wird","wirst","wo","wollen","wollte","wurde","würde","wurden","zu",
  "zum","zur","zwar","zwischen","bzw","ggf","etc","bitte","frage","hallo","guten","tag","danke",
];

export const FALTUNG: [string, string][] = [["ä", "ae"], ["ö", "oe"], ["ü", "ue"], ["ß", "ss"]];

/** Umlaut + eszett folding so "Umsatzsteuererklärung" and "Umsatzsteuererklaerung" match. */
export function falten(s: string): string {
  return FALTUNG.reduce((t, [von, nach]) => t.replaceAll(von, nach), s.toLowerCase());
}

const STOPWORTER = new Set(STOPWORTER_LISTE.map(falten));

/** Applied in order, each step at most once and only to words longer than `laengerAls`. */
export const SUFFIX_STUFEN: { laengerAls: number; endungen: string[] }[] = [
  { laengerAls: 7, endungen: ["ungen", "heiten", "keiten", "schaften"] },
  { laengerAls: 6, endungen: ["ung", "heit", "keit", "nis", "erin", "innen"] },
  { laengerAls: 5, endungen: ["ern", "est", "end", "isch"] },
  { laengerAls: 4, endungen: ["en", "er", "es", "em", "et", "st", "te", "nd", "ie"] },
  { laengerAls: 3, endungen: ["e", "n", "s", "t", "r"] },
];
const STUFEN = SUFFIX_STUFEN.map(({ laengerAls, endungen }) => ({
  laengerAls,
  muster: new RegExp(`(${oder(endungen)})$`),
}));

/** Light German suffix stripper. Not linguistically complete on purpose —
 *  aggressive stemming destroys legal terms of art. */
export function stamm(w: string): string {
  let s = w;
  for (const { laengerAls, muster } of STUFEN) {
    if (s.length > laengerAls) s = s.replace(muster, "");
  }
  return s;
}

/** Domain lexicon used to split German compounds. Tax German stacks nouns
 *  endlessly ("Umsatzsteuervoranmeldungsfrist"); without splitting, lexical
 *  retrieval simply fails on the most important queries. */
export const BAUSTEINE = [
  "umsatzsteuer","einkommensteuer","koerperschaftsteuer","gewerbesteuer","lohnsteuer",
  "vorsteuer","steuer","voranmeldung","anmeldung","erklaerung","bescheid","frist","fristen",
  "verlaengerung","zuschlag","verspaetung","zins","zinsen","abschreibung","absetzung",
  "investition","investitionsabzugsbetrag","betrag","rechnung","rechnungen","angabe","angaben",
  "kleinunternehmer","regelung","grenze","umsatz","gewinn","ermittlung","einnahmen",
  "ueberschuss","bilanz","buchfuehrung","beleg","belege","aufbewahrung",
  "aufbewahrungsfrist","verfahren","dokumentation","gobd","mandant","mandanten","kanzlei",
  "berater","steuerberater","honorar","gebuehr","verguetung","wirtschaftsgut","gueter",
  "geringwertig","anschaffung","herstellung","kosten","betriebsausgabe","betriebsausgaben",
  "bewirtung","geschenk","geschenke","reverse","charge","leistung","leistungen","unternehmer",
  "existenzgruendung","gruendung","anlage","vermoegen","abgabe","abgabefrist","pflicht",
  "meldung","korrektur","berichtigung","haftung","pruefung","betriebspruefung","kasse",
  "onboarding","vollmacht","unterlagen","checkliste","termin","telefon","email",
];

/** Linking morphemes between the parts of a compound ("Aufbewahrung-s-frist"), tried in order. */
export const FUGEN = ["es", "en", "s", "n"];

/** Greedy longest-match compound splitter. Returns [] when nothing is found. */
export function zerlegen(wort: string): string[] {
  if (wort.length < 10) return [];
  const teile: string[] = [];
  let rest = wort;
  let guard = 0;
  while (rest.length > 3 && guard++ < 8) {
    const treffer = BAUSTEINE
      .filter((b) => rest.startsWith(b) && b.length >= 4)
      .sort((a, b) => b.length - a.length)[0];
    if (!treffer) {
      // Try skipping a linking morpheme ("s", "n", "es", "en").
      const sprung = FUGEN.find((l) => rest.startsWith(l));
      if (sprung && teile.length > 0) { rest = rest.slice(sprung.length); continue; }
      break;
    }
    teile.push(treffer);
    rest = rest.slice(treffer.length);
  }
  // Only trust the split if it consumed most of the word.
  const verbraucht = wort.length - rest.length;
  return teile.length >= 2 && verbraucht / wort.length > 0.7 ? teile : [];
}

/** Laws recognised right after a paragraph number. */
export const GESETZE = ["estg", "ustg", "ao", "hgb", "gewstg", "kstg"];
/** With their number, these may stand between a paragraph and its law, in any combination:
 *  "§ 14 Absatz 1 Satz 8 UStG", "§ 26a Abs. 2 Nr. 1 UStG". A stop after the word is optional. */
export const GLIEDERUNG = ["absatz", "abs", "satz", "nummer", "nr"];
/** Those of GLIEDERUNG whose number goes into the token: the corpus is cut into Absätze. */
export const ABSATZWOERTER = ["absatz", "abs"];

/** "19", "13b". A letter counts only if no other follows: "Abs. 2AO" is Absatz 2 of the AO. */
const NUMMER = String.raw`\d+(?:[a-z](?![a-z]))?`;
const VERWEIS = new RegExp(
  String.raw`§+\s*(${NUMMER})\s*((?:(?:${oder(GLIEDERUNG)})\.?\s*${NUMMER}\s*)*)(${oder(GESETZE)})?`,
  "gi",
);
const ABSATZ = new RegExp(String.raw`(?:${oder(ABSATZWOERTER)})\.?\s*(${NUMMER})`, "i");

/** Paragraph references ("§ 19 UStG", "para 19 ustg") become atomic tokens so an
 *  exact citation lookup always outranks a fuzzy topical match.
 *
 *  "§ 19 Abs. 3 UStG" gives four, from vague to exact: para:19, para:19:ustg, para:19:3 and
 *  para:19:ustg:3. The third is for a reference that leaves its law out, as statutes do when they
 *  cite themselves ("§ 15 Absatz 4a"). */
export function paragraphen(text: string): string[] {
  const out: string[] = [];
  for (const [, nr, gliederung, gesetz] of text.matchAll(VERWEIS)) {
    const ziele = [`para:${nr.toLowerCase()}`];
    if (gesetz) ziele.push(`${ziele[0]}:${gesetz.toLowerCase()}`);
    out.push(...ziele);
    const absatz = ABSATZ.exec(gliederung)?.[1].toLowerCase();
    if (absatz) out.push(...ziele.map((ziel) => `${ziel}:${absatz}`));
  }
  return out;
}

/** A number right after one of these words is a reference, not the start of an amount. */
export const BEZUGSWOERTER = ["absatz", "abs.", "satz", "nummer", "nr.", "buchstabe"];

/** Amounts written with thousands separators become one number: "40.000" (how clients type
 *  it) and "25 000" (how statutes print it) both give "40000" / "25000", like the alias
 *  "25000 Euro Grenze". Split, they gave "40" and "000", and "000" matched every amount over a
 *  thousand in the corpus.
 *
 *  A group is joined only if it has exactly three digits. A number right after a reference word
 *  is a reference, not the start of an amount: "Absatz 2 200 000 Euro" (§ 7g EStG) is Absatz 2
 *  and 200 000 Euro, not 2 200 000. Dates ("29.6.2026") have no three-digit group. */
const BETRAG = new RegExp(
  String.raw`(?<!(?:${oder(BEZUGSWOERTER)})\s)(?<!\d)(\d{1,3})((?:[.\u00a0\u202f ]\d{3}(?!\d))+)`,
  "g",
);

export function betraegeZusammenfassen(text: string): string {
  return text.replace(BETRAG, (_, kopf: string, gruppen: string) => kopf + gruppen.replace(/\D/g, ""));
}

export function tokenisieren(text: string): string[] {
  const tokens: string[] = [...paragraphen(text)];
  const roh = betraegeZusammenfassen(falten(text))
    .replace(/§/g, " ")
    .split(/[^a-z0-9]+/)
    .filter(Boolean);

  for (const w of roh) {
    if (w.length < 2 || STOPWORTER.has(w)) continue;
    if (/^\d+$/.test(w)) { tokens.push(w); continue; }
    tokens.push(stamm(w));
    for (const teil of zerlegen(w)) tokens.push(stamm(teil));
  }
  return tokens;
}
