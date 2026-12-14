# NattoDB Design Document

日本語版: [03_設計書.md](../03_設計書.md)

Dec 12, 2026 · @toru

**How to read this.** Chapters 1–11 are the design and evaluation of the old prototypes (pii_sep and nattodb). The core rebuilt from scratch (natto_core) is summarized in Chapter 12. The old prototype's ledger, offsetting, semantic defense, and so on have not been carried over into the rebuilt core (12.6). All numbers are placeholders; all data is fictional.

## 1. Purpose and assumptions

This document summarizes the design of a vertically-separated data bank that prevents personal information from being "taken all at once." Rather than bundling personal information into one record per person, it splits attributes into fragments stored separately, and assembles them only at the exit, matched to a purpose.

- **What is being protected**: personal information (name, address, phone, bank account, date of birth, etc.) assumed for about 1 million customers.
- **Assumed attacker goal**: to exfiltrate every customer's real phone number, matched to its owner.
- **Out of scope**: personal data already scattered out in the world. The aim is not to scatter things more carelessly than that.
- **Treatment of figures**: every figure in this document is either a result from a prototype run on fictional data (about 2,000 records) or an assumed premise. There has been no verification against real data. Probabilities are used to compare the relative structure of configurations against each other.

**Starting point.** Information is something handled with a purpose, because it is needed (Basics volume, Chapter 0). This design bases every judgment — holding, updating, linking, handing over — on "purpose." It is not a design meant to compete on the strength of its defenses; it is a proposal meant to answer three things: the problems businesses face, the problems individuals face, and the structural problem that personal-information management carries.

## 2. Basic thinking

The center of the protection is not leaving information in a state that retains meaning.

1. **Stop jumbling things together.** Combining name, address, phone, bank account, and education history into one, then protecting that state with encryption, is the current norm. Sending a letter only requires a name, an address, and the update history — the supply of information and the demand for it are mismatched. Rather than masking with permissions, treat them separately from the start.
2. **Intrusion happens disguised as ordinary work.** A system where the scope touched during normal work is excessive is a treasure trove for an intruder.
3. **Identification is matching against the real world, or something close to it.** One half of that match — the "information close to reality" a company holds — is organized so that only as much as a purpose needs can be used.
4. **Depth is measured not by granularity but by share count.** A surname like "Yamada" or an address like "1-chome, Block 1" exists all over Japan, and neither alone points to anyone. The danger is determined by how many people share the same value. A fragment with a small share count — a rare surname, a phone number — is dangerous even on its own.
5. **Meaning lies in how things are connected, and in type.** Only whoever holds the linker knows which fragments connect in which order. The type — "this is a phone number" — is also tokenized, so that the number alone, with nothing else, reveals nothing about what it is.
6. **Make the stolen value itself unusable.** The vault holds a value that is shaped correctly but is not the real one — for a phone number, one that doesn't connect. This rests on the premise that few attackers individually verify a large mailing list.
7. **Make the exit the sole point, and fix its speed.** Fix the exit's per-record processing time, so the speed of an attack is physically determined (time-based defense). Its implementation was prototyped in section 8.7. Its effect on responsiveness needs to be confirmed in real operation.

## 3. Structure

Information is split across five management locations, and only the exit can combine them. Even if a location other than the exit is stolen on its own, no meaningful information is obtained.

| Management location | Holds | Does not hold |
| --- | --- | --- |
| Vault (a separate file per attribute) | Fragment values and random tokens | The owner, the type's name |
| Linker | Person → sequence of fragment tokens (random IDs only) | Values, type names |
| Ledger | The offsets needed to restore the real value | Values, information about the owner |
| Lexicon | Random ID → role (e.g., "third digit of a phone number") | Values, the owner |
| Exit | The sole process that combines the four above | Long-term storage of plaintext |

**What becomes known if stolen (prototype results)**

- Vault only: the values are known, but not whose they are. The vault is stored in token order, not primary-key order.
- Linker only: only the sequence of tokens — neither values nor types are known.
- Both the vault and the linker: even guessing at roles, phone numbers and bank accounts don't match the real ones (0/2,000 records) — all of them fall into a disconnected range. Date of birth matches 76/2,000, since the year and month are real.
- All of them: everyone can be reconstructed (2,000/2,000). This is the floor, and the purpose of separating administrators and environments is to reduce the paths that lead to this state.

**Separation requirement**: the five management locations should, as much as possible, have separate administrators, separate execution environments, and separate backups. If they share the same administrator or the same backup, a single breach assembles everything (a common cause). This common cause turned out to be one of the most effective factors in the threat-path table (Chapter 8).

## 4. How data is held

Data is placed per fragment in a separate vault file, with a separate random token for each person and each fragment. The same value is never shared across people (even the same "Yamada" gets a different token for a father, a son, a grandfather, a friend, or a boss).

**Fragmentation.** A name is split into surname and given name; an address into prefecture, municipality, town name, street number, and building name; a phone number into 5 fragments as in 090|12|34|56|78; a bank account into 4 fragments as in 12|34|56|7; and a date of birth into year, month, day.

**Share count.** We measured, among people sharing the same value, what proportion are the sole holder of that value. Items that are unique when whole become 0% when split into fragments.

| Item | Whole (2,000 people) | Whole (20,000 people) | Split into fragments |
| --- | --- | --- | --- |
| Phone | 100% | 100% | 0% |
| Bank account | 99.9% | 99.8% | 0% |
| Date of birth | 90.2% | 36.4% | 0% |

As the number of people grows, the share count rises even for whole values. The effect of fragmentation is larger when there are fewer people.

**Offsetting.** The two digits right after a phone number's area code, and a bank branch number, are always substituted with a value in a "disconnected / nonexistent" range (the prototype provisionally uses 00–09). The last four digits of a phone number, etc. are randomly offset, and a date of birth is offset only on the day. The offset needed to restore the real value is held separately, in the ledger. Even if both the vault and the linker are stolen, the stolen phone number and bank account match the real ones in 0/2,000 cases — all fall into the disconnected range. Date of birth keeps the real year and month, so 76/2,000 matched by chance.

**Erasing type.** Vault names and logical item names are turned into random IDs, and the lexicon mapping "random ID → role" is held only by the exit. No word indicating type remains in the vault, linker, or ledger files. The remaining leak is that a phone number's leading "090" reveals from the value alone that it's a phone number.

**Thinking behind disconnected values.** If an offset value happens to land on an actual other person, it creates the side effect of passing fraud damage onto that person. With the spread of AI-voice response scams also in mind, offset destinations are made disconnected values. The "disconnected range" is a placeholder; in real operation, the unassigned range indicated by telecom carriers or financial institutions would be needed.

## 5. Design of the exit

The exit is the sole place where the four management locations are brought together, and it is where purpose, speed, volume, output type, and detection are all governed.

| Control | Content |
| --- | --- |
| Allowed fields per purpose | Letter = name + address + update date. Phone contact = name + phone. Aggregation = coarse attributes only (cells with fewer than 5 are masked). Out-of-scope requests are refused and logged to the audit log |
| Binding to the app | A purpose is bound to an app; the caller cannot self-declare a broader purpose |
| Fixed speed | 0.2 sec per record, serialized across the whole system. Extracting 1 million records with no cap takes about 55.6 hours. Adding more machines does not speed this up |
| Daily cap | Set per app. In the prototype, 2% of customers per day (20,000/day for 1 million). Takes about 50 days for everything |
| Cumulative-use detection | An app is frozen if the proportion of "distinct people" touched in 30 days exceeds a threshold (e.g., 5%) |
| Two-person approval | A near-complete mass operation is allowed only with a fixed record count approved. A second attempt by the same person is refused |
| Audit log | Append-only, hash-chained. Retains no personal values |

**Output type.** If plaintext accumulates downstream of the exit (business apps, logs, CSVs), the goal is achieved regardless of vertical separation. So output is made into the following two types, keeping no plaintext on the app side.

- **Exit-delegated type**: the exit hands the phone number to the dialing device one record at a time, and returns only a receipt record to the app. In the prototype, of 15 records handed over, the app-side record contained 0 real phone numbers.
- **Re-query type (ticket)**: the exit returns not plaintext but a short-lived, single-use, app-bound ticket. The app stores only the ticket, and redeems it at the moment of use. A second redemption, redemption by another app, or an expired ticket were all refused.

**Long-term extraction by a hijacked app (prototype result).** Redeeming the daily cap in full, every day.

| Detection | Records obtained (2,000 customers) | Result |
| --- | --- | --- |
| Cap only | 2,000 records | All of it in 50 days |
| Cumulative detection, freeze at 5% | 120 records | Frozen on day 4 |
| Cumulative detection, freeze at 1% | 40 records | Frozen on day 2 |

Scaled to 1 million records, the leak before freezing is about 50,000 at 5%, and about 10,000 at 1%. Tickets prevent the path where plaintext accumulates in logs or CSVs, but not the path where a hijacked app redeems it on the spot (that is held down by the cap and cumulative detection). In the delegated type, the dialing device temporarily holds the plaintext, so it needs to be operated so as not to store it. Connecting the exit to the dispatch infrastructure also increases the exit's responsibilities and attack surface.

## 6. Searching by name

Searching by name happens only inside the exit; no new "index to look up a person by name" is created. Candidate tokens are pulled by value from the surname vault and the given-name vault, and the linker is reverse-looked-up to narrow down to the same person.

- **What is returned**: only the customer code and a shallow hint (municipality, age bracket). Address, phone, bank account, and date of birth are not returned. A letter or a phone call uses a ticket or delegation against that code.
- **Condition**: requires both surname and given name. A surname-only search is refused.
- **Many hits**: when there are more than 5 matches, instead of a list, only "many" is returned. In a test with 8 people sharing the same name, adding one more condition — confirming the town name — narrowed it to a single person.
- **Spelling variants**: the exit normalizes full-width/half-width characters, katakana/hiragana, and whitespace before matching. A person registered as "たなか はなこ" was found both by "タナカ ハナコ" and by half-width "ﾀﾅｶ ﾊﾅﾝ".
- **Deleted people**: since there's no row left in the linker, they naturally don't come up in a search.

**Guarding against an attack that probes a name list to find out who is a customer.** An app is frozen when "no match found" exceeds 30 times and that rate exceeds 50%. In a test where a hijacked app searched a list of 400 names on hand (40 of them actual customers), with no probe detection it searched all 400 and identified all 40 as customers; with detection enabled, it was frozen at 3 identified after 30 searches. Legitimate use (60 searches, including 5 input mistakes) was not frozen.

