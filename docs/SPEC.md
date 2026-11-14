# PartAsk 0.1 — Part request and feasibility response

**Status:** working draft, 13.11.2026. Format version `0.1`. Earlier working name: Teilbrief.
Licence of this text, the schemas and the conformance corpus: CC BY 4.0 (`LICENSES/CC-BY-4.0.txt`).
<!-- SPDX-FileCopyrightText: 2026 irot -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

Annex B is generated from the reference implementation (`python -m partask.spec_bauen`); where prose and
Annex B disagree, Annex B describes what the reference implementation does and the prose is to be fixed.

The key words MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are to be read as in RFC 2119 / RFC 8174.

## 1. Scope

PartAsk defines two documents. A **Request** describes one physical part that someone wants made: geometry,
drawing, material, tolerances and geometric characteristics, treatments, quantities, delivery window,
certificates and the inspection plan. A **Response** is a shop's answer to one Request: feasible, feasible with changes,
needs clarification, or not feasible — as a whole, per requirement and per feature, with a reason code from a
closed list.

Out of scope, on purpose:

- **Commerce.** No price, quotation, currency, payment, discount, purchase order or invoice. A Request is not
  an order and a Response is not an offer. Keys of this kind are refused (rule RQ070/RS070), also inside
  `extensions`. Free text that mentions a price (for example in `note`) is allowed and not interpreted.
- **Shop profile.** No machines, capacity, free slots or availability of the shop. Keys of this kind are
  refused (RQ071/RS071). Capability description belongs to other work (for example IDTA 02020).
- Signatures, notarisation and transport. A Request travels as a file by any channel (e-mail, upload,
  connector, MCP tool call).

## 2. Conventions

- Documents are JSON (RFC 8259) restricted to I-JSON (RFC 7493): UTF-8, no duplicate keys, no `NaN` or
  `Infinity`, integers within ±(2^53 − 1). A reader MUST refuse other input. A reader MAY refuse nesting
  deeper than the limit of Annex B.7; the reference implementation does.
- **Decimals are strings** (`"-0.021"`, never `-0.021`), so that no reader rounds through binary floating
  point. Pattern: optional `-`, no leading zeros, `.` as decimal separator, no exponent.
- Dates are `YYYY-MM-DD`; `issued` is a date-time with offset (RFC 3339). A value that has the right shape but
  is not a real date or time (`2026-02-30`, hour 25) is an error (RQ060 for a Request, RS030 for a Response),
  also in `issued`.
- Lengths are in the unit given (`mm` by default, `in` allowed); angles in `deg`; roughness in `µm`.
- Identifiers (`id` of features, treatments and attachments in a Request, RQ020; of questions in a Response,
  RS028) are unique within the document and match `[A-Za-z0-9_.-]{1,40}`. Documents themselves carry a `urn:uuid:` identifier.
- Every document is JSON-LD: `@context` is `https://irot.com/partask/v0.1/context.jsonld` (provisional
  identifier, nothing is served there yet) and every key maps into the vocabulary `pa:`.

## 3. Documents

### 3.1 Request

Required: `@context`, `@type` = `Request`, `specVersion` = `0.1`, `id`, `issued`, `status`, `part`
(with `designation`).

`status` is `draft` or `issued`:

- `draft` — being prepared, typically produced by a converter from a drawing. Values may be unconfirmed.
  The validator only notes how many values are still open (RQ090).
- `issued` — the requester stands behind every value. An issued Request MUST name a material (RQ051) and a
  quantity (RQ082) and SHOULD name a delivery window (RQ083). It SHOULD NOT contain unconfirmed values
  (§ 6, RQ091).

**Features** (`features[]`) carry `id`, `kind` and, depending on `kind`:

| kind | required | meaning |
|---|---|---|
| `dimension` | `nominal`; `upper` and `lower` only together | size with deviations, e.g. Ø20 +0.021/0 |
| `thread` | `designation` | e.g. `M6-6H`, optional `length` |
| `geometric` | `characteristic`, `tolerance` | GD&T frame, optional `datums`, `modifiers` |
| `roughness` | `parameter` (`Ra`, `Rz` …), `max` | optional `min` |
| `other` | `description` | anything else (chamfer, edge break …) |

Deviations are written out. A tolerance class alone (`fitClass` = `H7` without `upper`/`lower`) is allowed,
but the format does not resolve classes into deviations and the validator warns (RQ012). A dimension
without deviations needs a `generalTolerance` (RQ011). `upper` MUST NOT be below `lower` (RQ010).

