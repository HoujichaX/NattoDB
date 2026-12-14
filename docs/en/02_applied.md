# NattoDB Applied

日本語版: [02_応用編.md](../02_応用編.md)

A list of parts to add for situations that the Basics volume's ideas alone don't cover. It's structured as "when you have this kind of problem → add this part." Section numbers refer to those in the Design Document (NattoDB Design Document). All numbers are placeholders; all data is fictional.

How to read the status: **Confirmed in prototype** means run and checked against fictional data. **Estimate only** means it's gone as far as an estimate or a discussion. **Not started** means it remains an open task.

Note: parts marked "Confirmed in prototype" were confirmed using the old prototype code, from before the core was rebuilt. Some of them (exit speed and cap, the ledger, clocks and the unified ledger, storage for large data, revocation and Sweep) have been built into the rebuilt core, natto_core, and tested (see "Parts implemented in the rebuilt core" below). The old nattodb package does not yet include these parts.

## 1. Protecting the exit

| Problem | Part to add | Design doc | Status |
| --- | --- | --- | --- |
| Large-scale extraction | Daily cap, a floor (how many people within 30 days), cumulative-use detection, two-person approval, freezing | Early ch. 8 | Confirmed in prototype |
| Extracted values get reused | Handles (app-scoped, time-limited), output types (ticket, delegation) | Early ch. 8 | Confirmed in prototype |
| Noticing a theft takes too long | Time-based defense (a wait before output), automatic freeze on anomaly | 8.7 | Confirmed in prototype |
| Wanting to search by name, etc. | A search-key vault (holds no values, looked up only by hash) | 8.8 | Confirmed in prototype (about 0.14 sec for 1 million people) |
| Prospect searches get frozen | Separate prospects into a different bank | 8.8 | Confirmed in prototype |

## 2. Not creating gaps in operations

| Problem | Part to add | Design doc | Status |
| --- | --- | --- | --- |
| A single administrator can touch everything | Separation of administrators (daily account is backup-only; root is separate), emailing the audit log's head hash | 8.5, 8.6 | Confirmed in prototype |
| Old credentials left over after handover | Credential inventory, protecting exit credentials | 8.5, 8.6 | Estimate only |
| Leakage from backups | Linker/ledger and vault on separate media, cutting generations off with rekeying | 8.6, 8.7 | Confirmed in prototype |
| Data leaked at different times later gets linked together | Reassigning random IDs and codes at every sweep | 8.6, 8.7 | Confirmed in prototype |
| Losing the lexicon makes restoration impossible | Keep the lexicon on paper or separate media, at the same location | 8.6 | Estimate only |

## 3. The parts the person themselves uses

| Problem | Part to add | Design doc | Status |
| --- | --- | --- | --- |
| The person wants to see their own information | Self-viewing (phone and address partially masked), matching (no full display) | 8.12 | Confirmed in prototype |
| Documents or disclosure requests reveal everything | Documents carry minimal fields; disclosure requests require re-authentication, a wait, notification via a separate channel, cancellation, 30 days after a contact-info change | 8.13, 8.14 | Confirmed in prototype |
| Wanting to fix contact info | A write-only entrance (cannot be read back), a wait, notification to the old contact info | 8.15 | Confirmed in prototype |
| An entrance gets breached and contact info is rewritten | The exit holds a fingerprint of the contact info and detects drift | 8.16 | Confirmed in prototype (detection only) |
| Self-viewing can't keep up with load | Split the exit by assigned group (even if breached, only 1/K of the group is exposed) | 8.15 | Confirmed in prototype |
| Wanting to know where and for what one's own information is used | A mechanism letting the person see a list themselves | — | Not started |

## 4. Assumptions by industry

| Scenario | Estimate / design | Design doc | Status |
| --- | --- | --- | --- |
| EC (e-commerce, 1 million members) | An estimate targeted at the proportion of members; apply the floor only to the CS desk; mass mailings require two-person approval and a wait | 8.10, 8.11 | Estimate only |
| Hospital (a system connected to the outside) | Two layers of floor, clinical-relationship exceptions, an emergency exception, the chart body kept in a separate system | 8.9 | Estimate only |
| Hospital ward | A working set for inpatients (about 250 people, issued on admission, expired on discharge) | 8.9 | Not started |

## 5. Law and consent

| Point | Current thinking | Design doc | Status |
| --- | --- | --- | --- |
| The wait for disclosure requests (48 hours) and "without delay" | Publish it as part of the intake procedure; 2 hours with strong verification; also provide a separate channel. Legal confirmation left to a specialist | 8.14 | Estimate only |
| Retention period for orphans | Legal confirmation needed | — | Not started |
| How consent is obtained | Document the wait time and its reason, notification and cancellation, how to shorten it, and the intake method | 8.14 | Estimate only |

## 6. How to choose retention and disposal

The retention period, and how data is kept, vary by where it's used (hospital, EC, etc.) and by law. The system does not fix a period; it only provides the selectable forms. A hospital's chart may still be needed even after the retention period, if the patient is still alive, or may become needed years later in a lawsuit. Data left dormant is needed on one hand, but holding it at all becomes a risk on the other.

