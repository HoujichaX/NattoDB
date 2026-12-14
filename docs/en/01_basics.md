# NattoDB Basics

日本語版: [01_基礎編.md](../01_基礎編.md)

NattoDB (納豆データベース, "natto database") is a database that is like natto.

Natto goes bad if you leave it too long. Natto exists to be eaten while it's good.

## 0. Starting point: information is "for use"

Information is something you handle with a purpose, because you need it. Collecting it without meaning is a risk, and there's no need to check it without meaning either. Today's services tend to treat holding information, keeping it accurate, and keeping it up to date as unconditionally good things. But without a purpose for using it, there isn't even a need for it to be current. If your surname changes when you marry, you don't need to change the name on every account — you can change it when it actually causes trouble. Real-time accuracy is only needed in places like government offices or banks.

From this, we get five principles that all place the starting point of judgment on "purpose."

- **Collection**: collect it because you need to use it.
- **Retention**: keep it because you'll need to use it going forward.
- **Updating**: update it when the old information can no longer fulfill the purpose.
- **Combination**: link multiple pieces of information only when they're actually needed together.
- **Output**: hand over the information itself only when the information itself is needed. If the purpose is an action (sending a message, a delivery), perform the action on the person's behalf instead of handing over the information.

"Information one is allowed to access" and "information one needs to retrieve right now" are different things. Even when identity verification is correct, device theft and session hijacking still happen. Displaying a list creates a newly aggregated state of information. So, instead of displaying a phone number, the system answers only whether it matches; instead of showing the current address when changing it, it writes the new address without showing the current one. Fragmentation and the exit below, and matching, delegation, and time-based defense in the Applied volume, all follow from this same idea. Before asking how to protect information, ask why you're holding it in the first place.

## 1. The problem

Today, managing personal information is mostly done by bundling one person's data into a single record and protecting it with encryption. In this shape, if any one of the following happens — a single point is breached, an insider looks at it, or an output is too large — that single record contains everything. Protection concentrates on "not letting that one record be opened," and there is no structure to limit the damage once it is opened.

## 2. The idea

Rather than treating information as a single jumbled record, split it into fragments and place them in separate locations. When it's needed, assemble only the fragments a purpose requires, through a fixed exit.

1. **Split into fragments.** A name is split into surname and given name, an address by hierarchical level, a phone number or account number into groups of a few digits, and each kind of fragment is placed in its own, separate vault. A vault holds only values — it does not record whose they are.
2. **Place the binding somewhere separate.** The "linker" that binds which fragments belong to whom, the "ledger" that holds the offsets needed to restore the real value, and the "lexicon" that shows which vault holds which kind of fragment, are each placed in a separate location. Only the exit holds the lexicon.
3. **Hide the type too.** The names of vaults and items are randomized IDs; the meaning "this is a phone number" is known only at the exit.
4. **Make the values themselves disconnected from the real ones.** Numeric fragments are stored in a form that is shaped correctly but is not the real value. For example, the two digits right after a phone number's area code, or a bank branch number, are dropped into a range that does not actually exist. The offset needed to restore the real value lives only in the ledger. Even if one location alone is obtained, dialing it connects to nothing.
5. **Make the exit the sole point of combination.** Only the exit can assemble fragments. The exit decides which items can be output for each purpose, and emits them one record at a time, in series, at a fixed speed (e.g., 0.2 seconds — roughly 18,000 records per hour). It has a daily cap and a tamper-resistant audit log (hash-chained).
6. **Deletion only cuts the binding.** On a deletion request, the person's rows in the linker and the ledger are removed. The fragments in the vault are left behind as orphans (having lost their binding, the re-identification risk drops; this is not an absolute guarantee, since backups or residual data may still exist). Orphans are swept up in bulk offline every few months.
7. **Don't hand over meaning either (semantic defense).** Even if a symbol or value becomes known, what it refers to is not released to the outside. Meaning is confined to a small, local lexicon per purpose or organization, in a form disconnected from the outside, global world. Without the lexicon, a string of symbols can only be read statistically, which requires a large amount of data. So the amount any one lexicon is responsible for is kept small, and lexicons are swapped out over time. Even if you know something is a phone number, you don't know anything beyond that. Because it's a replacement rather than mere masking, the volume of data exchanged and stored can also end up smaller.

## 3. What changes