**Material** gives a designation and a standard. For EN 10027-2 the designation MUST be a material number
`1.nnnn` (RQ050); generic words such as "steel" or "aluminium" are warned (RQ053).

**Attachments** (`attachments[]`) list every file the document refers to, each with `role`, a relative
`path`, `sha256` and, if known, `size`. `part.geometry.attachment`, `part.drawing.attachment` and
`inspectionPlan.qif.attachment` refer to an attachment `id` (RQ021). Geometry SHOULD be STEP AP242
(RQ041 warns for AP203/AP214); the STEP length unit MUST agree with `part.geometry.unit` (RQ042). An inspection
plan MAY be a QIF 3 file, a list of items referring to features, or both.

### 3.2 Response

Required: `@context`, `@type` = `Response`, `specVersion`, `id`, `issued`, `inResponseTo` (`id` and
`sha256` of the Request, § 5), `responder`, `verdict`, `nonBinding` = `true`.

A Response is always non-binding information about feasibility. It is not an offer.

## 4. Packaging

A Request or a Response exists in two equivalent forms:

- **Folder form:** the JSON document (any name, conventionally `<name>.request.json`) with its attachments
  beside it, at their `path`.
- **Container:** a ZIP file, extension `.partask`, holding `request.json` or `response.json` at the root and
  the attachments at their `path`.

A reader MUST refuse attachment paths that are absolute, contain `..`, `.`, empty segments, a backslash, a
colon or NUL (RQ033, and in a container the whole package). A reader MUST NOT follow a path out of the
folder. A reader SHOULD enforce the size limits of Annex B.7 before unpacking. A missing attachment is a
warning (RQ030); a present attachment whose SHA-256 or size differs is an error (RQ031, RQ032).

No media type is registered. Until one is, use `application/json` for the document and `application/zip` for
the container.

## 5. Fingerprint

The fingerprint of a document is the SHA-256 (lowercase hex) of its canonical form according to
**RFC 8785 (JSON Canonicalization Scheme)**: members sorted by the UTF-16 code units of their names, no
whitespace, numbers serialised as ECMAScript `Number.prototype.toString`, strings with the minimal JSON
escapes, UTF-8. Any JCS library gives the same value. Attachments are covered through their `sha256` inside
the document.

`Response.inResponseTo.sha256` MUST be the fingerprint of the Request answered. A responder therefore answers
one exact version; any change to the Request makes the answer refer to an older version (RS010).

## 6. Source and confidence

Every value group that may come from automatic reading (`part`, `material`, `generalTolerance`, each feature,
each treatment) MAY carry `source`: `kind` (`pmi`, `drawing`, `step`, `manual`, `agent`, `import`), and
optionally `page`, `bbox` (in PDF points), `confidence` (0–1) and the `text` read.

A value counts as **unconfirmed** when its source is not `manual` and its confidence is below 0.9; a source
`agent` without confidence counts as confidence 0. Other sources without confidence (for example `pmi` read
from the model) count as confirmed. To confirm a value, set its source to `manual` or its confidence to 1.
A converter MUST emit `draft`; a human or a process the requester trusts confirms the values and sets
`issued`.

## 7. Verdicts

The four verdicts are ordered from mildest to strictest: `feasible` < `feasible_with_changes` <
`needs_clarification` < `not_feasible`.

- The overall `verdict` MUST NOT be milder than any item verdict (RS020). It SHOULD equal the strictest item
  verdict; a stricter overall verdict needs a `note` (RS021).
- `feasible_with_changes` overall needs at least one item with that verdict (RS022); an item with that verdict
  needs a `reason` (RS024) and SHOULD carry a `proposedChange` (RS025). A proposed change of a dimension gives
  new `upper`/`lower` (RS026: not inverted).
- `needs_clarification`, overall or in any item, needs at least one entry in `questions` (RS023).
- `not_feasible` in an item needs a `reason` (RS024).
- `perFeature[].feature` MUST name a feature of the Request (RS012), each at most once (RS027);
  `perRequirement[].requirement` SHOULD name a section the Request contains (RS014), and `ref` an existing
  treatment `id`, certificate `kind` or quantity position `1…n` (RS013).

## 8. Extensions

`extensions` is a free object for data outside the format (for example an ERP key). Readers MUST ignore what
they do not understand. The bans of § 1 apply inside `extensions` too. Data that several parties need belongs in
a later format version, not in `extensions`.

