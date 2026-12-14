# NattoDB

日本語版: [README.md](README.md)

NattoDB (納豆データベース, "natto database") is a database that is like natto.
Natto goes bad if you leave it too long. Natto exists to be eaten while it's good.

Principle: **Information is for use.**

This is a "proposal." Use it if you find it interesting. Every value and number is fictional. All test data is made up.

## What this is for

A hub for handling personal information. People at companies and elsewhere who use personal information come here **with a purpose**, and receive only as much as that purpose needs.

- Spread sideways: personal information is broken down finely by meaning (a name into surname and given name; an address into country, region, prefecture, municipality, street number, and building name, and so on).
- Split vertically: the split-out values (Items) and the table that links Items to people (the Linker) are placed in separate stores. Looking at a single value tells you nothing about what it is.
- Anchors: symbols attached to both the Item side and the Link side. They are attached per Purpose, and a value can only be retrieved when the same Anchor is valid on both sides.

## Parts

The core consists of only the following three stores.

| Store | What it holds | What it doesn't know |
|---|---|---|
| Vault | Items (values) and Anchors | Whose value it is, what the value is |
| Linker | The binding between a person and their Items, Anchors | The value itself, names |
| Lexicon | The mapping between symbols and names | (This is the only place that holds meaning) |

On top of this, only the models and parts that are needed are added. Parts that aren't needed are left off.

- Core: Items, Links, Anchors, retrieval by Purpose (`core.py`)
- Persona: a stand-in ID corresponding to a person. Work-related information is kept on the Persona side (`persona.py`)
- Storage for large data: images, audio, physical traits. Stored whole in a separate place (`blob.py`)
- Exit speed and daily cap (`exit_rate.py`)
- Ledger: an append-only, hash-chained record (`audit.py`)
- Clocks: several clocks lined up side by side; discrepancies are recorded; a unified ledger is built only when called (`clocks.py`)
- Models: a table of Purposes and Items. Resumes B through E (`models.py`, `modelB_table.md`, etc.)
- ModelDB: holds a Purpose table as a database. Contains no personal information and can be published as-is. Usable in any field (`modeldb.py`, bundled as `models/`)

## ModelDB (a generic, defense-oriented database template)

Holds a Purpose table (which Purposes may use which Items — i.e., the scope of consent) as a sqlite database. The table has only four tables — `meta` / `items` / `purposes` / `uses` — and contains no personal values.

    from natto_core.modeldb import ModelDB
    with ModelDB("clinic.sqlite", "Clinic model") as m:
        m.add_item("C1", "Name"); m.add_item("C4", "Clinical notes", sensitive=True); m.add_item("C5", "X-ray image", blob=True)
        m.add_purpose("R3", "Clinical record"); m.allow("R3", ["C1", "C4"])
        problems = m.check()        # Returns inconsistencies (unused Items, Purposes with no Items, unknown ids, etc.) as text
        template, blob_kinds = m.template(), m.blob_kinds   # Can be passed directly to Natto and Persona

Related: the tables for Models B through E described in the design document (`modelB_table.md`, etc.) are bundled in this repository. However, the binary bodies of `models/model{B,C,D,E}.sqlite` are not bundled with the current publishing method (text-based push). You can rebuild them instantly in your own environment with the following command (the contents match the bundled tables such as `modelB_table.md`):

    python3 -m natto_core.modeldb build DIR

## Where you get to choose

NattoDB clearly separates the places where the person using it makes the decisions.