As a limit, an app that handles many prospect inquiries will see "not found" increase even during legitimate use, and may be falsely frozen. A use case handling prospects needs a separate search path. Because matching sweeps the entire vault, at a scale of a million records, a normalized, indexed "search-key vault" dedicated to the exit would be needed.

## 7. Lifecycle (deletion and inventory)

When a deletion request comes in, only that person's rows in the linker and the ledger are erased. The vault's fragments are not erased and remain as "orphans." Orphans are connected to no one and become background noise within the data folder.

Every few months, the system is fully stopped, and an offline inventory sweep is done in a standalone environment disconnected from the network.

1. Write out, from the linker, only the list of tokens still in use (no values included).
2. On a working copy of the vault, delete fragments not on the list, and run VACUUM.
3. Verify (zero missing fragments, zero extra fragments).
4. Retire the original vault to the backup location, and swap in the swept vault.
5. Resume the system.

Prototype result: of 2,000 people, deleting 301 left 6,321 orphans out of 42,021 fragments. After the sweep, all of the remaining 1,700 people could be restored, and the remaining 35,700 fragments matched the list exactly. A marker string indicating a deleted person appeared once in the pre-sweep file, and zero times after.

**Operational notes**

- The retired original vault still contains orphans. Decide a retention period and discard it.
- Only the linker and ledger need to be kept in short-term backups. A vault-only backup is meaningless without these.
- The retention period for orphans needs to be checked against the "erasure without delay" requirement in the personal-information protection law — confirm with a lawyer or the Personal Information Protection Commission's guidance.

## 8. Threats and the threat-path table

The breakthrough probability for the goal "exfiltrate every customer's real phone number, matched to the owner" was computed path by path, using inclusion-exclusion. Common causes (same administrator, same backup, etc.) were treated as triggering the events within a group together. **Every figure here is an assumed premise** (1 million people, a median detection time of 8 hours, a 5% probability of exit-host compromise, a 5% probability that long-term extraction evades cumulative detection, etc., are my own estimates), and should be read as a relative comparison between configurations.

**How to read Chapter 8.** Sections 8.1–8.16 are written in chronological order of the work, and include assumed figures from intermediate drafts. Final judgment should prioritize 8.17–8.19, which reflect the finished design, along with Chapters 9 and 10. The following table can be used to jump to what you want to know.

| What you want to know | Section | Status |
| --- | --- | --- |
| How the exit is split, combination of matching types, the floor | 8.1, 8.2, 8.3 | Confirmed in the old prototype (pii_sep). Not ported to nattodb |
| Backups, insiders, identifier reassignment, bridging customer numbers | 8.4, 8.5, 8.6, 8.7 | Estimate and old prototype. Partly confirmed in prototype |
| Searching by name, separating use cases that handle prospects | 8.8 | Confirmed in the old prototype. Not ported to nattodb |
| Estimates using a hospital and an e-commerce site as reference cases | 8.9, 8.10, 8.11 | Estimate. All figures are my own assumptions |
| Self-viewing by the person, write-only entrance, detecting overwrites | 8.12, 8.13, 8.15, 8.16 | Confirmed in the old prototype. Not ported to nattodb |
| Wait time for disclosure requests, law and consent | 8.14 | Policy and prototype. Legal confirmation pending |
| Comparison with a strong conventional system | 8.17, 8.18 | Estimate. Conclusion: "the difference is small; the value lies in structurally enforceable limits and in holding less information" |
| Results of testing the nattodb package from an attacker's perspective | 8.19 | Implemented and tested in nattodb (fictional data). Failing items are also recorded |

**Comparison of breakthrough probabilities**

| Configuration | Draft 1 | Draft 2 (after patching gaps) |
| --- | --- | --- |
| 0 Conventional (single record) | 13.9% | 15.2% |
| 1 Vertical separation, same environment | 3.28% | 11.6% |
| 2 Vertical separation | 0.49% | 9.0% |
| 3 + daily cap | 0.45% | 9.2% |
| 4 + ledger as a service | 0.449% | 4.7% |
| 5 + minimal output, work-file countermeasures, backup separation, strict operations | 0.23% | 1.3% |
| 6 + two-person approval | 0.08% (organizational common cause ≥ 4) | 0.93% |

Draft 1's numbers come from a model with gaps, so they are not trusted. After patching the paths for Draft 2, the gap between the conventional system and vertical separation narrows, and it only drops substantially once configuration improvements are stacked. Vertical separation alone is not enough — the effect only appears once the exit and operations are included.

**Note (reflecting the results from section 8.17 onward).** The "conventional" system in this table is a weak baseline, where the key lives near the app and plaintext copies are numerous. Compared with a strong conventional system under the same fixed speed limit, the difference in the probability of a full breach is small (sections 8.17–8.18). This table's gap should not be read as the size of vertical separation's benefit.

**Gaps found through cross-checking (an independent AI was given only the design document and asked to enumerate paths)**

- About half of Draft 1's paths had been missed. In particular, compromise of the exit host itself (bypassing the speed limit), plaintext accumulating downstream, backup sharing, exposure from sweep work files, supply chain, and configuration tampering were missing.
- The most sensitive items: exit host / app credentials / evasion of long-term extraction detection (about 3.4× at 10×), backup sharing (about 2.9×), downstream plaintext (about 2.0×).
- A firm floor: as long as there's a daily cap, extracting everything through the exit takes about 50 days. Whether cumulative detection catches it in that time depends on assumptions about the scope of detection.

**Limit**: the cross-check is a single pass from an "external attacker" viewpoint. A cross-check from the viewpoint of insiders and the operational lifecycle was interrupted midway by a safety mechanism and has not been done.

### 8.1 Draft 3: splitting the exit (after reading related material)

After reading related material (the K1/K2 papers, time-mathematics, Iron Chain), four points were added to the design and the threat-path table was recomputed. The figures remain entirely assumed and should be read as relative comparisons.

**Design changes**

1. **Split the lexicon by purpose.** Based on the idea of an "interpretation set" (a common base plus per-purpose lexicons). If one is stolen, only that purpose's roles become known. However, for the goal "every customer's phone number," the phone-purpose lexicon is the one targeted, so this has no effect on that particular goal. The effect is to narrow the damage scope for other goals (address, bank account, etc.).
2. **Split the exit into a gatekeeper and a combiner, and make detection read-only.** The gatekeeper handles policy and signatures; the combiner only accepts signed requests and combines them. The signing key is kept with a separate administrator in a separate environment. Detection watches alongside the storage-side service, outside the combiner. Detection can only do a stop (freeze), not a repair; resumption is a human decision.
3. **Make dimensional fidelity the principle for allowed fields.** Don't supply beyond what a purpose actually needed. A purpose is written in three parts: selection (allowed fields), transformation (reversing the offset), and gate (cap and freeze).
4. **Give each app its own separate identifier.** This makes cross-app linkage impossible. Not just tickets — the customer code returned by search is also made app-specific. This change has no effect on the path for the goal "every customer's phone number," so it is not included in this round's computation.

Also tried: an option where, in addition to the ledger, the linker is also made a separate, rate-limited service.

**Draft 3 results (breakthrough probability)**

| Configuration | Breakthrough probability |
| --- | --- |
| Draft 2 configuration 6 (up to two-person approval) | 0.93% |
| Draft 3 configuration 7 (gatekeeper + combiner, linker also a separate service, short-lived app credentials) | 0.73% |
| 7a Not counting on the app-credential improvement | 0.83% |
| 7b Linker not made a separate service | 0.73% |
| 7c Probability that long-term extraction evades detection is doubled | 0.93% |
| 7d Probability of signing-key compromise is 10x | 1.18% |
| 7e Probability that interception succeeds is 5x | 1.13% |

**What this shows**

- Compromise of the exit host no longer bypasses the speed limit. However, taking the combiner leaves a new path where normal business traffic can be intercepted over a long period (the probability of this path is my own estimate).
- The overall drop is small (0.93% → 0.73%). Splitting the exit adds new paths (signing key, interception), so the only clearly visible drop is from shortening the app-credential lifetime (0.83% → 0.73%).
- Making the linker a separate service barely changes anything (7b). For this goal, making the ledger a service is already enough.
- The highest sensitivity is backup sharing (about 3.5× at 10×), app credentials and evasion of long-term-extraction detection (about 2.8× each), interception (about 2.2×), the exit host (about 2.2×), and downstream copies (about 2.2×). Backup separation and app-credential operations do more than exit design.
- The signing key (7d): a 10× increase in its compromise probability makes the overall figure about 1.6× larger. Key management is a new weak point.

### 8.2 Draft 4: combining the matching type, and making the floor a specification (v8)

For the issues remaining from Draft 3, rather than adding more technology, two points that are decided inside the exit were introduced. Neither changes how the operator works (searching by name and using it, as before).

**A. Matching-type combination.** Outside the exit (the app) doesn't know the customer code. Only on a successful surname+given-name search does it receive an app-specific, time-limited random handle; letters, phone calls, and delegation can only be used through that handle. Retrieval requires possessing a real name, which removes the entry point of "try codes one by one to get everything."

**B. Making the floor a specification.** A hard cap is placed, per app and for all apps combined, on the "number of distinct people touched in 30 days." Exceeding it is refused outright (not relying on detection or freezing).

**Prototype results (2,000 fictional customers)**

- Weakness of the old version (v6): trying codes in sequence let delegation go through, getting 400 records in 10 days (no-freeze condition). With v8, trying 200 codes with 200 made-up handles got through in 0 cases.
- The normal flow (search by name → handle → delegation) still works. Another app's handle and an expired handle are both refused.
- An attacker holding a full name list tried 300 people: with neither floor nor cumulative detection, 300 records got through; with cumulative detection (5%), frozen at 97; with the floor (2%), refused at 39. The floor is faster and more certain than detection.
- Limit: where to set the floor is decided by normal business volume, but today's "normal business" is a fictional simulation, and the real proportion is unknown. It needs to be decided from real usage data.

**Draft 4's threat-path table (breakthrough probability, assumed premises)**

| Configuration | Breakthrough probability |
| --- | --- |
| 7 Draft 3 | 0.728% |
| 8 + A, matching-type combination only | 0.549% |
| 9 + B, floor only (half-life of 90 days before being discovered) | 0.529% |
| 10 + A + B | 0.529% |
| 10c + A + B (half-life of 1,000 days) | 0.536% |

**What this shows**