## 9. Conformance

- A **conforming document** passes the JSON Schema of its type (Annex B.1, files in `partask/schema/`) and has
  no finding of level ERROR under the rules of Annex B.5/B.6.
- A **conforming reader** refuses input that breaks § 2 or § 4 and computes the fingerprint of § 5.
- A **conforming validator** reports the rule codes of Annex B with the same level. Wording MAY differ.
  The reference implementation names the levels `ERROR`, `WARNING` and `NOTICE` in its machine-readable
  output (`level`), as in Annex B.

The folder `konformitaet/` holds documents with the codes a validator must report for each; any
implementation can run against it.

## 10. Relation to neighbouring standards

| Standard | Relation |
|---|---|
| ISO 10303-242 (STEP AP242) | geometry and, where present, semantic PMI, as an attachment; a converter MAY take features from semantic PMI (source `pmi`) |
| ISO 23952 (QIF 3) | inspection plan and results, as an attachment |
| Catena-X CX-0129 (Request for Quotation) | mapped both ways by the reference implementation; commercial and supplier fields are left out |
| IDTA Asset Administration Shell | a Request can be shown as a submodel (draft mapping) |
| EN 10027-1/-2, EN 10204 | material designation; inspection documents (`certificates`) |
| UN/ECE Recommendation 20 | quantity unit codes (`C62` = piece) |

<!-- ERZEUGT: ANFANG (python -m partask.spec_bauen) -->

## Annex B — Reference (generated from the reference implementation, format 0.1)

### B.1 Request fields

