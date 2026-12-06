#!/usr/bin/env bash
# Re-import the statutes taken from gesetze-im-internet.de into corpus/ (ADR 0008).
#
#   make import-sources        # from the repository root
#
# Only provenance is set here (id, tier, work, citation, URL, version). Aliases are written by
# hand in the corpus file and survive a re-import; so does any other field not given below.
# After a re-import: read the diff against the official page, then `make eval-retrieval`.
#
# The four statutes from dejure.org (AO-149, HGB-257, UStG-13b, UStG-19) are not imported here:
# their text was verified by hand against the official version. Sentence numbers: printed ones
# are kept, the others written by the importer (ADR 0010).
set -euo pipefail
cd "$(dirname "$0")/../.."   # services/rag

BASE=https://www.gesetze-im-internet.de
FETCHED="Text abgerufen am 05.12.2026 von gesetze-im-internet.de"
FETCHED_2="Text abgerufen am 06.12.2026 von gesetze-im-internet.de"
USTG="Umsatzsteuergesetz (UStG)"
USTG_STAND="Gesetz zuletzt geändert durch Art. 5 G v. 29.6.2026 (BGBl. I Nr. 197). $FETCHED"
AO="Abgabenordnung (AO)"
AO_STAND="Gesetz zuletzt geändert durch Art. 6 G v. 22.10.2026 (BGBl. I Nr. 320). $FETCHED"
ESTG="Einkommensteuergesetz (EStG)"
ESTG_STAND="Gesetz zuletzt geändert durch Art. 1 G v. 15.10.2026 (BGBl. I Nr. 307). $FETCHED"
STBERG="Steuerberatungsgesetz (StBerG)"

statute() {  # statute <id> <url path> <work> <citation> <version>
  uv run python -m rag.ingest.importer html "$BASE/$2" \
    --id "$1" --tier gesetz --work "$3" --citation "$4" --version "$5"
  sleep 1  # one request per second: be polite to the publisher
}

statute UStG-14   ustg_1980/__14.html   "$USTG" "§ 14 UStG"   "$USTG_STAND"
statute UStG-14a  ustg_1980/__14a.html  "$USTG" "§ 14a UStG"  "$USTG_STAND"
statute UStG-15   ustg_1980/__15.html   "$USTG" "§ 15 UStG"   "$USTG_STAND"
statute UStG-18   ustg_1980/__18.html   "$USTG" "§ 18 UStG"   "$USTG_STAND"
statute AO-152    ao_1977/__152.html    "$AO"   "§ 152 AO"    "$AO_STAND"
statute AO-233a   ao_1977/__233a.html   "$AO"   "§ 233a AO"   "$AO_STAND"
statute EStG-4    estg/__4.html         "$ESTG" "§ 4 EStG"    "$ESTG_STAND"
statute EStG-6    estg/__6.html         "$ESTG" "§ 6 EStG"    "$ESTG_STAND"
statute EStG-7g   estg/__7g.html        "$ESTG" "§ 7g EStG"   "$ESTG_STAND"

# Added 2026-12-06 (corpus to 30 sources): same versions of UStG, AO and EStG as above.
statute UStG-12   ustg_1980/__12.html   "$USTG" "§ 12 UStG"   "${USTG_STAND/$FETCHED/$FETCHED_2}"
statute UStG-19a  ustg_1980/__19a.html  "$USTG" "§ 19a UStG"  "${USTG_STAND/$FETCHED/$FETCHED_2}"
statute EStG-7    estg/__7.html         "$ESTG" "§ 7 EStG"    "${ESTG_STAND/$FETCHED/$FETCHED_2}"
statute AO-108    ao_1977/__108.html    "$AO"   "§ 108 AO"    "${AO_STAND/$FETCHED/$FETCHED_2}"
statute AO-109    ao_1977/__109.html    "$AO"   "§ 109 AO"    "${AO_STAND/$FETCHED/$FETCHED_2}"
statute AO-147    ao_1977/__147.html    "$AO"   "§ 147 AO"    "${AO_STAND/$FETCHED/$FETCHED_2}"
statute AO-355    ao_1977/__355.html    "$AO"   "§ 355 AO"    "${AO_STAND/$FETCHED/$FETCHED_2}"
statute StBerG-2  stberg/__2.html       "$STBERG" "§ 2 StBerG"  "Gesetz zuletzt geändert durch Art. 1 G v. 29.6.2026 (BGBl. I Nr. 197). $FETCHED_2"
statute StBerG-3  stberg/__3.html       "$STBERG" "§ 3 StBerG"  "Gesetz zuletzt geändert durch Art. 1 G v. 29.6.2026 (BGBl. I Nr. 197). $FETCHED_2"
statute StBerG-57 stberg/__57.html      "$STBERG" "§ 57 StBerG" "Gesetz zuletzt geändert durch Art. 1 G v. 29.6.2026 (BGBl. I Nr. 197). $FETCHED_2"