- The two targeted paths (long-term extraction using app credentials, extraction via the signing key) fell to almost zero (2×10⁻⁹ and 5×10⁻⁵).
- B (the floor) alone erases these two paths, but that relies on the assumption that "a long-term extraction taking nearly 4 years is discovered along the way." A is kept as an insurance measure that doesn't rely on this assumption.
- The remainder is 0.53%. The remaining paths all share one cause — plaintext or a full copy existing around the exit: backup sharing (0.20%), interception at the combiner (0.10%), downstream copies (0.10%), full seizure on the storage side (about 0.09%), and the supply chain (0.05%). These two measures bring it down no further than this.
- Sensitivity: backup sharing drops the whole by 4.4× at 10×; interception, downstream, and the exit host are each about 2.7×.

### 8.3 Draft 5: correcting an inconsistency in Draft 4

Both interception at the combiner and plaintext accumulating downstream are based on the volume that actually flowed through the legitimate exit. Since the exit's overall throughput has a floor (2% per 30 days), it takes 1,500 days (about 4.1 years) for the entire volume to flow through. Draft 4 had computed these as fixed probabilities, ignoring this. The computation was corrected (in the meantime, the probability that interception or accumulation continues undiscovered/undiscarded was modeled as an exponential with a 365-day half-life — this half-life is itself assumed).

| Configuration | Breakthrough probability |
| --- | --- |
| 10 Draft 4 (before correction) | 0.529% |
| 11 Draft 5 (365-day half-life) | 0.341% |
| 11b 730-day half-life | 0.378% |
| 11c 2,000-day half-life (almost never discovered/discarded) | 0.448% |

**What this shows**

- The floor affects not just the targeted paths but the entire family of paths involving plaintext flowing through the exit (interception, downstream accumulation). These each come down to about 5×10⁻⁵.
- What's left are the paths that don't go through the exit: backup sharing (0.20%, about 59%), full seizure on the storage side (about 0.09%), the supply chain (0.05%), development copies (0.02%), plaintext backups (0.01%). All of these share the cause that "all the parts exist inside the same organization at the same time."
- The backup-sharing figure of 0.002 is my own estimate and is actually determined by real operations. It has the highest sensitivity — 6.3× for the whole at 10×.

### 8.4 Generalizing and comparing backup operations

The backup path opens when the parts needed for restoration (vault + linker + ledger) reach the same person, the same medium, or the same vendor at the same time. What decides this is four things: who takes the backup, the frequency (how many copies coexist at once), whether the parts are backed up separately, and whether the separated destinations are independent. Premises (all assumed, annual): theft of a single copy 0.03%, compromise of one in-house administrator 0.3%, compromise of an external vendor 2%.

| Operation | Backup path alone | Overall breakthrough probability |
| --- | --- | --- |
| S1 In-house administrator, daily, all parts on one medium (30 generations) | 1.24% | 1.33% |
| S2 External vendor, every 2 weeks, all parts (4 generations) | 2.12% | 2.26% |
| S3 Parts separated: vault with an external vendor; linker and ledger with a different in-house person, different medium | 0.001% | 0.142% |
| S4 Parts separated: all in-house, 3 people, 3 media | 0.050% | 0.142% |

**What this shows**

- Draft 5's backup-sharing figure (0.2%) was optimistic. For an operation that takes all parts together, it comes to 1–2%. Handing all parts to an outside party at once is the worst.
- Separating the parts (S3, S4) brings the overall figure down to 0.14%. The difference between S3 and S4 is dominated by the remaining paths (full storage-side seizure, supply chain, development copies), so it doesn't show up in the overall figure.
- After separation, sensitivity to the organization's common cause is larger than sensitivity to any single location's compromise rate (4.2× for the whole at 10×).
- **Caution**: in the prototype, the linker (4.8 MB) is larger than the vault (1.4 MB). Don't decide how to split things based on an assumption like "the vault is large and the rest is small." The split should be decided by who is responsible for keeping it, not by size.

**Backup rule (common to every operation)**: whoever takes backups — person, vendor, or medium — must never handle a combinable set of parts (vault + linker + ledger) at the same time. Combination for restoration should only happen through the exit-side procedure. The number of copies and the retention period should be the minimum needed for restoration.

**For small/medium businesses (S5)**: unlike a large company, you can't split backup duties across many people. A form that works with just one administrator and one external vendor was computed: "every day, the in-house administrator backs up the linker and ledger to a separate medium; only the vault is taken by an external vendor every two weeks." The overall breakthrough probability is 0.167% (backup path alone: 0.026%). Even a 3x higher compromise rate for the in-house administrator gives 0.179% overall; even a 3x higher compromise rate for the vendor gives 0.215%. It helps that neither the administrator nor the vendor alone reaches all the parts.

**The cost of S5**: since the linker and ledger exist only on in-house media, a fire or similar event that destroys the in-house backup means the vendor's vault-only copy cannot restore anything (an availability risk). A copy of the linker and ledger also needs to be kept at a separate off-site location (e.g., the owner's safe). This risk is not included in the breakthrough-probability computation.

### 8.5 Cross-checking insiders and the operational lifecycle (Draft 6)

The threat-path table's events assumed things happening "at the same time, within a single period." Viewed from insiders and the operational flow (handover, restoration, accumulation across generations), three gaps were found. All figures are assumed (probabilities viewed over one year); the computation is keiro_life.py.

| Configuration | Overall breakthrough probability |
| --- | --- |
| 0 Draft 5 + S5 (so far) | 0.167% |
| 1 + L1 A single administrator reaches all parts | 0.460% |
| 2 + L2 Missed revocation at handover/departure | 0.480% |
| 3 + L3 Leftovers from restoration/incident response | 0.580% |
| 3b With L1 split off via the owner's startup key (adds operational burden) | 0.268% |

**L1, a single administrator (the reality for small/medium businesses).** If one administrator holds authority over all parts, compromising that one administrator (0.3%) alone opens everything. This is the largest increment, and cannot be removed structurally. If the owner holds a startup key, it drops to about 0.27%, but since the owner is then involved in every daily restart, it becomes an operational burden. Adoption is an operational decision. A mitigation that adds no operational burden is auto-emailing the audit log's head hash to the owner daily, so the administrator can't silently rewrite it unnoticed — this doesn't prevent the theft itself, only speeds up discovery.

**L2, missed revocation.** The path where credentials are left behind at an administrator or staff handover and later abused. Swapping credentials at every handover is enough. If it's all swapped in step with the inventory schedule, there's almost no added effort.

**L3, leftovers from restoration.** During restoration or incident response, all parts temporarily gather in one place. The probability that a copy remains afterward was provisionally set. Post-restoration erasure needs to be added to the procedure.

**L4, accumulation of parts across time (the most structural discovery).** Since part identifiers don't change, an old vault copy leaked at one time and a new linker copy leaked at another time can later be linked together. The threat-path table only counted simultaneous breaches. Looking at the backup path alone, by number of years:

| Years | Identifiers never changed | Reassigned every 3 months | Reassigned once a year |
| --- | --- | --- | --- |
| 1 | 0.025% | 0.006% | 0.025% |
| 3 | 0.220% | 0.019% | 0.076% |
| 5 | 0.592% | 0.032% | 0.126% |
| 10 | 2.182% | 0.063% | 0.253% |

An idea: reassign every fragment's identifier in full at every (offline) inventory sweep. Old copies then can no longer be linked to new copies. This fits within the existing inventory-sweep time, so operations don't increase. However, it is unimplemented, and the time required at a scale of a million people has not been measured. Also, the problem of a deletion request's subject still lingering in old backups can likely be handled at the same time, by matching the generation retention period to the inventory cycle. Legal confirmation is task 7 in Chapter 11.

### 8.6 Prototyping identifier reassignment, and credentials around the exit (task 2)

**Reassignment prototype (rekey_sweep.py, verified with run_rekey.py).** Vault tokens, internal references (refs), vault IDs, and logical item IDs are all replaced with the HMAC of a disposable key. No old→new mapping is saved. The key lives only in memory and is then discarded. The new side is written in a new random order, so the row order itself cannot be used to map back to the old one.

| People | Reassignment time | Verification |
| --- | --- | --- |
| 2,000 | 0.57 sec | 2,000/2,000 restored and matching. Zero tokens, vault IDs, or internal refs shared between old and new |
| 20,000 | 5.7 sec | (the same check above was only done for 2,000 people) |
| 100,000 | 30 sec | About 350 MB of storage |

All scale proportionally with the number of people, suggesting about 5 minutes for 1 million people. However, since the implementation sorts everything in memory, 1 million people would need several GB of memory, and this has not actually been measured — in practice, the reordering would need to be done in batches.

**Operational note.** While running, all parts gather in one place (only during the standalone inventory sweep). The old generation is meaningless unless discarded after verification. If the key is accidentally kept, the old-to-new mapping can be restored. Since the linker's `code` (customer number) itself is not changed, if both the old and new linkers are obtained together, they can still be bridged by `code`. This remains an open issue.

**Frequency of identifier updates.** Tokens and internal refs can be reassigned every time (every 3 months); vault IDs and logical item IDs only once a year (since updating the lexicon only needs to happen once a year). Even if the vault ID alone stays the same, the old and new parts cannot be linked.

**Conclusion for task 2 (separating the exit host and its credentials).**