| Field | Type | Required | Label (en) |
|---|---|---|---|
| `@context` | context IRI, array or object | yes |  |
| `@type` | constant `Request` | yes |  |
| `specVersion` | constant `0.1` | yes | Format version |
| `id` | `urn:uuid:` + lowercase UUID | yes | ID |
| `issued` | date-time with offset (RFC 3339) | yes | Issued |
| `status` | one of `draft`, `issued` | yes | Status |
| `language` | language tag `ll` or `ll-CC` |  | Language |
| `responseBy` | date `YYYY-MM-DD` |  | Response requested by |
| `requester` | organization object (§ B.2) |  | Requester |
| `part` | object | yes | Part |
| `part.designation` | text, 1–200 characters | yes | Designation |
| `part.partNumber` | text, 1–200 characters |  | Part number |
| `part.drawing` | object |  | Drawing |
| `part.drawing.number` | text, 1–200 characters |  | Number |
| `part.drawing.revision` | text, 1–200 characters |  | Revision |
| `part.drawing.attachment` | id `[A-Za-z0-9_.-]{1,40}` |  | Attachment |
| `part.geometry` | object |  | Geometry |
| `part.geometry.attachment` | id `[A-Za-z0-9_.-]{1,40}` | yes | Attachment |
| `part.geometry.unit` | one of `mm`, `in` |  | Unit |
| `part.geometry.boundingBox` | object |  | Bounding box |
| `part.geometry.boundingBox.x` | positive decimal string | yes | x |
| `part.geometry.boundingBox.y` | positive decimal string | yes | y |
| `part.geometry.boundingBox.z` | positive decimal string | yes | z |
| `part.geometry.approximate` | boolean |  | approximate |
| `part.source` | source object (§ B.2) |  | Source |
| `material` | object |  | Material |
| `material.standard` | text, 1–200 characters |  | Standard |
| `material.designation` | text, 1–200 characters | yes | Designation |
| `material.condition` | text, 1–200 characters |  | Condition |
| `material.form` | text, 1–200 characters |  | Stock form |
| `material.alternativesAllowed` | boolean |  | Alternatives allowed |
| `material.note` | text, 1–2000 characters |  | Note |
| `material.source` | source object (§ B.2) |  | Source |
| `generalTolerance` | object |  | General tolerance |
| `generalTolerance.standard` | text, 1–200 characters | yes | Standard |
| `generalTolerance.designation` | text, 1–200 characters |  | Designation |
| `generalTolerance.source` | source object (§ B.2) |  | Source |
| `features` | list of objects |  | Features |
| `features[].id` | id `[A-Za-z0-9_.-]{1,40}` | yes | ID |
| `features[].kind` | one of `dimension`, `thread`, `geometric`, `roughness`, `other` | yes | Kind |
| `features[].critical` | boolean |  | critical |
| `features[].balloon` | text, 1–200 characters |  | Balloon |
| `features[].note` | text, 1–2000 characters |  | Note |
| `features[].source` | source object (§ B.2) |  | Source |
| `features[].nominal` | decimal string |  | Nominal |
| `features[].unit` | one of `mm`, `in`, `deg`, `µm` |  | Unit |
| `features[].upper` | decimal string |  | Upper deviation |
| `features[].lower` | decimal string |  | Lower deviation |
| `features[].fitClass` | text matching `^[A-Za-z]{1,2}[0-9]{1,2}$` |  | Tolerance class |
| `features[].diameter` | boolean |  | Diameter |
| `features[].designation` | text, 1–200 characters |  | Designation |
| `features[].length` | positive decimal string |  | Length |
| `features[].characteristic` | GD&T characteristic (§ B.4) |  | Characteristic |
| `features[].tolerance` | positive decimal string |  | Tolerance |
| `features[].datums` | list of text matching `^[A-Z]{1,2}$` |  | Datums |
| `features[].modifiers` | list of text, 0–20 characters |  | Modifiers |
| `features[].parameter` | text matching `^R[a-z]{1,3}$` |  | Parameter |
| `features[].max` | positive decimal string |  | Maximum |
| `features[].min` | decimal string |  | Minimum |
| `features[].description` | text, 1–2000 characters |  | Description |
| `treatments` | list of objects |  | Treatments |
| `treatments[].id` | id `[A-Za-z0-9_.-]{1,40}` | yes | ID |
| `treatments[].kind` | one of `heat`, `coating`, `surface`, `cleaning`, `other` | yes | Kind |
| `treatments[].designation` | text, 1–200 characters | yes | Designation |
| `treatments[].standard` | text, 1–200 characters |  | Standard |
| `treatments[].parameters` | list of objects |  | Parameters |
| `treatments[].parameters[].name` | text, 1–200 characters | yes | Name |
| `treatments[].parameters[].min` | decimal string |  | Minimum |
| `treatments[].parameters[].max` | decimal string |  | Maximum |
| `treatments[].parameters[].unit` | text, 1–200 characters |  | Unit |
| `treatments[].order` | integer ≥ 1 |  | Order |
| `treatments[].note` | text, 1–2000 characters |  | Note |
| `treatments[].source` | source object (§ B.2) |  | Source |
| `quantities` | list of objects (≥ 1 items) |  | Quantities |
| `quantities[].quantity` | positive decimal string | yes | Quantity |
| `quantities[].unit` | text matching `^[A-Z0-9]{2,3}$` |  | Unit |
| `quantities[].lots` | integer ≥ 1 |  | Lots |
| `quantities[].callOff` | boolean |  | Call-off |
| `quantities[].note` | text, 1–2000 characters |  | Note |
| `delivery` | object |  | Delivery |
| `delivery.firstDate` | date `YYYY-MM-DD` |  | First delivery |
| `delivery.lastDate` | date `YYYY-MM-DD` |  | Last delivery |
| `delivery.note` | text, 1–2000 characters |  | Note |
| `certificates` | list of objects |  | Certificates |
| `certificates[].kind` | certificate kind (§ B.4) | yes | Kind |
| `certificates[].scope` | one of `material`, `part`, `treatment` |  | Scope |
| `certificates[].standard` | text, 1–200 characters |  | Standard |
| `certificates[].level` | integer ≥ 0, ≤ 5 |  | Level |
| `certificates[].note` | text, 1–2000 characters |  | Note |
| `inspectionPlan` | object |  | Inspection plan |
| `inspectionPlan.qif` | object |  | QIF |
| `inspectionPlan.qif.attachment` | id `[A-Za-z0-9_.-]{1,40}` | yes | Attachment |
| `inspectionPlan.items` | list of objects |  | Items |
| `inspectionPlan.items[].feature` | id `[A-Za-z0-9_.-]{1,40}` | yes | Feature |
| `inspectionPlan.items[].method` | text, 1–200 characters |  | Method |
| `inspectionPlan.items[].instrumentClass` | text, 1–200 characters |  | Instrument |
| `inspectionPlan.items[].sampling` | text, 1–200 characters |  | Sampling |
| `inspectionPlan.items[].frequency` | text, 1–200 characters |  | Frequency |
| `inspectionPlan.items[].note` | text, 1–2000 characters |  | Note |
| `inspectionPlan.resultsFormat` | one of `QIF`, `PDF`, `CSV`, `other` |  | Results format |
| `packaging` | object |  | Packaging |
| `packaging.description` | text, 1–2000 characters | yes | Description |
| `marking` | object |  | Marking |
| `marking.description` | text, 1–2000 characters | yes | Description |
| `attachments` | list of objects |  | Attachments |
| `attachments[].id` | id `[A-Za-z0-9_.-]{1,40}` | yes | ID |
| `attachments[].role` | one of `geometry`, `drawing`, `inspectionPlan`, `specification`, `other` | yes | Role |
| `attachments[].path` | text, 1–200 characters | yes | Path |
| `attachments[].mediaType` | text, 1–200 characters |  | Media type |
| `attachments[].sha256` | SHA-256, 64 lowercase hex | yes | SHA-256 |
| `attachments[].size` | integer ≥ 0 |  | Size |
| `attachments[].note` | text, 1–2000 characters |  | Note |
| `extensions` | object (free, see § 8) |  | Extensions |