| Place | What is decided | Current implementation |
|---|---|---|
| How Items are split | How finely to split by meaning | The user decides via a table (`ITEMS`) |
| Purposes | What Purposes exist. Which Items each one uses | The user decides via a table (`PURPOSES`) |
| Template | At ingest time, which Anchor of which Purpose gets attached to which Item. This becomes **the scope of consent** | Built from the Purpose table (`template_from_need`). Extra Anchors can also be pre-attached |
| Wait time for adding | How many days until a newly attached Anchor takes effect | `WAIT` (currently 7 days, a placeholder) |
| Removing an Anchor | Narrows a Purpose. Takes effect immediately | `narrow` / `revoke` |
| Fragments after a revoke | Whether to keep or immediately erase Items (Fragments) that were used only by that Purpose | `revoke(erase=False)` (default; Fragments are kept) / `revoke(erase=True)` (that person's Fragments are erased immediately). Items also attached to other Purposes remain either way |
| Scope and volume of Sweep | When, whose data, and how many records to erase at a time | `sweep(ref=None, limit=None)`. Everyone or one person; all at once or a little at a time by count. Erased only when the user calls it |
| Sensitive information | Created only once consent is obtained. If not obtained, neither the Item nor the Link is created — left blank | Decided by whether or not it's placed on the Template |
| Identifier scheme | Whether to attach one ID to all data, or use a different scheme | Currently, one ID for everything (the Persona scheme) |
| Purposes that can look up a person from a value | Which ones are allowed for matching | `LOOKUP_PURPOSES` (currently one) |
| Kinds of large data | Which kinds get placed in a separate store | `Natto(..., blob_kinds=...)` |
| Exit speed | Wait per record | `per_record_sec` (currently 0.2 seconds) |
| Exit speed for large data | Wait scaled to size | `bytes_per_sec` |
| Daily cap | How many records may be retrieved per day | `daily_cap` (when exceeded, not refused — made to wait until the next day) |
| Where the Ledger is stored | Where the record is written | `audit_path` |
| Kinds of clocks | Which clocks, how many, in parallel | `SystemClock` / `TimerClock` / `ManualClock`. Parts can be added |
| Clock in use | Which clock's value is returned as the time | Can be reselected via `ClockSet.select` |
| Whether the core is wired to a clock | Whether the time is passed by the caller, or decided by the clock | `Natto(..., clock=ClockSet)`. When wired, the caller cannot pass a time (doing so raises ValueError). When not wired, the caller passes the time as before |
| Tolerance for discrepancy | How much drift counts as a discrepancy | `tolerance` (currently 1 second) |
| When to build the unified ledger | When the ledger gets built | Whenever the user calls `build_ledger`. The system itself has no cycle |
| Whether to attach parts | Whether to attach the exit, the record, clocks, storage | Optional |
| Retention policy | E.g., job applicants might be kept unsorted with an expiry date, and discarded wholesale when discarded | Decided operationally (not built into the code) |

## What this protects, and what it cannot

- It spreads sideways and splits vertically. Even if one value is stolen, you cannot tell what it is or whose it is.
- Removing an Anchor takes effect immediately. Adding one takes effect only after the wait. This is to prevent use beyond the scope of consent.
- What this cannot protect: if the Vault and the Linker (and the Lexicon) are all stolen together, everything becomes known. What splitting protects is the binding.
- If stolen (measured with Model E, 100 people, 6,222 Items; `tests/test_theft.py`):
  - Vault only: all values are visible, but whose or what they are is unknown. / Linker only: how many Items each person has is known, but there are no values. / Lexicon only: just a list of names.
  - Vault + Linker: even without the Lexicon, values can be reconstructed 100% by person and by type-symbol (the type is a nameless symbol).
  - Linker + Lexicon: including sensitive types, "who holds which type" becomes 100% known (no values).
  - Vault + Lexicon: the names of usable Purposes become known, and cross-referencing with a published model table uniquely determines the type of 43% of Items (not tied to a person).
  - All of them: every value of every person, with names attached, can be reconstructed in about 0.05 seconds. The same amount takes about 1,248 seconds through the exit. The exit does no good against outright theft.
- Images and voices identify the person by their content itself. Separating the storage does not prevent a person from being identified from the content.
- Erased Items are overwritten (blacked out) even within the Vault and Linker files, and storage files are zero-filled before deletion. Copies held by the machine or filesystem (journals, old SSD regions) cannot be erased.
- Exit speed and the daily cap slow down extraction. They do not stop it.
- If a single clock alone is spoofed, it goes through at the time. The discrepancy is recorded and found when the ledger is built. If every record is cut while aligned, it is not found.
- The "who" in a record is self-reported by the caller.

## What doesn't exist yet

- An operation to erase, by specification, "all of a given person's Items" or "a given person's Items of a given type" (what exists now is revoking a Purpose, and Sweeping Fragments).
- The exit's (ExitRate) wait is still a virtual clock. When a clock is wired in, the core's time is determined by the clock, but the exit's wait (ready_at) does not wait in real time. `sync()` can advance the exit's clock up to the clock's current time.
- Ingestion, dispatch, trash, cleanup, backup.
- The binary bodies of the ModelDB files (`models/model{B,C,D,E}.sqlite`) are not yet included in this repository. The table contents (`modelB_table.md`, etc.) are bundled, so you can rebuild the same data in your own environment with the command above.

## Running it

    cd natto_core && python3 -W error::ResourceWarning -m unittest discover -s tests

The tests confirm structural properties. They are not an evaluation against attacks. The criteria are written at the top of each test's description before it is run, and have not been changed after seeing the results (when they were changed, that fact is noted).