- Even if the vault alone, the linker alone, or the ledger alone leaks, nothing can be assembled.
- Because the exit has a speed and a cap, extracting a large volume takes time. For example, extracting 1 million people's worth of data with no cap, through a single exit, takes about 56 hours. During that time, there's an opportunity to notice.
- The strength of the protection is estimated using a threat-path table, which counts "how many paths need to be broken, and how many places on each, for everything to come together." Note that this estimate is based on assumed numbers and fictional data, and has not been measured against an actual operator's data. Compared with a strong conventional system under the same fixed speed limit, the difference in the probability of a full breach was small (covered in detail in the Applied volume). I think NattoDB's difference lies less in a lower probability and more in being able to structurally enforce the speed and the cap, and in the principle of reducing how much information is held.

## 4. Assumptions, and what cannot be protected

- **If both the exit and the person managing the exit's host are breached, this cannot protect against it.** The exit is the crux; protecting it is the most effective thing to do.
- **The speed is a cap, not an end in itself.** Slowing things down for its own sake is not the goal; it is set within a range that doesn't choke normal use.
- **The ranges used for disconnected values are placeholders in this prototype.** In practice, the unassigned ranges indicated by telecom carriers or financial institutions would be needed.
- **All prototype data is fictional, and all numbers are placeholders.** Nothing has been measured on real data.
- Compliance with laws (such as Japan's Act on the Protection of Personal Information) needs to be confirmed by a specialist.
- **A speed limit could also be applied to a conventional system.** Compared with a conventional system under the same fixed speed limit, the difference in the probability of a full breach was small. However, since the numbers being compared are all assumed and not measured on real data, even the size of that difference has not been verified.

## 5. The smallest working version (prototype)

A Python prototype (the nattodb package) runs items 1 through 6 of the Basics. It covers fragmentation, separating the bindings (vault, linker, ledger, lexicon), hiding the type, offsetting, the exit (purpose-based scoping, fixed speed, daily cap, hash-chained audit log), registration/update/deletion, and sweeping orphans. Tested against fictional customers, confirming: that looking at the vault or linker alone does not reveal who a person is; that the exit emits only the real values needed for a given purpose's items; and that on update and deletion, old fragments remain as orphans and are erased from the files by the sweep. Parts belonging to the Applied volume, such as the semantic lexicon, are not yet included.

## 6. Ingesting existing data (prototype)

The flow in this section is implemented as nattodb's ingestion part (parts/ingest.py), and was tested against template-conforming fictional resumes. It does not include real character recognition. The results are given at the end of this section.

Existing "jumbled" documents, like resumes and work histories (scanned images, PDF, Word, Excel, or a ZIP bundling them), need an entry point that lets them keep being used in current operations while also being cut into fragments and bundles for storage. The aim is to cut the document up before it ever becomes "one table with everything combined."

There are two entry points for ingestion.

- **An entry point that cuts existing data (build first):** receives documents already on hand and cuts them up. It doesn't change how the business operates, and it reduces what's already piled up, so the effect shows up quickly.
- **An entry point that organizes at the moment of input (build later):** receives data already split into fields from the moment a document is written or entered. It changes the form and the operation, so it takes more time.

The flow for the entry point that cuts existing data is as follows.

1. Receive: receive files placed somewhere like a scanner's output folder.
2. Read: for images, run character recognition and sort the result into fields (name, address, work history, etc.).
3. Cut: split into fields and bundles (a grouping such as one job history entry), and place the fragments and links into separate storage locations.
4. Discard: send the original file to a trash bin (with an expiry). Nothing is kept.
5. Restore: when needed, the exit produces and outputs a document that looks the same as the original.

What's missing from the Basics: a person may have many education or work history entries, and you need a way to bundle them — "this company name, period, and job title form one entry." Since the bundling itself is information that makes a person easy to identify, the bundle is kept only on the linker side.

Known weaknesses:

- Character recognition makes mistakes. Without deciding who checks the recognition results and where, errors become the record of truth.
- Free text, or parts that can't be sorted into fields, remain. A decision is needed on whether to discard the remainder or store it separately.
- At the moment of ingestion, the whole image is visible. This window can be shortened, but not reduced to zero.
- When batch-processing a large pile of accumulated files, there needs to be a way to handle a mid-process stop.
- If both the vault and the linker are stolen, the bundle is restored along with everything else (in this version's evaluation too, name and address were restored 100%).
- The problem of the same person's information being scattered across multiple staffing agencies cannot be fixed by one system alone. Minimizing your own share, and erasing it after an expiry, is as far as this foundation can go.

Test results (2,000 template-conforming fictional resumes × 3 seeds. The criteria were fixed before implementation):

| Item | Result |
| --- | --- |
| Reassembly into a document | 100% (criterion: 100%) |
| Original rows do not remain in the main store | 0 cases. The input folder is empty; the holding area is empty after expiry |
| Bundle restoration when both vault and linker are stolen | 100% (confirmation of a known limit) |
| On a matching failure, the original remains and nothing is logged | 100% |
| Mid-process stop and re-run (62–75 interruptions) | Result matches the no-interruption case |
| Detection of misreads that break the format | 100% |
| Detection of misreads that don't break the format | About 52% (the rest go undetected) |
| Bundle cross-referencing by someone who stole only the vault | Seed 1 exceeded the criterion by 0.03 points (fail); seeds 2 and 3 passed |

The cross-referencing attempt by someone who stole only the vault failed, going strictly by the letter of the criterion. Recreating tokens for the same documents afterward and measuring 17 times gave an average of 4.9%, within the criterion — but since this was a post hoc check, it does not count as meeting the criterion. The mechanism behind the leak has not been found.

For misreads that don't break the format, about half were caught by checking the month, the field order, and the leading digits of phone numbers, but the rest go undetected. An operational process (a human check) is needed.

Still unresolved:

- Reading back the ingested data for restoration goes through the exit, so the exit's fixed speed (0.2 sec/record) becomes the ceiling on ingestion speed. A large pile of accumulated files may need a read-back path that bypasses the exit, in which case there would be two combination points.
- The holding area contains the entire original document. It needs to be protected more strictly than the main store.
- Real character recognition, documents with broken formats, and matching multiple documents from the same person have not been measured.
- The distributions and the criteria were set by me. There has been no third-party review yet.

## 7. Applied volume (parts to add when needed)

For situations the Basics' ideas alone don't cover, the following parts are added. Details are in the corresponding sections of the separate document (the Design Document).

- **Hardening the exit**: handles, cumulative-use detection, time-based defense, a floor (how many people max), a search-key vault.
- **Operations**: backups, rekeying, separation of administrators, preparing for insiders.
- **For the person themselves**: self-viewing, matching, disclosure requests, a write-only entrance, detecting unauthorized overwrites.
- **Industry scenarios**: EC (e-commerce), hospitals.
- **Law**: consent, the wait for disclosure requests, the retention period for orphans.

## 8. The structure inside (the rebuilt core, natto_core)

Chapters 5–7 describe the old prototype (nattodb). This chapter describes the core rebuilt from scratch (natto_core). All data is fictional, and all numbers are placeholders.

**Spread sideways, split vertically.** Personal information is split by meaning into fine-grained Items, placed across three separate stores.

| Store | What it holds |
| --- | --- |
| Vault | Items (values) and Anchors. Holds neither who nor what a value is |
| Linker | The binding between a person and Items, Anchors, and type symbols. Holds no values |
| Lexicon | The mapping between symbols and names (purpose names, type names) |

- **Anchors and Templates.** At ingest time, the Purposes allowed for each kind of Item (the scope of consent) are decided, and attached as Anchors on both sides. Retrieval requires an Anchor for the same Purpose to be valid on both sides.
- **Removal is immediate, addition waits.** Narrowing a Purpose is immediate. An addition takes effect only after a wait (currently 7 days, a placeholder).
- **The Purpose table (ModelDB).** A table of which Purposes may use which Items. Since it contains no personal information, it can be published. Resume models B through E are bundled.
- **Parts.** Exit speed and daily cap, the Ledger (hash-chained), clocks and a unified ledger, storage for large data, revocation and Sweep. Only what's needed is attached. The places you get to choose are listed in the README's "Where you get to choose."

**If stolen.** Confirmed with Model E (100 people, 6,222 Items, fictional). If the vault alone, the linker alone, or the lexicon alone is stolen, whose value or what it is cannot be determined. If both the vault and the linker are stolen, values can be reconstructed by person and by type-symbol even without the lexicon. If the linker and the lexicon are stolen, it becomes known who holds which sensitive type. If everything is stolen, nearly everyone's everything can be reconstructed in almost an instant (around 0.08 seconds on this machine) — about 1,248 seconds if routed through the exit. In other words, the exit's speed does nothing against the theft of files. A detailed table is in Design Document section 12.4.

**What cannot be protected.** That everything becomes known if everything is stolen; that a face photo or a voice recording identifies the person by its content; that copies held by the machine or filesystem (journals, SSDs) cannot be erased; that if the chosen clock alone is spoofed, it goes through at the time. Details are in Design Document section 12.5.