### B.1a Response fields

| Field | Type | Required | Label (en) |
|---|---|---|---|
| `@context` | context IRI, array or object | yes |  |
| `@type` | constant `Response` | yes |  |
| `specVersion` | constant `0.1` | yes | Format version |
| `id` | `urn:uuid:` + lowercase UUID | yes | ID |
| `issued` | date-time with offset (RFC 3339) | yes | Issued |
| `language` | language tag `ll` or `ll-CC` |  | Language |
| `inResponseTo` | object | yes | In response to |
| `inResponseTo.id` | `urn:uuid:` + lowercase UUID | yes | ID |
| `inResponseTo.sha256` | SHA-256, 64 lowercase hex | yes | SHA-256 |
| `responder` | organization object (§ B.2) | yes | Responder |
| `verdict` | one of `feasible`, `feasible_with_changes`, `not_feasible`, `needs_clarification` | yes | Verdict |
| `perRequirement` | list of objects |  | Per requirement |
| `perRequirement[].requirement` | requirement (§ B.4) | yes | Requirement |
| `perRequirement[].ref` | text, 1–200 characters |  | Ref. |
| `perRequirement[].verdict` | one of `feasible`, `feasible_with_changes`, `not_feasible`, `needs_clarification` | yes | Verdict |
| `perRequirement[].reason` | reason code (§ B.3) |  | Reason |
| `perRequirement[].proposedChange` | text, 1–2000 characters |  | Proposed change |
| `perRequirement[].note` | text, 1–2000 characters |  | Note |
| `perFeature` | list of objects |  | Per feature |
| `perFeature[].feature` | id `[A-Za-z0-9_.-]{1,40}` | yes | Feature |
| `perFeature[].verdict` | one of `feasible`, `feasible_with_changes`, `not_feasible`, `needs_clarification` | yes | Verdict |
| `perFeature[].reason` | reason code (§ B.3) |  | Reason |
| `perFeature[].proposedChange` | object |  | Proposed change |
| `perFeature[].proposedChange.upper` | decimal string |  | Upper deviation |
| `perFeature[].proposedChange.lower` | decimal string |  | Lower deviation |
| `perFeature[].proposedChange.text` | text, 1–2000 characters |  | Text |
| `perFeature[].note` | text, 1–2000 characters |  | Note |
| `questions` | list of objects |  | Questions |
| `questions[].id` | id `[A-Za-z0-9_.-]{1,40}` | yes | ID |
| `questions[].text` | text, 1–2000 characters | yes | Text |
| `questions[].feature` | id `[A-Za-z0-9_.-]{1,40}` |  | Feature |
| `questions[].requirement` | requirement (§ B.4) |  | Requirement |
| `validUntil` | date `YYYY-MM-DD` |  | Valid until |
| `nonBinding` | constant `true` | yes | non-binding |
| `note` | text, 1–2000 characters |  | Note |
| `extensions` | object (free, see § 8) |  | Extensions |

### B.2 Shared objects

**source**

| Field | Type | Required | Label (en) |
|---|---|---|---|
| `kind` | one of `pmi`, `drawing`, `step`, `manual`, `agent`, `import` | yes | Kind |
| `page` | integer ≥ 1 |  | Page |
| `bbox` | list of number (≥ 4, ≤ 4 items) |  | Region |
| `confidence` | number ≥ 0, ≤ 1 |  | Confidence |
| `text` | text, 0–500 characters |  | Text |