- A single administrator's compromise (L1) cannot be eliminated structurally. However, the administrator's account can be split into a daily-use account (backup work only, cannot read the exit's domain) and a management account (root).
- Under a standard configuration, this adds almost no operational burden.
- Compromise of the daily-use account (device theft, phishing, etc.) is more likely than compromise of the management account. Assuming provisionally that one-third of such compromises reach root privileges, the overall figure drops from 0.59% to 0.39%; at one-tenth, to 0.32%. This ratio is my own placeholder, not a measurement.
- The lexicon (about 800 bytes) is kept out of backups, and stored separately on paper or another medium (e.g., the owner's safe). Since the amount needed for restoration is small, it can be kept alongside the off-site copies of the linker and ledger. However, since type-guessing (0.7) is still effective, the effect on probability is small. Its main purpose is preventing a situation where restoration becomes impossible.
- A scheme requiring the owner's involvement in daily restarts (a startup key) adds operational burden, so it is not made the default.

### 8.7 Closing off the customer-number bridge, and building in time-based defense (v9)

**Generation-hashed customer number (resolving the remaining issue from 8.6).** The linker's `code` is replaced with the HMAC of a per-generation key (held only by the exit). It is layered on top of the previous generation's value, so the plaintext customer number never needs to be stored. The exit applies the generation keys in order to derive the current `code` from the business-side customer number. Even if the linker alone is stolen, it cannot be cross-referenced against a customer list, and old and new linkers cannot be bridged via `code`. Reassigning twice over 300 people gave zero shared `code`s, matching restoration, and — using the reassigned data — the exit's "search → wait → delegation" flow also returned the real phone number (run_rekey2.py). What remains assumed is that the exit alone holds the list of keys, and that old generations are erased. If the key list is stolen, old and new linkers could still be linked, but by that point the exit itself is already seriously compromised.

**Building in time-based defense (pii_sep9.py, run_demo9.py).** A wait time is placed at the data bank's exit. The wait is tied to the kind of data (the logical item), not to the requesting app.

| Item | Wait | Main use |
| --- | --- | --- |
| Name, age bracket, gender, update date | 0 | Search, aggregation (shallow info that's fine to lose) |
| Phone | 1 hour | Phone delegation |
| Date of birth | 4 hours | Confirming date of birth |
| Address | 24 hours | A letter |
| Bank account number | 48 hours | Payment |

The wait times here are current placeholders. A purpose's wait time is the maximum of the wait times of the items it uses. Confirmed in testing:

- The slowness of operations without a wait (search, handles) is the same as in v8 (about 2 ms per search, 300 people). The only impact on responsiveness is the "time to come out" for purposes that do wait.
- Phone delegation does not reach the dialing device at 59 minutes, but does at 61 minutes. The account-number redemption is refused at 47 hours, and comes out at 49 hours.
- Extending a wait is immediate. Shortening one requires two-person approval, and still only takes effect after the original wait time has elapsed (shortening without approval is refused).
- If an app is frozen while waiting, the wait queue is discarded, and nothing reaches the dialing device.

**Effect estimate (from the formula in the reference material).** If detection is effective with a median m during a wait time T, the probability of getting out undiscovered is 2^(-T/m).

| Item | Detection median 15 min | 1 hour | 8 hours | 24 hours |
| --- | --- | --- | --- | --- |
| Phone (1h) | 6.25% | 50.00% | 91.70% | 97.15% |
| Date of birth (4h) | 0.00% | 6.25% | 70.71% | 89.09% |
| Address (24h) | 0.00% | 0.00% | 12.50% | 50.00% |
| Account number (48h) | 0.00% | 0.00% | 1.56% | 25.00% |
| Account number (96h) | 0.00% | 0.00% | 0.02% | 6.25% |

**The effect on the threat-path table is almost none.** The mass-extraction path already has a floor (2% per 30 days), so getting everything already takes about 4 years. Adding up to a 96-hour wait on top of that changes the time by a negligible amount. The remaining paths (backup, theft, supply chain, development copies, administrators) don't go through the exit, so time-based defense has no effect on them. This matches the reference material's conclusion: time-based defense only works where there is "a single exit." Its role is making it possible to stop a targeted, small-scale theft while the wait elapses. For a small/medium business, since the interval at which a human checks the audit log is typically longer than a few hours, the short waits for phone and date-of-birth barely help. What helps is a long wait for items like bank accounts, and automatic freezing triggered by rules for anomalies (probing detection, sudden volume).

Limits: an emergency alternate path (the AH side in the reference material), and "matching that returns only an answer without emitting the value," are not implemented. The per-item wait values are placeholders, not structural decisions — they should be set according to use case and operations.

### 8.8 A search-key vault, and separating use cases that handle prospects (v10, result for task 4)

**Problem.** v7's name search read the entire surname vault and did a full table scan of the linker for each candidate. A 10x increase in people made search about 60x slower (2,000 people: 0.05 sec → 20,000 people: 2.95 sec). At this rate, it wouldn't work above 100,000 people (by projection: about 1 minute at 100,000; unusable at 1 million).

**Countermeasure (pii_sep10.py).** Create a search-key vault. Its contents are "kind (surname/given name), HMAC(search key, normalized value), token." It holds no value itself. The search key is held only by the exit. The new information this adds — "the set of tokens sharing the same value" — does not exceed what the vault already holds, so it is kept in the same management location as the vault (and backed up as a unit with it). A reverse index from token is also added to the linker. The index covers only surname and given name — no index is created for address, phone, or bank account. Orphan index rows left over from disposal or deletion are rebuilt with a fresh key during the inventory sweep.

| People | Old search, 1 query | New search, 1 query |
| --- | --- | --- |
| 2,000 | 0.05 sec | — |
| 20,000 | 2.95 sec | 2.1 ms |
| 200,000 | (projected: 70+ sec) | 43 ms |
| 1,000,000 | (unusable) | 138 ms (max 315 ms) |

At 20,000 people, the old and new search results matched on all 5 test cases. For 1 million people, building the whole thing took 275 seconds, building the index took 21 seconds, with about 4.2 GB of data. The fictional name data is extremely skewed — surnames are drawn from only 18 character combinations (many identical names). Real surname distributions are broader, so candidates should be fewer and search faster in practice, but this hasn't been measured.

**Separating use cases handling prospects (run_prospect.py).** When a bank is handed a list of names of prospective customers from a sales lead, a continuous stream of "not found" results can't be distinguished from an attacker probing a name list to find out who's a customer, and it gets falsely frozen (at the 30th search). The countermeasure is to place prospects in "a separate bank using the same mechanism."

- The prospect bank has no secret of "is this a customer or not," so the freeze rule for probe detection can be relaxed there. The floor, wait time, and daily cap stay as they are. Searching 200 names found all 200, with no freeze.
- The sales app has no purpose granted on the customer bank (purpose binding). Trying to search the customer bank is refused.
- Once a contract is signed, the person is registered in the customer bank and removed from the prospect bank (behavior confirmed).
- For a small/medium business, the prospect bank can simply be a different folder on the same host, even with the added burden. However, as before, the administrator can still touch both. This separation is strictly about separating use cases and preventing false freezes — not about separating administrator privilege.

### 8.9 Working through an assumption: a hospital's chart system (where to set the floor, and conflicts with operations)

Since real data can't be released, this is worked through as an assumption. A mid-sized hospital (300 beds) was assumed this time. **Every figure here is my own assumption**, not a real hospital's value. As a scale reference, the national average daily outpatient count is about 1.19 million, and the national average daily new inpatient count is about 45,000 (FY2025, Ministry of Health, Labour and Welfare Hospital Report).

| Assumption | Value |
| --- | --- |
| Registered patients (cumulative) | 400,000 (active layer: 100,000; dormant layer: 300,000) |
| Distinct patients touched in 30 days (normal) | About 11,500 (2.9% of all registered; 11.5% of the active layer) |
| Dormant-layer patients touched (normal) | About 600 in 30 days (only on return visits or referral letters) |

**Where to set the floor.** The floor used so far (2% of all registrants per 30 days) is below normal usage (2.9%) at a hospital, so it can't be used as-is. Setting the floor at twice normal usage means extracting everything takes 522 days — about a third of the earlier 1,500 days.

| Assumption | Days to extract everything | Overall breakthrough probability | Exit interception (path) |
| --- | --- | --- | --- |
| As before (floor=2%, everyone) | 1500 days | 0.386% | 5.8e-05 |
| Hospital: floor = 2x normal (5.75%), everyone | 522 days | 0.449% | 3.7e-04 |
| Hospital: floor = 3x normal (8.6%), everyone | 348 days | 0.480% | 5.2e-04 |
| Hospital: targeting the active layer only (floor = 2x normal) | 130 days | 0.541% | 7.8e-04 |
| Hospital: targeting the active layer only (floor = 1.5x normal) | 174 days | 0.526% | 7.2e-04 |

Loosening the floor increases interception at the exit host the most, among exit-routed paths (13x). Overall, the figure rises from 0.39% to 0.45–0.54%. Placing a separate floor on the dormant layer (1,500 people per 30 days = 0.5% of the dormant layer) makes extracting everything in the dormant layer take 6,000 days (about 16 years). Since the active layer sees a lot of normal usage, the floor alone can't protect it fully — it's supplemented with a separate floor for the dormant layer (below, "clinical relationship").

**Conflicts with operations, and the current proposed policy.**

- **Two layers of floor, active and dormant.** Records of patients who haven't visited in the past two years are treated as a dormant layer, with an extremely strict floor and a longer wait. Since normal usage barely touches this layer, operations are not broken.
- **Clinical relationship (matching against reality).** A wait time can't be placed on a reference made during active treatment. So only patients with a real-world event (reception, admission, emergency transport, a same-day appointment — a "clinical relationship") are given a determined amount of output without a wait. References to patients with no clinical relationship go through the wait and the floor. This extends v8's idea of making matching against reality a condition of combination. Unimplemented.
- **Emergency / unidentified patients.** In an emergency, a temporary ID is used for immediate output. However, the daily count is strictly limited, and confirmed afterward by two people. This corresponds to the emergency path on the "AH side" in the reference material. Its weaknesses are unverified.
- **24-hour operation.** "Make the main system standalone every day after handover" doesn't work — inpatient care and emergency services never stop. This means taking it from a snapshot of a replica, but a replica is itself another location holding all the parts. How to manage replica separation is undesigned. Quarterly reassignment would also need to be combined with downtime operations (paper or reference-only terminals).
- **Clinical-content fragments and share count.** Disease names and medical procedures are harmless when their share count is large, but a rare disease has a small share count and can by itself identify a person. Fragments with a small share count need either coarsening or a rule treating them as identifying. Unimplemented.
- **Disconnected ranges.** In place of bank accounts, things like insurer numbers need to be handled. How to define the unused number ranges needs investigation. Not yet investigated.
- **Standard to meet.** The Ministry of Health, Labour and Welfare has "Guidelines on Safety Management of Medical Information Systems" (7th edition). I confirmed from the table of contents that it has chapters on maintenance, remote maintenance, and emergency operations, but have not read the body text. Conformance with this design has not been confirmed. A specialist's confirmation is needed.

### 8.10 Placing the reference case in an externally connected system (a membership e-commerce site)

**Change of approach.** The threat-path table showed that the effect is larger for systems connected to the outside. (Compared to a conventional system: about 1/36 for an externally connected system, about 1/15–17 for an in-hospital-only system. The figures are assumed.) So the main target of the design is shifted to externally connected systems. The hospital chart remains as the strictest test case (section 8.9). An in-hospital system with vendor remote maintenance or a VPN is counted as externally connected.

**Note.** The "about 1/36" figure, like in section 8.1, is a comparison against the same weak conventional baseline. The gap against a strong conventional system is small (sections 8.17–8.18).

**Reference case (entirely my own assumptions).** A membership e-commerce site with 1 million members. 300,000 monthly active members, 100,000 monthly orders, a support-desk staff of about 20.

| Access type | Scale (assumed) | How this design handles it |
| --- | --- | --- |
| Self-viewing (own info after login) | 300,000/month | Only one's own data. Phone and address are partly masked in the return. A change requires re-authentication. Not counted toward the floor; seen under a separate cap (per account, per source, overall) |
| Shipping (address to the delivery company) | 80,000/month | The order itself — a real-world act by the customer — becomes the combination condition (matching against reality). Delegated through the exit to the carrier; the app never holds the plaintext |
| Mass mailing (email/SMS) | Hundreds of thousands/month | Fixed record count via two-person approval. Delegated through the exit to the delivery device. Large campaigns get a wait, during which they can be canceled |
| Support desk | About 8,000/month | A handle obtained via a name+order-number search, redeemed via a ticket. This is the only place subject to the floor |

Self-viewing, shipping, and mass mailing are each tied to a real-world event — "the person's own action," "an order," "an approval," respectively. So the floor only needs to apply to the support desk's share, and even setting it to twice the support desk's normal volume (1.6% per month) doesn't disrupt operations.

| Assumption | Days to extract everything | Overall breakthrough probability |
| --- | --- | --- |
| Floor = 2x support-desk normal volume (1.6%/30 days) | 1,875 days | 0.381% |
| 3x (2.4%) | 1,250 days | 0.393% |
| 5x (4.0%) | 750 days | 0.423% |

Lower than the hospital (0.45–0.54%), since the floor is not constrained by business volume here.

**Newly visible issues.**

- **The target needs to shift from "everything" to "a proportion."** The real-world damage for externally connected systems mostly takes the form of account-takeover via reused passwords (one account at a time), leaking a subset of members. The threat-path table needs to be rebuilt with a target of, say, "1% or more of members" rather than "everything."
- **Caps for self-viewing.** The design of the three caps (per source, per account, overall) and the degree of masking (how much to show) are undesigned.
- **A mechanism to treat an order as a combination condition.** The conditions for order creation to act as an unforgeable "real-world action" against the exit are undesigned.
- **Canceling a mass mailing.** The operation of stopping it during the wait has a prototype (discarding the wait queue), but it is unverified for campaign-scale use.

### 8.11 A threat-path table with the target replaced by "proportion of members" (Draft 7)

The target was replaced from "everything" to "the real phone number leaks for θ or more of the membership" (keiro_ec.py, probability over one year, Monte Carlo over 2 million years). Each path carries a "probability of occurring" and a "proportion leaked," and when several occur, they are summed, capped at 100%. Two paths were added.

- **Account takeover (password reuse)**: annual occurrence probability 0.5; proportion leaked follows a lognormal distribution (median 1%). In the conventional system, every field is visible. In the proposal, self-viewing masks part of it, so the proportion of phone numbers leaked is scaled by a factor m (baseline m = 2%).
- **App compromise**: in the conventional system, a full dump. In the proposal, the floor (1.6% per 30 days) determines the proportion, and the time to discovery follows an exponential distribution (90-day half-life).

| Configuration | ≥0.1% | ≥1% | ≥10% | ≥50% | Everyone |
| --- | --- | --- | --- | --- | --- |
| Conventional | 56.5% | 35.4% | 14.4% | 13.9% | 13.9% |
| Proposal (masked, m=2%) | 3.3% | 0.64% | 0.45% | 0.38% | 0.38% |
| Proposal, unmasked (m=100%) | 49.8% | 25.5% | 0.99% | 0.38% | 0.38% |
| Proposal (weak masking, m=10%) | 25.5% | 1.17% | 0.46% | 0.38% | 0.38% |

**The biggest finding.** At small proportions (0.1–1%), what matters isn't vertical separation itself, but "what self-viewing shows." Without masking, the proposal looks close to the conventional system even at ≥0.1% (49.8%). Account takeover goes through legitimate authentication, so it isn't stopped by either the exit or the floor. At larger proportions (10%+), the proposal's separation and floor are effective (14.4% → 0.45%).

Sensitivity (proposal, m=2%): a 5x larger account-takeover scale (median 5%) pushes ≥0.1% from 3.3% → 25.5%. If it happens every year without fail, ≥0.1% becomes 6.0%. Setting the floor 5x the support-desk level (4%/30 days) moves ≥10% from 0.45% → 0.59%.

**Design conclusion and open points.**

- Self-viewing masks phone and address by default. Showing everything is reserved for a "display" operation that requires re-authentication. A change is a write-only field that only accepts a new value. How far to mask needs to be decided together with usability. The value of m (2%) is my own placeholder, not measured.
- The account-takeover path doesn't model per-source/per-account caps or login anomaly detection. Adding them would lower the proportion overall — and would help both the conventional system and the proposal equally.
- Overlap between proportions (the same member affected by multiple paths) is ignored. At small proportions this error is small, but it hasn't been computed.

### 8.12 Designing self-viewing and re-estimating m (v11)

What section 8.11 found to matter most — "what self-viewing shows" — was turned from a placeholder into a specification (pii_sep11.py, run_demo11.py).

**Specification.**

- Phone shows only the leading 3 and trailing 4 digits; address shows only prefecture and municipality. No operation "displays" everything. Instead, "matching" is placed at the exit: it returns only true/false for whether an entered value matches the registered one.
- Matching is limited to 3 times a day, and up to 5 failures per account per 30 days. Beyond that, it is locked until a step-up re-authentication succeeds.
- Caps: per source (IP), at most 10 distinct members per hour; per member, at most 20 per day; app-wide, distinct members per hour up to a cap (exceeding it freezes self-viewing). This cap is not counted toward the support desk's floor.
- The app completes login authentication and passes only the "member ID (internal to the app)" to the exit. The exit holds the binding between the member ID and the internal person, established at registration.

**Verification.**

- Normal viewing takes 1.7 ms. The real phone number is never returned.
- Trying to open 30 accounts from a single source via account takeover without pausing is stopped at 10.
- A guessing attack against "matching" (leading 3 and trailing 4 digits known, guessing the remaining 4) was run for a year across 1,000 members. Out of 59,760 attempts, 6 members (0.60%) had their real phone number guessed — matching the theoretical value of about 0.6%.

**Reflecting this in the threat-path table (m=0.6%).**

| Configuration | ≥0.1% | ≥1% | ≥10% | ≥50% | Everyone |
| --- | --- | --- | --- | --- | --- |
| Proposal, match-failure cap 5/30 days (m=0.6%) | 0.79% | 0.64% | 0.45% | 0.38% | 0.38% |
| Proposal, looser cumulative cap (10, m=1.2%) | 1.52% | 0.64% | 0.45% | 0.38% | 0.38% |
| Proposal, no cumulative cap (3/day, m=11%) | 27.4% | 1.32% | 0.46% | 0.39% | 0.39% |
| Proposal, account takeover 5x (5 failures) | 6.37% | 0.64% | 0.45% | 0.38% | 0.38% |

With a cumulative failure cap, the probability of ≥0.1% of members leaking drops from 8.11's placeholder (m=2%) of 3.3% to 0.79%. Without a cumulative cap, it jumps to 27.4%. The cumulative cap on matching turned out to be the single most effective part of self-viewing's design.

**Open points.**

- m was estimated only from the "guess via matching" path. Not included: an invoice page or order-history screen that shows everything, bypassing step-up, or downstream copies. If those show everything, m rises.
- The weakness of the step-up failure counter being reset (via email or SIM hijacking) is unverified.
- Changes (a write-only field for entering a new phone/address) are unimplemented.
- Address masking in the prototype just truncates by character count. In practice it needs to operate on fields (prefecture, municipality) as units.
- The exit's wait for self-viewing (serialized at 0.2 sec/record) averages about 1 request/sec, peaking at about 5/sec, for 300,000 monthly active members. That's close to capacity (about 5/sec), so self-viewing needs to be split across multiple exits. This hasn't been verified in the prototype.

### 8.13 Enumerating "places where everything is visible," and re-deriving m (v11b)

The "places where everything is visible, on screens and documents" flagged as a likely gap in 8.12's estimate were enumerated and folded into the design (Exit11b in pii_sep11.py, run_demo11b.py). All figures are my own assumptions.

| Place | Typical implementation | This design | Remaining leak |
| --- | --- | --- | --- |
| Account settings screen | Shows phone/address in full | Masked. No "display everything" operation exists | 0 |
| Order history / shipping address | Shows address and phone in full | Only down to municipality. Shipping goes via exit delegation | 0 |
| App API (JSON) | Returns all fields, masked on-screen | The exit returns only already-masked values. The app never holds plaintext | 0 (an app implementation bug can't leak it) |
| Invoice / receipt | Name, address, phone | Minimal fields per purpose (no phone). Sent to the registered contact | Address can leak via a hijacked mailbox |
| Confirmation email/SMS | Full address/phone | Only the order number and municipality | 0 |
| Disclosure request / data export | Downloaded from a screen | Re-authentication + 48-hour wait + notification via a separate channel + cancellable by the person + refused for 30 days after a contact change + capped at 50/day app-wide | A hijacked mailbox and no cancellation |
| Carrier tracking page | Held by the carrier | Treated as a downstream copy (an existing path) | Counted separately |
| Support desk screen | Shows everything | Handle, purpose, floor, ticket | The floor path |
| Logs / error screens / analytics tools | Plaintext appears | The app never holds plaintext (only handles and member IDs) | 0 (needs confirmation in implementation) |
| Payment | Card number | Payment-provider token. The bank never holds it | Out of scope |

**Verification (run_demo11b.py).** A disclosure request without re-authentication is refused. For a legitimate person, it doesn't arrive at 47 hours but does at 49 hours (matching the real phone number). Even if re-authentication is bypassed by a hijacker, the real person can see the notification and cancel it, and it won't arrive. Right after a contact change, it's refused. A large bulk request is refused by the daily cap. The invoice's fields are name and address only.

**Breakdown of m (phone number).** There are two leak paths: guessing via matching (0.6%, measured in 8.12) and the disclosure-request path (mailbox takeover E=3% × probability of not being canceled 50% = 1.5%, both of these my own placeholders). Total m = 2.1%. E is the proportion of password-reuse account takeovers where the same password also opens the registered mailbox. This design cannot lower it (it's the problem of the person's own mailbox being hijacked).

| Configuration | ≥0.1% | ≥1% | ≥10% | ≥50% | Everyone |
| --- | --- | --- | --- | --- | --- |
| Conventional (everything-visible implementation) | 56.5% | 35.4% | 14.3% | 13.9% | 13.9% |
| Proposal, m=2.1% | 3.6% | 0.64% | 0.45% | 0.38% | 0.38% |
| Proposal, E 3x (m=5.1%) | 13.1% | 0.71% | 0.45% | 0.38% | 0.38% |
| Proposal, no cancellation by the person (m=3.6%) | 8.3% | 0.67% | 0.46% | 0.39% | 0.39% |

**Conclusion.** At large proportions (1%+), moving m barely moves anything. Only small proportions (0.1%+) depend heavily on E (mailbox takeover, etc.) and whether cancellation happens. This part can't be reduced any further by this design — it's a problem of users reusing passwords.

**Open points.** Whether the legal deadline for responding to a disclosure request ("without delay") is compatible with a 48-hour wait needs legal confirmation. Downstream copies like tracking pages are counted under a separate path and are not included in this m. That logs and analytics tools carry no plaintext is a design assertion; confirming it in the implementation is still pending.

### 8.14 Disclosure-request wait time, and handling law and consent

**Policy (per feedback received).** The 48-hour wait, as part of the information defenses, is disclosed to users in advance and their consent is obtained. However, the design should not rely on consent alone.

**What was confirmed (checked via a summarization tool against sections 3-8-2 and 3-8-7 of the Personal Information Protection Commission's "General Rules" guideline — not a direct read of the original text).**

- A business may set its own intake method for disclosure requests (where to submit, the request format, how identity is verified, how a fee is collected). However, it must take care not to impose an undue burden on the person (Article 37, Paragraph 4 of the Act).
- A specific number of days for "without delay" was not found within what was read.
- The method of disclosure is, in principle, whatever method the person requested. Electromagnetic records, paper, downloading from a member site, etc., are given as examples.

**Judgment.** The wait time should, as a matter of principle, be documented in the published procedure as part of "the intake method (the identity-verification procedure)." Consent helps with explaining things to users and getting their understanding, but whether it can narrow a statutory right to request is a separate question — relying on consent alone seems weak to me. Shortening the wait with strong verification, and providing another channel (a counter or postal mail), makes it less likely to be seen as "an undue burden." Legal confirmation should be sought from a specialist (I am not a legal specialist).

**Reflected in the design (implemented).** The wait time is tied to "strength of verification." Strong verification (public personal authentication, an in-person ID check at a counter) gives 2 hours; weak verification (an email/SMS confirmation code) gives 48 hours. This extends the time-based-defense idea that a verified request need not wait. Verified: a strong-verification request arrives after 2 hours; a weak-verification one arrives after 48 hours. Since mailbox takeover (E) only affects weak verification, the larger the proportion of members using strong verification, the lower the disclosure-request share of m (1.5%) becomes.

**How consent might be obtained (draft).** At registration and in the published terms, state: ① the disclosure-request wait time and its reason (a safety verification period); ② notification via another channel and cancellation; ③ that strong verification or an in-person counter can shorten the wait; ④ the intake method (where to submit, how identity is verified). The wording should be worked out with a specialist.

### 8.15 Splitting the self-viewing exit / a write-only entrance (v12)

**(A) Splitting the self-viewing exit.** Members are hashed by an internal code into K groups, each with its own separate exit. Each exit still runs serialized at a fixed speed, as before. In the prototype (2,000 people, 4,000 views), the busiest exit's clock was 800 seconds at K=1, and 201 seconds at K=4. Throughput is 18,000 records/hour per exit, so overall it's K times that (72,000/hour at K=4). Asking about a member outside one's assigned group returns "invalid member ID."

- If one exit is breached, only its group's share (25.0% in the prototype) is exposed. This is favorable for estimates targeting a proportion of members.
- On the other hand, the attacker's extraction speed also increases with the number of breached exits. However, self-viewing's output is masked (phone: leading 3 and trailing 4 digits; address: down to municipality only), and per-member, per-source, and per-exit caps remain.
- In real operation, each exit would hold only its assigned group's share of the linker (the prototype shares a single vault across all of them).

**(B) A write-only entrance.** Changing contact info is split off into an entrance with no read permission. The vault only appends, the ledger is write-only, and the linker only replaces the relevant member's row. The entrance's only function is `change` — no read operation exists.

- Flow: re-authentication → intake → notify the old contact info (delegated by the exit, with the value never returned to the app) → a 48-hour wait → if not cancelled, the entrance writes.
- Verified: not written at 47 hours, written at 49 hours. The new phone number passes matching; the old one does not. A takeover-driven change was not written, because the real person cancelled it. Disclosure requests are refused for 30 days after the change. A phone number in a disconnected range is refused by the entrance. The old fragment remains in the vault as an orphan (swept as usual).

**Open issues / weaknesses.** If the entrance itself is breached, any member's contact info can be overwritten without a wait (it can't be read, but integrity is broken). The 30-day protection relies on the exit's own record, so it does not engage for an overwrite done through the entrance. As a countermeasure, consider having the exit remember a generation fingerprint of each member's contact-info fragments, to detect changes that bypassed the exit.

### 8.16 Detecting an overwrite of contact info that bypasses the exit (v13)

The exit holds, per member, a "fingerprint of the contact info (phone/address) fragments." The fingerprint is a hash, using a key known only to the exit, of the order of the linker's row (the set of vault entries and tokens). It never reads the values and never touches the vault, so there's no added cost.

- The fingerprint is updated after a legitimate change (registration, a write via the entrance). It is checked before matching, a disclosure request, or accepting a change request. If it has drifted, that member is treated the same as right after a change ("disclosure request refused for 30 days"), a warning goes to the audit log, and notification goes out via a separate channel.
- A periodic scan checks everyone. In the prototype, 20,000 people took 0.38 seconds.
- Verified: zero false alarms after legitimate changes. 3 people whose data was overwritten directly via the entrance were all caught by the scan. Caught members' disclosure requests are refused; unrelated members' requests are accepted.

**Limit.** This is detection, not prevention. If a disclosure request comes in right after an overwrite but before the scan runs, it's stopped by the pre-check instead. If both the exit and the entrance are breached, the fingerprint key is compromised too, and this hasn't been examined in detail.

### 8.17 Comparison with a strong conventional system (round 1, probability of a total breach)

Purpose: the "conventional" system used so far was a weak baseline — key near the app, many plaintext copies. Here, a "strong conventional system" — with field-level encryption (key in a separate KMS), role separation, app throttling, a masked dev environment, separately-keyed backups, and auditing — is compared using the same threat-path computation (keiro_conv.py). All figures are assumed.

Matched conditions: 1 million customers, the same detection median, an organizational common cause (0.0005), admin root (0.001), probability that a plaintext copy exists (0.002).

| Configuration | Full-breach probability (1 year, assumed) |
| --- | --- |
| Strong conventional (app throttle 100 rows/sec) | 4.29% |
| Strong conventional (throttle 10 rows/sec) | 0.82% |
| Strong conventional (same fixed speed as NattoDB, 5 rows/sec) | 0.415% |
| NattoDB (1,500 days to extract everything under the floor) | 0.386% |

**Result.** Looking at the probability of a total breach, when the same fixed speed is imposed on the strong conventional system, the gap is small (0.415% vs. 0.386%). Most of NattoDB's apparent advantage on this metric came not from fragmentation itself, but from "fixed speed and a cap at the exit." The conventional system's app-side path (app compromise AND a full dump going unnoticed) dominates, and dropping the throttle lowers it substantially. The remaining paths (DB theft AND the KMS, backups, admin root, development copies) are at the same level for both.

**Limits and interpretation.**

- This result shows that NattoDB's value can't be measured by "probability of a total breach" alone. It needs to be compared along other axes: ① the proportion of members affected (partial leaks); ② how much comes out when a single part is breached (if a KMS key leaks, the conventional system opens every field at once); ③ the amount of information held, and how often it is updated (the Chapter 0 principle); ④ the person-facing displays and documents.
- Even a conventional system, if continuously rate-limited separately from the app, would see this gap shrink further. On the other hand, whether a "5 rows/sec" limit is realistic for a real conventional system with batch processing and analytics needs confirmation. That this limit can be structurally enforced (only the exit can combine) is NattoDB's real difference — in a conventional system, "whoever holds the DB credentials" can bypass the throttle, and this isn't captured in the threat-path table (it's folded into admin root at the same probability).
- This round matched on "the same fixed speed" — a point favorable to NattoDB — and even so the gap was small. This result becomes the starting point for the next comparison (proportion of members, amount per part).

### 8.18 Comparison with a strong conventional system (round 2, number of independent management locations and common cause)

Context: in 8.17, imposing the same fixed speed made the gap small. Here, only "the number of management locations needed to assemble everything" (conventional: 2 — DB and KMS; NattoDB: 4 — vault, linker, ledger, lexicon) was isolated, and compared while varying the organizational common cause c (keiro_conv2.py). Shared conditions: admin root 0.001, exit-or-app compromise 0.05, fixed speed 5 rows/sec, each management location's compromise 0.03. All figures are assumed.

| Organizational common cause c | Conventional | NattoDB | Conventional + 1500-day floor | NattoDB + 1500-day floor |
| --- | --- | --- | --- | --- |
| 0 | 0.230% | 0.142% | 0.190% | 0.102% |
| 0.0005 | 0.280% | 0.192% | 0.240% | 0.152% |
| 0.002 | 0.430% | 0.342% | 0.390% | 0.302% |
| 0.01 | 1.228% | 1.141% | 1.188% | 1.101% |
| 0.03 | 3.223% | 3.138% | 3.184% | 3.099% |

**Result.** The absolute gap is roughly constant at about 0.09 points across every c. In relative terms: about 1.6x at c=0, about 1.25x at c=0.002, about 1.08x at c=0.01, and almost no difference at c=0.03. The benefit of more management locations is governed by "the probability c that the whole organization is breached at once," and it vanishes as c grows.

**Interpretation.**

- The benefit of NattoDB's "4 management locations" only shows up when they are truly independent — separate administrators, separate places, separate authentication. In a small/medium business where one administrator touches everything, c is large and the advantage nearly disappears.
- The distribution of member-proportion leaked (section 8.11) is governed by credential reuse and masking. A conventional system with the same masking and the same caps would get the same distribution. The difference only shows up in the tail of "everything."
- As far as probability alone goes, NattoDB's advantage is small here. I believe the real difference from a strong conventional system lies less in probability, and more in: ① only the exit can combine, so speed and caps are structurally enforced (in a conventional system, whoever holds DB credentials can bypass this); ② the principle of reducing the amount of information held and how often it's updated (Chapter 0); ③ having auditing and delegation built into the system's shape from the start. ①–③ are hard to measure with a probability model.
- What to measure next: as a design for "reasons to be chosen," operating cost, adoption effort, and the amount by which information held is reduced.

### 8.19 Testing from an attacker's perspective (the nattodb package, with criteria fixed in advance)

Four tests were run from an attacker's perspective on the new `nattodb` package. The procedure: write the criteria, record their SHA-256, implement, then test. The criteria were not adjusted to match results. The distributions, attacker model, and threshold values were all set by me, and the data is fictional. The number of people was 20,000 for #1–#3, and 2,000 fictional resumes for #4; three seeds (1–3) were used.

To be upfront about timing relative to the fixed criteria: for #1, the real run happened after the criteria were fixed, but an N=2,000 trial run had happened before that. For #3 and #4, a small-scale trial run happened after the criteria were fixed, followed by the real run.

| Test | Criterion | Result | Disposition |
| --- | --- | --- | --- |
| #1 Basics (phone, account, combination) | PREREGISTER.md | Phone: guessed successfully in 0.10–0.15% of 100 guesses (criterion ≤1%) — pass. Account: 0.92–1.01%, with seed 1 narrowly exceeding the 1% criterion — fail. Combination by storage order: 0–0.005% — pass. Name and address: restored 100% if both vault and linker are stolen | The account failure led to the #2 change |
| #2 Full-digit offset for bank accounts | PREREGISTER2.md | Account success rate 0.00–0.01% (criterion ≤0.1%) — pass. Ledger rows increased 14% | Adopted (reflected in PERSON) |
| #3 Replacement lexicon for name/address | PREREGISTER3.md | Proportion of names guessed: 25–28% at K=1, 12–13% at K=20, 5.5–6.0% at K=200 (missing the 5% criterion), 2.2–2.3% at K=2000 (matching the floor) | Optional part. Smallest K meeting the criterion is 2000. Not made the default |
| #4 Ingesting resumes (bundles) | PREREGISTER4.md | Reassembly 100%, zero original rows remaining in the main store, original retained on matching failure 100%, re-run after a mid-process stop matches the no-interruption case, 100% detection of format-breaking misreads. Bundle cross-referencing by someone who stole only the vault exceeded the criterion by 0.03 points for seed 1 — fail (seeds 2, 3 pass) | Optional part. Failing items are kept recorded as failures |

**What this shows**

- Protection concentrates on protecting the linker (and, if the replacement lexicon is added, the lexicon too). If both the vault and linker are stolen, name, address, and even bundles are restored 100%. This is a structural limit, confirmed in every test.
- Judged strictly by the letter of the criteria, #1's account (seed 1) and #4's bundle cross-referencing (seed 1) remain failures. For #4, recreating tokens afterward and measuring 17 times gave an average of 4.9%, within the criterion — but since this is a post hoc check, it doesn't count as meeting the criterion.
- Some predictions were wrong. Format-preserving misreads were predicted to have a 0% detection rate, but checking month, field order, and phone-number leading digits caught about 52%. Since the rest go undetected, a human-check process is still needed.
- The replacement lexicon becomes harder to read — for someone who stole only the vault and linker — as K grows. However, at K=2000, the lexicon grows to about 5x the number of people, growing to a size that needs protecting almost as much as the ledger.

**Limits**

- "Passed" is only relative to the attacker and distribution I set. Other attackers, skew in real data, and cross-referencing against public directories were not measured.
- Ingestion takes template-conforming strings as input. Real character recognition, broken-format documents, and matching multiple documents from the same person were not measured.
- Reading back ingested data goes through the exit, so the exit's fixed speed becomes the ceiling on ingestion speed (the test clock is virtual). The design for processing a large accumulated backlog is still undecided.
- The holding area contains the entire original document. During ingestion, the ingestion machine sees the whole document.
- There has been no third-party review, and no test at a scale of 1 million records.

## 9. Prototype verification results (v1–v7; v8–v13 are in Chapter 8 and the appendix)

All results are from fictional data (about 2,000 people); none have been verified against real data.

| Version | What was added | Main result |
| --- | --- | --- |
| v1 | A per-attribute vault, a linker, an exit (purpose, speed limit, audit log) | A single-record system extracts 2,000 records in 0.003 sec, but via the exit it's 18,000/hour, about 432,000/day. A single vault alone doesn't reveal the owner; sequential combination also fails (0/2,000) |
| v2 | Fragmenting name and address | Restoration 2,000/2,000. Share count: phone and account 100% unique; town name 0% |
| v3 | Fragmenting phone, account, date of birth | 0% unique as fragments (for both 2,000 and 20,000 people). Brute-force candidates for a phone number: 100 million |
| v4 | Erasing type, offsetting to disconnected values | Restoration 2,000/2,000. On theft, phone/account match the real one 0/2,000, date of birth 76/2,000. Zero occurrences of type-indicating words in the files |
| v5 | Deletion and offline inventory | Deleting 301 people left 6,321 orphans. After inventory, the remaining 1,700 restored, 0 mismatch with the list |
| Threat-path table | Breakthrough-probability computation | Chapter 8 |
| v6 | Output types (ticket/delegation), app caps, cumulative detection, two-person approval | 0 real phone numbers on the app side. Long-term extraction analysis in Chapter 5 |
| v7 | Searching by name | Found despite spelling variants. Probe detection: 400 → frozen at 30. Legitimate use: 55/60 hits, no freeze |

**Remaining leaks**: a phone number's leading "090" indicates its type, date of birth's year and month, and part of a name or address remain visible without offsetting. The disconnected range is a simulation and does not use data from a real unassigned range.

## 10. Limits and open issues

- **Unverified against real data**: everything is fictional data and assumed probabilities. Real-data share counts and real normal-usage volume (whether the cumulative-detection threshold should be 1% or 5%) are unconfirmed.
- **Disconnected ranges**: the unassigned ranges indicated by telecom carriers and financial institutions are needed. The prototype's 00–09 is a placeholder.
- **Remaining leaks**: a phone number's leading "090" indicates its type. The year/month of date of birth and fragments of name/address stay real until the inventory sweep.
- **Legal confirmation**: the relationship between orphan retention periods and the "erasure without delay" requirement of the personal-information protection law. Confirm with a lawyer or the Personal Information Protection Commission's guidance.
- **Only one cross-check perspective**: a cross-check from the perspective of insiders and the operational lifecycle is not yet done.
- **Scale of name search**: at 1 million records, a normalized search-key vault is needed. An app handling many prospects risks false freezing.
- **Building in time-based defense**: deferred since it directly affects responsiveness.
- **Concentration at the exit**: since the exit is the sole combination point, the exit host and its credentials are the biggest weak point (Chapter 8).
- **Status of related material**: the K1/K2 papers (read in full); time-mathematics (the interpretation set, layer separation and dimensional fidelity, multi-agent coordination, per-agent identity determination = a bundle of partitions, and the tm_memory code — read in full); Iron Chain (of 12 files, 5 read in full: the integrated architecture, the pure structural version, the final version, the κJSON specification, and the variable-input-unit version). Other supplementary material, the original docx/pdf, and the remaining 7 Iron Chain files are unread. Reflecting them in the design is left as a future task.

**Update (as of sections 8.5–8.18).** The three items above — "only one cross-check perspective," "building in time-based defense," and "scale of name search" — were addressed in sections 8.5–8.8. The following limits were newly added: the comparison with a strong conventional system is based on assumed numbers and fictional data, the probability gap is small, and it hasn't been confirmed on real data (sections 8.17–8.18). Also: the fingerprint only watches contact-info fields; automatic freezing on anomaly could be used as a denial-of-service attack; the actual breached scope when the exit is split has not been confirmed; and re-identification risk has not been measured (Applied volume, section 7).

## 11. Next tasks

This section is layered in three parts: the old list, the update as of sections 8.5–8.16, and what remains after that. Currently open are the "Update" items below (5 of them) plus section 7 of the Applied volume.

1. Re-cross-check the threat-path table from the perspective of insiders and the operational lifecycle.
2. Design the separation of the exit host and protection of its credentials (the most effective item).
3. Build time-based defense into the exit, and settle the trade-off with responsiveness.
4. Design a search-key vault and separate search for use cases handling prospects.
5. Measure share counts and normal usage volume under conditions close to real data, and decide the cumulative-detection threshold.
6. Build the definition of disconnected ranges from telecom carrier and financial institution information.
7. Get legal confirmation on the retention period for orphans.

**Update (as of sections 8.5–8.16).** Items 1–4 above, along with the disclosure-request wait, splitting the self-viewing exit, the write-only entrance, and detecting an overwrite that bypasses the exit, were all confirmed in prototype. The remainder is as follows (all still with assumed numbers and fictional data):

1. Hospital: implement a "working set" for inpatients (about 250 people, issued on admission, expired on discharge). Two layers of floor, and an emergency exception zone.
2. Decide where to set the floor under conditions close to real data (measuring share counts and normal usage volume). Build the definition of disconnected ranges from telecom carrier and financial institution information.
3. Get legal confirmation, with a specialist, on the orphan retention period and the disclosure-request wait (48 hours).
4. Notes: handling of share counts for rare diseases, the disconnected range for insurer numbers, managing replicas and always-on operation, the weakness of step-up verification (email/SIM takeover), checking that logs and analytics platforms retain no plaintext, downstream copies (e.g., tracking pages).
5. How to handle the fingerprint key if both the entrance and exit are breached.

## 12. The rebuilt core (natto_core)

The rebuilt core runs on only four things: Items (values that are not split any further), Links (the linker), Anchors (symbols attached on both sides), and retrieval by Purpose. Ingestion's decomposition is a part outside the core. The old prototype's ledger, offsetting, semantic defense, and search-key vault have not been carried over. The tests confirm structural properties — they are not an evaluation against attacks.

### 12.1 Structure

Spread sideways, split vertically. Personal information is split by meaning into fine-grained Items (a name into surname and given name; an address into country, region, prefecture, municipality, street number, building name; a phone number into area/middle/last segments; a bank account into institution, branch, account type, account number, and holder name), and placed across separate stores. Obtaining a row of adjacent numbers tells you nothing about what the numbers are.

| Store | What it holds | What it doesn't know |
| --- | --- | --- |
| Vault | Items (values) and Anchors | Whose value it is, what the value is |
| Linker | The binding between a person and Items, Anchors, type symbols | Values, names |
| Lexicon | The mapping between symbols and names (purpose names, type names) | (This is the only place that holds meaning) |

- **Anchors and Templates.** At ingest time, the purposes allowed for each kind of item are decided and attached as anchors on both sides. This becomes the scope of consent. Extra anchors can also be pre-attached.
- **Removal is immediate; addition waits.** Narrowing a purpose is immediate. An addition only takes effect after a wait (currently 7 days, a placeholder). This is so that use beyond the scope of consent cannot easily be granted after the fact.
- **The Persona scheme.** An external, per-person personal ID sits on the outside. Lookup-by-value matching (find) can only be used for permitted purposes (currently only P16).
- **Sensitive information.** Attached via the template like any other item. If consent isn't obtained, it is left blank (neither the item nor the link is created).
- **The purpose table.** The table of which purposes may use which items is a system overview diagram, held as a ModelDB (sqlite) that contains no personal information. Resume models B through E are bundled.

### 12.2 Parts, and where you get to choose

On top of the core, only what's needed is added. Parts that aren't needed are left off.

| Part | Content | Where you get to choose |
| --- | --- | --- |
| Exit speed and daily cap | A fixed time per record (default 0.2 sec), serialized. Once the daily cap is reached, not refused — made to wait until the next day. An empty result and a refusal both count as one record. Large data adds time scaled to its size | The per-record time, the daily cap, the bandwidth for large data |
| Ledger | An append-only, hash-chained record. Writes only the time, kind, purpose, who (self-reported), number of items returned, and success/failure — no ID and no value | Where the record is stored |
| Clocks | A machine clock, a timer-based elapsed-time clock, and a manually-advanced clock are read side by side. A discrepancy is recorded, but neither stopped nor corrected. Each clock's record is a separate file, and they hold each other's latest hash. A unified ledger is built only when requested; it carries only the clock values and hashes | Which clocks, how many; which one is returned; the tolerance for discrepancy; when the ledger is built |
| Wiring clocks to the core | When wired, the core's time is decided by the clock, and the caller cannot pass a time (doing so raises ValueError). When not wired, the caller passes it | Whether to wire it, and which clock |
| Storage for large data | Images, audio, and physical traits are kept whole in a separate store. The name is random; the content is the byte stream as-is. Only the filename goes into the vault's item | Which kinds go into storage |
| Revocation and Sweep | Revoking a purpose removes that purpose's anchor from the person's items. Items used only by that purpose remain as a fragment. Sweep removes fragments from the vault, linker, and storage (after overwriting them) | Whether to keep fragments or erase them immediately; the scope of Sweep (everyone or one person) and volume (all at once or by count) |
| ModelDB | Holds the purpose table in sqlite. Contains no personal information and can be published as-is. Not tied to any particular field | Freely compose items, purposes, and their associations |

### 12.3 Evaluation method

- Criteria are fixed at the top of each test's description before it is run, and are not changed after seeing the results. When they were changed, that fact is noted at the top of the test.
- A deliberately broken version (a mutant) is prepared for each test, to confirm the check actually fails on it. If the check doesn't hold up, it's fixed.
- All tests are run three times in a row. Even warnings about unclosed files are treated as errors and still made to pass.
- Examples where a check didn't hold up: part of the revocation-and-sweep check (it was comparing only one side, and was always true), the large-data storage's naming check (it was checking whether a string coincidentally appeared in a random byte sequence), and the ModelDB personal-information check (it mistook a word contained in an item's name for an actual personal value). In every case, only the way the check was written was fixed after the fact, and the fact that it was fixed is noted at the top of the test.
- All 166 tests (fictional data) pass. This confirms structural properties — it is not an evaluation against attacks.

### 12.4 Results

Model E (a resume model — 70 kinds of items, 44 purposes, 4 kinds of large data) was run with 100 people and 6,222 items. The data is fictional, made up by me.

| Item | Result |
| --- | --- |
| Retrieval for everyone × every purpose | Matched expectations exactly (down to the byte stream for large data) |
| Ingesting 100 people / retrieving everyone × 44 purposes | Retrieval covers everyone × every purpose; the result is the same whether or not a clock is wired (the time taken is not recorded until it is remeasured) |
| Computed time to extract via the exit (0.2 sec/record) | At 0.2 sec/record serialized, extracting every item (6,222) via the exit is estimated at about 1,248 seconds. Adding a daily cap stretches this further over more days |
| Revocation and Sweep | Revoking and sweeping for 100 people erases the fragments. The erased items' tokens and content do not remain in the raw bytes of the file (confirmed that they do remain if the overwrite step is skipped) |
| Clocks | Rewriting or truncating one record is caught when the ledger is built. Cutting off the tail of one record's file makes it mismatch the hash the other clocks were holding, and is caught |
| Time-based defense (core wired to a clock) | An addition cannot be retrieved until the wait elapses, and can once it has. With the core wired to a clock, the caller cannot pass a time |

**What becomes known if stolen** (the thief only reads the stolen files):

| Stolen | What becomes known |
| --- | --- |
| Vault only | All values are visible. Whose or what they are is unknown |
| Linker only | How many items each person holds is known. There are no values |
| Lexicon only | Just a list of names |
| Vault + Linker | Values can be reconstructed 100% by person and by type-symbol, even without the lexicon (the type is a nameless symbol) |
| Linker + Lexicon | Including sensitive types, who holds which type becomes 100% known (no values) |
| Vault + Lexicon | The names of the purposes usable per item become known. Cross-referencing with a published model table uniquely determines the type for 43% (2,649 / 6,222) of items — not tied to a person |
| Everything (including storage) | Every value of every person, with names attached, can be reconstructed in almost an instant (around 0.08 sec on this machine — real time, so it depends on the machine). The estimate if routed through the exit is about 1,248 seconds (6,222 × 0.2 sec, plus storage bytes). The exit does nothing against the theft of files |
| Storage only | The content is all visible. Filenames are random; whose or what they are is unknown |

### 12.5 What cannot be protected, and open issues

- If the vault and linker (and lexicon) are all stolen together, everything becomes known. What splitting protects is the binding.
- If the linker and lexicon are stolen, merely "holding" sensitive information reveals whose it is. How purposes are attached is also a marker of type (the 43% figure above).
- Exit speed and the cap slow down the legitimate path. They do nothing to someone stealing the files outright. The exit's wait is still a virtual clock and doesn't wait in real time.
- If only the chosen clock is spoofed, it goes through at the time (advancing it by 8 days falsely makes an addition take effect immediately). It's found when the ledger is built; if the tails of every record are cut off at the same point, it is not found.
- A face photo or voice recording identifies the person by its content itself. Separating storage does not prevent a person from being identified from the content. Sizes up to 5 MB were tested.
- Even for erased items, copies held by the machine or filesystem (journals, old SSD regions) cannot be erased.
- An operation to erase, by specification, "all of a given person's items" or "a given person's items of a given type" does not exist yet.
- The "who" in a record is self-reported by the caller. Since a Persona ID is not written into the record, "whose data was retrieved" cannot be traced.
- The 7-day wait, and every number, are placeholders. All test data was made up by me; there has been no third-party review yet.

### 12.6 Relationship to the old design

- Carried over: exit speed and daily cap, the hash-chained record, time-based defense (the wait for additions), retrieval by purpose, matching, sweeping orphans (rebuilt as revocation and Sweep).
- Changed: "fragmentation" became "splitting by meaning" plus Anchors (purpose symbols). Erasing type remains as the lexicon's symbols. The purpose table became ModelDB.
- Not carried over: the ledger (the offset for restoring the real value), value offsetting, semantic defense, the search-key vault, self-viewing, disclosure requests, the write-only entrance, ingestion, the trash bin, the gate, cold storage, backups, rekeying. These will be added as parts when needed.
- The threat-path table figures in Chapters 1–11 are from the old prototype and have not been remeasured against the rebuilt core.

## Appendix: file list

Working location: /home/claude/pii_sep/

| File | Content |
| --- | --- |
| pii_sep.py / run_demo.py | v1 Vault, linker, exit |
| pii_sep2.py / run_demo2.py | v2 Fragmenting name and address |
| pii_sep3.py / run_demo3.py | v3 Fragmenting phone, account, date of birth |
| pii_sep4.py / run_demo4.py | v4 Erasing type and offsetting |
| pii_sep5.py / offline_sweep.py / run_demo5.py | v5 Deletion and offline inventory |
| keiro_table.py / keiro_table2.py | Threat-path table, drafts 1 and 2 |
| pii_sep6.py / run_demo6.py | v6 Output type and cumulative detection |
| pii_sep7.py / run_demo7.py | v7 Searching by name |

**Additions (v8–v13).** pii_sep8.py: handles (app-scoped, TTL), downstream output types. pii_sep9.py: time-based defense, the wait queue. pii_sep10.py: the search-key vault. pii_sep11.py: self-viewing, matching, disclosure requests (wait varies with verification strength). pii_sep12.py: splitting the self-viewing exit, the write-only entrance. pii_sep13.py: detecting an overwrite that bypasses the exit. Threat-path tables: keiro_life.py (insiders), keiro_hosp.py (hospital), keiro_ec.py (an estimate targeting the proportion of members). Others: rekey_sweep.py (rekeying), run_demo9–13.py, run_search_scale*.py, run_prospect.py.

**The nattodb package (current implementation), and attacker-side testing.** Laid out in the working location's `nattodb/` as follows (distributed as a zip). Separate from the old pii_sep prototype, and kept around under its original name.

| Location | Content |
| --- | --- |
| nattodb/{schema, custodians, core, exit, sweep}.py | Basics: the schema (including bundles), vault/linker/ledger/lexicon, register/add/update/delete/restore, the exit, sweeping orphans |
| nattodb/parts/{trash, gate, dictionary, ingest}.py | Optional parts: trash bin, gate, replacement lexicon, ingestion (bundles and the holding area) |
| tests/ | 40 tests (fictional data) |
| attack/PREREGISTER.md – PREREGISTER4.md | Criteria documents (fixed before implementation, SHA-256 recorded) |
| attack/{gen, gen_resume, run_attacks, run_attacks2, run_attacks3, run_attacks4}.py | Generating fictional data, and testing from the attacker's side |
| attack/results*.json, posthoc_cj*.py | Results. Post hoc checks (outside the preregistered criteria) are named separately, with "posthoc" |

Note: self-viewing, disclosure requests, time-based defense, the floor, and overwrite detection, among other things that only exist in the old prototype, have not yet been ported to nattodb.
