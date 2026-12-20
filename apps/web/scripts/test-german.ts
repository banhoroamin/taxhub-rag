/** Unit checks for the German tokenizer (lib/german.ts). Run: npm run test:german (also in CI).
 *
 *  Plain node:assert, no test framework: the tokenizer is small and every rule here is a decision
 *  worth reading. The Python port (Phase 2) must pass the same cases.
 */

import assert from "node:assert/strict";
import { betraegeZusammenfassen, falten, paragraphen, tokenisieren } from "../lib/german";

const faelle: [string, () => void][] = [
  ["stopwords with umlauts are dropped after folding", () => {
    for (const wort of ["für", "über", "können", "während", "würde"]) {
      assert.deepEqual(tokenisieren(wort), [], wort);
    }
    assert.deepEqual(tokenisieren("Gebühr für Beratung"), tokenisieren("Gebühr Beratung"));
  }],
  ["amounts: client and statute spellings give the same token", () => {
    const a = tokenisieren("40.000 Euro");
    assert.ok(a.includes("40000"), a.join(" "));
    assert.ok(!a.includes("000"), a.join(" "));
    assert.ok(tokenisieren("25 000 Euro").includes("25000"));
    assert.ok(tokenisieren("25 000 Euro").includes("25000"));
    assert.ok(tokenisieren("100.000 Euro").includes("100000"));
    assert.ok(tokenisieren("1.000.000 Euro").includes("1000000"));
  }],
  ["a number after a reference word is not the start of an amount", () => {
    assert.equal(
      betraegeZusammenfassen(falten("nach Absatz 2 200 000 Euro nicht")),
      "nach absatz 2 200000 euro nicht",
    );
    assert.equal(betraegeZusammenfassen("abs. 3 250 euro"), "abs. 3 250 euro");
    assert.equal(betraegeZusammenfassen("nr. 1 000 euro"), "nr. 1 000 euro");
  }],
  ["dates and short groups stay apart", () => {
    assert.equal(betraegeZusammenfassen("29.6.2026"), "29.6.2026");
    assert.equal(betraegeZusammenfassen("abschnitt 2.2"), "abschnitt 2.2");
    assert.equal(betraegeZusammenfassen("0,25 prozent"), "0,25 prozent");
    assert.equal(betraegeZusammenfassen("20 km"), "20 km");
    assert.equal(betraegeZusammenfassen("§ 13 1234"), "§ 13 1234");
  }],
  ["every way to cite an Absatz gives the same tokens", () => {
    for (const text of [
      "§ 19 Abs. 3 UStG", "§ 19 Absatz 3 UStG", "§ 19 absatz 3 ustg",
      "§ 19 Abs. 3 Satz 1 Nr. 2 UStG", "§ 19 Absatz 3 Satz 1 Nummer 2 UStG",
    ]) {
      assert.deepEqual(
        paragraphen(text), ["para:19", "para:19:ustg", "para:19:3", "para:19:ustg:3"], text,
      );
    }
    assert.deepEqual(paragraphen("§ 19 UStG"), ["para:19", "para:19:ustg"]);
  }],
  ["Absätze are told apart, and a Satz or Nummer is not an Absatz", () => {
    assert.ok(paragraphen("§ 19 Abs. 2a UStG").includes("para:19:2a"));
    assert.ok(!paragraphen("§ 19 Abs. 2a UStG").includes("para:19:2"));
    assert.deepEqual(paragraphen("§ 5 Satz 2 AO"), ["para:5", "para:5:ao"]);
    assert.deepEqual(paragraphen("§ 5 Nr. 2 AO"), ["para:5", "para:5:ao"]);
  }],
  ["a law further away is not part of the reference", () => {
    for (const text of ["§ 19 Absatz 3", "§ 19 Absatz 3 und das UStG", "§ 19 Abs. 3 gilt nach dem UStG"]) {
      assert.deepEqual(paragraphen(text), ["para:19", "para:19:3"], text);
    }
    for (const text of ["§ 19 Absatz UStG", "§ 19 gilt nach dem UStG"]) {
      assert.deepEqual(paragraphen(text), ["para:19"], text);
    }
  }],
  ["the first letter of the next word is not part of a number", () => {
    assert.deepEqual(paragraphen("§ 4 Abs. 2AO"), ["para:4", "para:4:ao", "para:4:2", "para:4:ao:2"]);
    assert.deepEqual(paragraphen("§ 4 Abs. 2und 3"), ["para:4", "para:4:2"]);
    assert.deepEqual(paragraphen("§19UStG"), ["para:19", "para:19:ustg"]);
  }],
  ["a sentence number is a separator, not part of the word", () => {
    // The corpus writes "¹Gesamtumsatz ist ..."; the dejure copies used to say "1Gesamtumsatz",
    // which gave the token "1gesamtumsatz" that no question contains.
    assert.deepEqual(tokenisieren("¹Gesamtumsatz ist"), tokenisieren("Gesamtumsatz ist"));
    assert.deepEqual(tokenisieren("verzichtet. ²Der Verzicht"), tokenisieren("verzichtet. Der Verzicht"));
    assert.ok(tokenisieren("überschritten hat. ²In den 25 000 Euro").includes("25000"));
  }],
];

let fehler = 0;
for (const [name, pruefung] of faelle) {
  try {
    pruefung();
    console.log(`ok    ${name}`);
  } catch (e) {
    fehler++;
    console.log(`FAIL  ${name}\n      ${(e as Error).message}`);
  }
}
console.log(`\n${faelle.length - fehler}/${faelle.length} bestanden.`);
process.exit(fehler ? 1 : 0);