**organization**

| Field | Type | Required | Label (en) |
|---|---|---|---|
| `organization` | text, 1–200 characters | yes | Organization |
| `email` | e-mail address |  | Email |
| `country` | country `CC` (ISO 3166-1 alpha-2) |  | Country |
| `reference` | text, 1–200 characters |  | Reference |

### B.3 Reason codes

| Code | Meaning (en) | Bedeutung (de) |
|---|---|---|
| `TOLERANCE_NOT_ACHIEVABLE` | tolerance cannot be held reliably with the available process | Toleranz mit dem verfügbaren Verfahren nicht sicher erreichbar |
| `SURFACE_NOT_ACHIEVABLE` | required surface finish (roughness) cannot be achieved | geforderte Oberfläche (Rauheit) nicht erreichbar |
| `GEOMETRY_NOT_MANUFACTURABLE` | shape cannot be made as drawn (access, undercut, wall thickness …) | Form so nicht fertigbar (Zugänglichkeit, Hinterschnitt, Wandstärke …) |
| `SIZE_OUT_OF_RANGE` | part too large or too small for the shop | Teil zu groß oder zu klein für die Werkstatt |
| `MATERIAL_NOT_AVAILABLE` | material cannot be sourced or machined | Werkstoff nicht beschaffbar oder nicht bearbeitbar |
| `MATERIAL_ALTERNATIVE_PROPOSED` | an alternative material is proposed | anderer Werkstoff vorgeschlagen |
| `TREATMENT_NOT_OFFERED` | treatment is not offered | Behandlung wird nicht angeboten |
| `CERTIFICATE_NOT_OFFERED` | certificate or evidence is not issued | Zeugnis oder Nachweis wird nicht ausgestellt |
| `INSPECTION_METHOD_NOT_AVAILABLE` | requested inspection not possible (instrument, method) | verlangte Prüfung nicht möglich (Prüfmittel, Verfahren) |
| `QUANTITY_BELOW_MINIMUM` | quantity below the smallest sensible lot | Menge unter der kleinsten sinnvollen Losgröße |
| `QUANTITY_ABOVE_MAXIMUM` | quantity above what the shop can deliver | Menge über dem, was die Werkstatt liefern kann |
| `DATE_NOT_ACHIEVABLE` | delivery date cannot be met | Termin nicht haltbar |
| `DRAWING_INCONSISTENT` | drawing, model or data contradict each other | Zeichnung, Modell oder Angaben widersprechen sich |
| `INFORMATION_MISSING` | information is missing; no statement is possible without it | Angabe fehlt, ohne sie ist keine Aussage möglich |
| `CLARIFICATION_NEEDED` | information is ambiguous; a question is needed | Angabe ist mehrdeutig, Rückfrage nötig |
| `OTHER` | other reason, explained in the note | anderer Grund, im Hinweis erklärt |

### B.4 Value lists

- Verdicts, from mildest to strictest: `feasible` < `feasible_with_changes` < `needs_clarification` < `not_feasible`
- GD&T characteristics: `straightness`, `flatness`, `roundness`, `cylindricity`, `lineProfile`, `surfaceProfile`, `parallelism`, `perpendicularity`, `angularity`, `position`, `concentricity`, `coaxiality`, `symmetry`, `circularRunout`, `totalRunout`
- Certificate kinds: `EN10204-2.1`, `EN10204-2.2`, `EN10204-3.1`, `EN10204-3.2`, `RoHS`, `REACH`, `conflictMinerals`, `origin`, `EMPB`, `PPAP`, `other`
- Requirements (Response `perRequirement.requirement`): `geometry`, `drawing`, `material`, `generalTolerance`, `treatment`, `certificate`, `inspectionPlan`, `quantity`, `delivery`, `packaging`, `marking`
- Common UN/ECE Rec. 20 quantity units (others give RQ092): `C62`, `GRM`, `H87`, `KGM`, `LTR`, `MIL`, `MMT`, `MTK`, `MTR`, `PR`, `SET`, `TNE`

### B.5 Rules of the Request

