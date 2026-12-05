/** Minimal German text processing for lexical retrieval.
 *
 *  Deliberately dependency-free and deterministic: a reviewer can read this file
 *  and know exactly why a given chunk was retrieved. No embeddings vendor, no
 *  vector store, nothing that can be flaky during a live demo.
 */

// Checked against folded words (see tokenisieren), so the list is folded too: "für" must match
// "fuer", the form it has after falten(). Unfolded, every umlaut stopword counted as content.
const STOPWORTER_LISTE = [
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

/** Umlaut + eszett folding so "Umsatzsteuererklärung" and "Umsatzsteuererklaerung" match. */
export function falten(s: string): string {
  return s
    .toLowerCase()
    .replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss");
}

const STOPWORTER = new Set(STOPWORTER_LISTE.map(falten));

/** Light German suffix stripper. Not linguistically complete on purpose —
 *  aggressive stemming destroys legal terms of art. */
export function stamm(w: string): string {
  let s = w;
  if (s.length > 7) s = s.replace(/(ungen|heiten|keiten|schaften)$/,"");
  if (s.length > 6) s = s.replace(/(ung|heit|keit|nis|erin|innen)$/,"");
  if (s.length > 5) s = s.replace(/(ern|est|end|isch)$/,"");
  if (s.length > 4) s = s.replace(/(en|er|es|em|et|st|te|nd|ie)$/,"");
  if (s.length > 3) s = s.replace(/(e|n|s|t|r)$/,"");
  return s;
}

/** Domain lexicon used to split German compounds. Tax German stacks nouns
 *  endlessly ("Umsatzsteuervoranmeldungsfrist"); without splitting, lexical
 *  retrieval simply fails on the most important queries. */
const BAUSTEINE = [
  "umsatzsteuer","einkommensteuer","koerperschaftsteuer","gewerbesteuer","lohnsteuer",
  "vorsteuer","steuer","voranmeldung","anmeldung","erklaerung","bescheid","frist","fristen",
  "verlaengerung","zuschlag","verspaetung","zins","zinsen","abschreibung","absetzung",
  "investition","investitionsabzugsbetrag","betrag","rechnung","rechnungen","angabe","angaben",
  "kleinunternehmer","regelung","grenze","umsatz","gewinn","ermittlung","einnahmen",
  "ueberschuss","rechnung","bilanz","buchfuehrung","beleg","belege","aufbewahrung",
  "aufbewahrungsfrist","verfahren","dokumentation","gobd","mandant","mandanten","kanzlei",
  "berater","steuerberater","honorar","gebuehr","verguetung","wirtschaftsgut","gueter",
  "geringwertig","anschaffung","herstellung","kosten","betriebsausgabe","betriebsausgaben",
  "bewirtung","geschenk","geschenke","reverse","charge","leistung","leistungen","unternehmer",
  "existenzgruendung","gruendung","anlage","vermoegen","abgabe","abgabefrist","pflicht",
  "meldung","korrektur","berichtigung","haftung","pruefung","betriebspruefung","kasse",
  "onboarding","vollmacht","unterlagen","checkliste","termin","telefon","email",
];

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
      const sprung = ["es","en","s","n"].find((l) => rest.startsWith(l));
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

/** Paragraph references ("§ 19 UStG", "para 19 ustg") become atomic tokens so an
 *  exact citation lookup always outranks a fuzzy topical match. */
export function paragraphen(text: string): string[] {
  const out: string[] = [];
  const re = /§+\s*(\d+[a-z]?)\s*(?:abs\.?\s*(\d+))?\s*(estg|ustg|ao|hgb|gewstg|kstg)?/gi;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    const [, nr, , gesetz] = m;
    out.push(`para:${nr.toLowerCase()}`);
    if (gesetz) out.push(`para:${nr.toLowerCase()}:${gesetz.toLowerCase()}`);
  }
  return out;
}

/** Amounts written with thousands separators become one number: "40.000" (how clients type
 *  it) and "25 000" (how statutes print it) both give "40000" / "25000", like the alias
 *  "25000 Euro Grenze". Split, they gave "40" and "000", and "000" matched every amount over a
 *  thousand in the corpus.
 *
 *  A group is joined only if it has exactly three digits. A number right after a reference word
 *  is a reference, not the start of an amount: "Absatz 2 200 000 Euro" (§ 7g EStG) is Absatz 2
 *  and 200 000 Euro, not 2 200 000. Dates ("29.6.2026") have no three-digit group. */
const BETRAG = /(?<!(?:absatz|abs\.|satz|nummer|nr\.|buchstabe)\s)(?<!\d)(\d{1,3})((?:[.\u00a0\u202f ]\d{3}(?!\d))+)/g;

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