| Problem | Part to add | Design doc | Status |
| --- | --- | --- | --- |
| Want to delete, but need to prepare for accidental deletion or a mandated retention period | Flow (time-limited): the cut binding is placed in a standalone trash bin. Linker rows and ledger rows are placed in separate locations, and truly deleted once the expiry arrives | — | Implemented and tested in nattodb (fictional data) |
| Flowed data, or long-term storage, could be opened too casually | Gate: request → wait → (if needed, multi-person approval) → open. Reason required, cancellation, expiry, hash-chained log, notification. An optional part whose weight can be adjusted by configuration | — | Implemented and tested in nattodb (bypass must be prevented operationally) |
| May be needed in the future (e.g., litigation) even past the retention period | Cold storage: kept dismantled, offline, in a place not normally opened. Opened by setting the gate heavy. "Reason for holding" and a "review date" are recorded per unit | — | Estimate only |
| Holding cold storage is itself a risk | On the review date, choose again among "delete," "flow," or "keep in cold storage" | — | Estimate only |
| Forced disclosure under litigation or investigation | A forced-disclosure entrance: document verification, approval, and the strictest possible record of what was opened. Kept separate from the normal exit | — | Estimate only |

The relationship with law (reconciling the duty to retain and the duty to delete, procedures for forced disclosure) needs confirmation from a specialist.

The optional parts of this volume that are in `nattodb`, and their test status (all fictional data; detailed criteria and results are in Design Document section 8.19):

- **Replacement lexicon:** stores names and addresses replaced with symbols. Confirmed in prototype. The smallest K that meets the criterion is 2000, at which point the lexicon has about 5 times as many rows as there are people. If the lexicon is stolen, it is restored 100%, so the lexicon needs to be protected separately. Not made the default.
- **Ingestion (bundles):** existing documents like resumes are cut into fragments and bundles for storage, and the original is moved to a holding area once it can be matched. Confirmed in prototype. However, bundle cross-referencing by someone who stole only the vault failed for seed 1, by the letter of the criterion. Real character recognition, broken-format documents, and record linkage have not been started.
- **Read-back speed:** since reading back ingested data goes through the exit, the exit's fixed speed becomes the ceiling on ingestion speed. Handling a large accumulated pile has not yet been decided.

## 7. What's still undecided

- The definition of the disconnected number ranges (requires information from telecom carriers and financial institutions).
- Where to set the floor (needs measurement under conditions closer to real data).
- How to handle the fingerprint key if both the exit and entrance are breached.
- Handling of fragments where few people share the same value, such as rare diseases, and the disconnected range for insurer numbers.
- Checking that logs and analytics platforms hold no plaintext residue, and downstream copies (such as tracking pages).
- Weaknesses in step-up verification against email or SIM hijacking.
- The comparison with a strong conventional system is based on assumed numbers and fictional data. The difference in the probability of a full breach was small, but this hasn't been confirmed on real data.
- The fingerprint only watches the linker's contact-info fields. Rewrites to the vault or the ledger cannot be detected.
- Automatic freezing on anomaly could be used as a denial-of-service attack if triggered deliberately.
- Even with the exit split by assigned group, the prototype still shares a single vault. Whether the actually-breached scope really divides by group has not been confirmed.
- Quantifying re-identification risk, testing at a scale of 1 million records under normal operation, failure, and recovery, and third-party review.

## 8. Parts implemented in the rebuilt core

On top of the rebuilt core (natto_core), the following parts have been implemented and confirmed with 166 tests (fictional data). All of them are optional. Numbers are placeholders.

| Part | Content | Status |
| --- | --- | --- |
| Anchors and Templates | Holds the scope of consent as symbols on both the Item and Link sides | Implemented and tested in natto_core |
| Wait for additions | Removal is immediate, addition waits (7 days, placeholder) | Implemented and tested in natto_core |
| Persona and matching | An external personal ID. Matching is allowed only for permitted purposes | Implemented and tested in natto_core |
| Exit speed and daily cap | A fixed time per record. At the cap, not refused — made to wait until the next day. The wait uses a virtual clock | Implemented and tested in natto_core |
| Ledger | A hash-chained, append-only record | Implemented and tested in natto_core |
| Clocks and unified ledger | Multiple clocks read in parallel, discrepancies recorded. They hold each other's hashes. The ledger is built only when requested | Implemented and tested in natto_core |
| Wiring a clock to the core | Once wired, the caller cannot pass a time | Implemented and tested in natto_core |
| Storage for large data | Images, audio, etc. kept whole in a separate store | Implemented and tested in natto_core |
| Revocation and Sweep | Revoking a purpose leaves fragments, and Sweep erases them. Whether to keep them or erase them immediately is selectable | Implemented and tested in natto_core |
| ModelDB | Holds the purpose table in sqlite. Can be published | Implemented and tested in natto_core |

Still undecided, or not protected (rebuilt core):

- An operation to delete, by specification, "all of a given person's Items" or "a given person's Items of a given type" does not exist yet.
- The exit's wait uses a virtual clock and does not wait in real time.
- If only the chosen clock is spoofed, it goes through at the time, and is only found when the ledger is built. If all records are cut at the same point, it is not found.
- How Purposes are attached acts as a marker of type (43% of Items in Model E). If the linker and lexicon are stolen, the holders of sensitive types become known.
- The exit's speed does nothing against the theft of files.