| Code | Level | Meaning (en) |
|---|---|---|
| RQ001 | ERROR | Schema: … |
| RQ002 | ERROR | unknown document type … |
| RQ010 | ERROR | upper deviation … is below the lower one |
| RQ011 | WARNING | dimension without tolerance and without general tolerance |
| RQ012 | WARNING | tolerance class … only: the format does not resolve classes, give deviations |
| RQ013 | ERROR | minimum above maximum (…) |
| RQ020 | ERROR | duplicate id … |
| RQ021 | ERROR | attachment … not listed |
| RQ022 | ERROR | inspection item refers to unknown feature … |
| RQ023 | WARNING | attachment … has an unexpected role |
| RQ030 | WARNING | attachment … not present – checksum not verified |
| RQ031 | ERROR | checksum of … does not match |
| RQ032 | ERROR | size of … does not match |
| RQ033 | ERROR | unsafe path … |
| RQ040 | ERROR | STEP file not readable: … |
| RQ041 | WARNING | STEP is …, not AP242: no semantic PMI expected |
| RQ042 | ERROR | unit contradicts the STEP file (…) |
| RQ045 | ERROR | QIF file not readable: … |
| RQ046 | WARNING | QIF version …: QIF 3 expected |
| RQ050 | ERROR | material number … does not match EN 10027-2 (1.nnnn) |
| RQ051 | ERROR | issued request without material |
| RQ052 | WARNING | material without standard |
| RQ053 | WARNING | … is not a standardised material |
| RQ060 | ERROR | not a valid date: … |
| RQ061 | ERROR | date lies before issue: … |
| RQ062 | ERROR | last delivery before the first |
| RQ070 | ERROR | key … is commercial (price, payment, order) and not part of the format |
| RQ071 | ERROR | key … describes the shop (machines, capacity), not the request |
| RQ080 | WARNING | … requested but no inspection plan |
| RQ081 | WARNING | critical feature … without inspection item |
| RQ082 | ERROR | issued request without quantity |
| RQ083 | WARNING | issued request without delivery date |
| RQ090 | NOTICE | draft: … values not yet confirmed |
| RQ091 | WARNING | unconfirmed suggestion (confidence …) in an issued request |
| RQ092 | NOTICE | unit … is not a common UN/ECE Rec. 20 code |

### B.6 Rules of the Response

| Code | Level | Meaning (en) |
|---|---|---|
| RS001 | ERROR | Schema: … |
| RS010 | ERROR | response does not match this request (…) |
| RS011 | NOTICE | reference to the request not checked (request not given) |
| RS012 | ERROR | unknown feature … |
| RS013 | ERROR | reference … not in the request |
| RS014 | WARNING | requirement … not in the request |
| RS015 | WARNING | the request given does not match the schema – reference not checked |
| RS020 | ERROR | overall verdict … is milder than an item verdict |
| RS021 | WARNING | overall verdict … stricter than every item – without note |
| RS022 | ERROR | 'feasible_with_changes' without any item with a change |
| RS023 | ERROR | 'needs_clarification' without a question |
| RS024 | ERROR | verdict … without reason code |
| RS025 | WARNING | change without proposal |
| RS026 | ERROR | proposed upper deviation below lower |
| RS027 | ERROR | feature … answered twice |
| RS028 | ERROR | duplicate question id … |
| RS030 | ERROR | not a valid date: … |
| RS031 | ERROR | 'validUntil' lies before issue |
| RS032 | WARNING | response older than the request |
| RS070 | ERROR | key … is commercial (price, payment, order) and not part of the format |
| RS071 | ERROR | key … describes the shop (machines, capacity), not the request |

### B.7 Limits and thresholds

- Confirmed from confidence ≥ 0.9 (§ 6); a value with source `agent` and no confidence counts as 0.
- One file at most 64 MiB; a container at most 256 MiB unpacked and 500 entries.
- Integers at most ±9007199254740991 (I-JSON); nesting of objects and lists at most 64 levels.
- Keys refused as commercial (RQ070/RS070), case-insensitive: containing `price|preis|precio|currency|w(ä|ae)hrung|moneda|incoterm|zahlung|payment|discount|rabatt|descuento|skonto|purchaseorder|bestell|pedido|invoice|rechnung|factura`, or equal to `^(amount|betrag|importe|cost|costs|kosten|coste|costo|total|summe|tax|vat|ust|mwst|iva|quote|angebot|oferta)$`.
- Keys refused as shop profile (RQ071/RS071), case-insensitive: containing `machine|maschine|m(á|a)quina|capacit|kapazit|capacidad|spindle|spindel|freeslot|auslastung|availability|verf(ü|ue)gbar|disponib|shopprofile|werkstattprofil|perfil`.

<!-- ERZEUGT: ENDE -->
