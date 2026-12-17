# DR-038. PostgreSQL in place of SQLite

| | |
|---|---|
| Status | **Accepted** by the owner on 17 December 2026. The owner agreed to PostgreSQL on 16 December 2026 ("I am okay with PostgreSQL"); the details below were drafted by Claude the same day, revised on 17 December after two further rounds of outside review, and then accepted. FR-51 is applied in [01 Requirements](../01_requirements.md), version 2.1, and S40 in [04 Build plan](../04_build_plan.md), version 1.10 |
| Changes | [01 Requirements](../01_requirements.md) says in FR-51 what "gone" means, in version 2.1 (with [DR-037](DR-037-lost-answers-and-faults-found-later.md)). In [03 Design](../03_design/README.md), [data.md](../03_design/data.md) replaces DD-1, and its sections 2, 3 and 7 to 13 follow; so do the list of decisions in 03's README and the two notes on SQLite in [reuse.md](../03_design/reuse.md). The first decision of [DR-009](DR-009-data-decisions.md), SQLite, is replaced; its others stand. 02 names no database engine, and AD-20 follows in its next version. [04 Build plan](../04_build_plan.md) gains slice S40, before S35 |
| Raised by | An outside review, part 4, discussed with the owner on 16 December 2026 ([Guidelines](../guidelines.md), section 7). A second review of this draft, on 17 December, raised writers working at once, a backup that holds one moment, what deleting means, the way back from the move, and the tests. A third round asked that retries never hide a real fault, that a backup be checked before it is kept, and that copies made for the move follow the rules on deleting. Claude checked each against the code, and PostgreSQL's and GitHub's own pages were read on 17 December |

## Context

The store is kept in SQLite (DD-1): three database files, for matters, accounts and records, and one folder of files.
SQLite was chosen because NM runs on one computer (AD-19) and a very small team looks after it (D-3). It needs no server,
saves each change whole, lets both of NM's programs write safely, and copies itself while NM runs. What it cannot do is let
several machines write to one file, so DD-1 planned to move to a database server at the last of AD-20's steps, running more
workers.

The case for moving now rather than then:
- **Little is built on SQLite yet:** slice S2, the store and the records, and the accounts behind signing in (S39). A search
  of the code on 16 December 2026 found the shared database code used by nine files, 16 uses of features that only SQLite
  has, and about 106 lines of queries written in SQLite's own form; the second review counted about 1,200 lines in the
  shared database code and the matter store together. These figures are a floor, not a full count: the map of the code could
  not be reached on either day, so plain text search was used. Each slice built on SQLite adds to what must move later.
- **The separation of the three stores becomes the database's to enforce, as well as a test's.** Today a test checks that
  no code but the matter store's opens the matters file (data.md, section 6).
- **The way to more machines is open.** The other things a second machine needs remain to be designed
  ([Guidelines](../guidelines.md), section 6.4).

What it costs: one more program for the owner to install, update and watch; a server that can itself stop, which is a new
way for NM to be unavailable; and a server for every test that uses a store.

Three things SQLite gives today must be kept on purpose, because PostgreSQL does not give them by itself:
- **Writers take turns** (data.md, section 3). NM's code leans on this. Four steps number things by taking the largest number
  so far and adding one: a place in the line of turns, a message in a conversation, a passage and a dispute
  (`nm/matter_store/turns.py`, line 27; `conversation.py`, line 26; `labels.py`, lines 35 and 54). Others read, then write
  on what they read: claiming a turn, checking that a worker still holds its turn before saving its reply, finding a matter's
  open turn, saving a step once. With one writer at a time, nothing can come between the read and the write. PostgreSQL lets
  writers work at once, so two could take the same number, or both claim one turn.
- **What is read in one look is as it was at one moment** (`nm/shared/database.py`, line 116). PostgreSQL's usual setting
  lets each question within a look see changes saved meanwhile.
- **Deleting writes over what was deleted,** inside the database file (`database.py`, line 177). PostgreSQL leaves it in place
  until the space is used again.

And one thing the present design does not give either: **a backup that holds one moment.** Each night each of the three
files is copied in turn (data.md, section 8), so a restore could bring back a matter without the account that made it, if
both were made between two of the copies.

## Decision

1. **The engine.** PostgreSQL, at a supported version that the tests can match (point 7), installed on NM's computer as a
   Windows service, and fixed to one version like every outside package (AD-21). It listens only for programs on NM's own computer, never on the network.
   Its data folder sits outside OneDrive and outside AppData, for the reasons data.md section 2 gives. **The law library is
   not part of this.** Its stores are files that NM only reads, opened as now (`database.py`, `HeldFile`), and they stay as
   they are.
2. **One database, with three areas.** The matters, the accounts and the records each have an area of their own inside one
   database, and a login of their own, which can reach only its own area: the database refuses anything else. Only the
   matter store's code uses the matters login, and a test checks that no other code does, as it now checks for any other
   opening of the matters file. Every part runs inside NM's two programs, so the logins add a second lock to that test, not
   a wall between the parts. Nothing is changed in two areas in one step: where a step spans two stores, it orders them, as
   now (data.md, section 7).
3. **Locking does not change.** NM still locks matter content and personal details itself, with the store key (DD-2). The
   database never holds the key, and sees only what is locked.
4. **Writers working at once.** Every change is still a transaction, saved whole or not at all, and counted as saved only
   once it is on the disk (data.md, section 3). To keep "writers take turns" without rewriting each step, every write runs at
   PostgreSQL's strictest level, *serializable*, under which the outcome is as if the writes had gone one at a time. Even at
   that level, two writers that each take the largest number so far and add one can choose the same number, and PostgreSQL
   then reports a duplicate, not a clash between writers
   ([PostgreSQL's guide](https://www.postgresql.org/docs/current/mvcc-serialization-failure-handling.html), read on 17
   December 2026). So the database gives out the four numbers instead: a matter's messages, passages and disputes from
   counters kept on the matter and moved on in one step, as its change number already is (`nm/matter_store/shared.py`,
   line 128), and places in line from the database's own sequence. Only two refusals are then run again: a clash between
   writers, and two writers waiting on each other. NM runs the whole write again, from its first read, a few times within
   the same bound, and only then fails with `store.busy`. Any other refusal, a duplicate number among them, is a real fault,
   and is never run again. Running a write again is safe because no model or network call is ever made inside one
   (`database.py`, line 122). Every read runs on one snapshot (*repeatable read*), so that what is read in one look is as it
   was at one moment. The database's own rules refuse two rows with the same number, as a second guard. S40's tests set two
   writers against each other at every such step: numbering messages, passages and disputes; places in line; claiming,
   holding and renewing a turn; the same request sent twice; a message sent while a reply is saved; two changes to one
   account; a matter read while it changes; and a matter deleted while a turn works on it. How often a write is run again,
   and what that adds, is measured under load.
5. **Deleting.** A deleted matter is gone at once from every list and from everything NM opens, shows or uses: its rows are
   deleted at once, and its files by the clearing job. Within 30 days it is gone from every backup (FR-63). What PostgreSQL
   leaves on the disk until the space is used again, earlier versions of rows and the copies in its own log of changes, is
   locked, as a deleted paper's file already is until Windows reuses its space. Locking protects against a stolen disk or a
   copy sent by mistake. It does not protect against someone using the account NM runs under on the computer itself (data.md,
   section 4), who could in principle, with special tools, read what the disk still holds. PostgreSQL's log is kept only as
   long as its own recovery needs; if it is ever kept for restoring to a chosen moment, it is kept no longer than the backups.
   **01 says so.** FR-51 becomes: "The advocate can delete a matter. At once it leaves their list, and nothing in NM opens,
   shows or uses it again. Within 30 days its papers and work are gone from NM's stores and from every backup (OQ-19). Until
   the space is used again, pieces of it may remain on the disk, locked, so that a stolen disk or a copied file shows nothing
   of it. NM never deletes a matter otherwise: a matter is kept until the advocate deletes it or closes their account (FR-57;
   OQ-17, OQ-20)."
6. **A backup that holds one moment.** Each night PostgreSQL's own tool copies the one database, all three areas, as it was
   at one moment, while NM runs. The files folder is copied after it, and the list of deletions last. Every file is written
   before the row that names it, and never changed afterwards. So a file the copy names is in the package, unless it was
   deleted after the copy was made, and then the list of deletions holds what it belonged to; a file written after the copy
   is left over, and the restore removes it. **Before a backup is locked and kept, NM checks this:** every file the copy
   names is there, or belongs to something on the list of deletions. A backup that fails is not kept, and the owner is told
   (`store.backup_failed`). The package is locked with the backup key and sent as now (data.md, section 8). A restore
   installs PostgreSQL first, then loads the copy and the files, then applies the list of deletions. The restore drill checks
   the whole: every matter's account is there, every file a matter names is there, and nothing deleted has come back.
7. **Tests.** Every test that uses a store runs against a test server, on NM's computer and on GitHub's Windows test
   computer: that is more than the stores' own tests. The stand-ins that other parts are
   tested with are the stores' own code on a store that is thrown away (`standins/matter_store.py`; `database.py`,
   `InMemory`), so that they cannot drift from the real ones; they move to the test server too. So do the tests of NM as a
   whole (`tests/front_door/conftest.py`), and those that read the records file directly (`tests/gateway/conftest.py`;
   `tests/records/test_records.py`). The time they take is measured. The test that looks for a made-up phrase on the disk
   also searches PostgreSQL's data folder, which needs leave to read it. GitHub's test computer for `windows-latest` holds
   PostgreSQL 17, with its service stopped and switched off (GitHub's own list, read on 17 December 2026), so the tests'
   set-up starts it. Choosing 17 for NM's computer too keeps the two the same, and the set-up stops the tests if the server
   is any other version.
8. **The owner's steps.** Install PostgreSQL as a Windows service, and set the passwords of the server and of the three
   logins. NM keeps the logins' passwords as it keeps the store key: protected by Windows for the account NM runs under,
   with a copy in the owner's password manager. Claude never sees them, and writes the steps into the install guide.
9. **The move, rehearsed first.** nyaymalaw.in runs the code in the main folder, so the change is built and tested apart from
   it. The move is first rehearsed on a copy of the live store, until its checks pass. Then:
   1. NM is closed to users, so that nothing new is written;
   2. a fresh backup is taken;
   3. a written step copies everything the live store holds into PostgreSQL: the accounts, including the owner's, carried in
      under DR-031, and any registered since; the matters, with their list of deletions; and the records. It checks the copy:
      the same number of every kind of record on both sides, and NM's own check that the store key opens what is locked;
   4. NM restarts on the new store, and the owner signs in and opens saved work;
   5. only then is NM opened to users again.

   Until step 5, going back means restarting on the SQLite files, which nothing has changed, and nothing is lost. After it,
   new work exists only in PostgreSQL, so a fault is put right there, from its own backups, never by going back to the SQLite
   files. **Every copy made for the move counts as a backup** (FR-51, FR-63): the SQLite files, the copy the rehearsal used,
   and any backup taken for the move. None is kept longer than a backup is, so that a matter deleted after the move is gone
   from them in time too: the rehearsal's copy goes when the rehearsal ends, and the rest within 30 days of the move. Each is
   deleted on the owner's word, asked for in good time.
10. **When.** Slice S40, the store on PostgreSQL, joins Phase 1 before S35, which adds papers to the store. Accepting this
    record adds the slice to the plan; building it waits for the owner's word.

## What was not taken

| The other way | Why not |
|---|---|
| Keeping SQLite until a second machine is needed, as DD-1 planned | Every slice built on SQLite adds to the later move, and the separation of the stores stays with a test alone |
| Three databases, one for each of today's files, as the first draft of this record proposed | PostgreSQL's tool copies one database at one moment, so three would be copied at three moments, and a restore could bring back a matter without its account. Three areas with their own logins keep the stores apart as well, and an area can still be moved to a server of its own later. A change in two stores in one step, which one database would allow, stays ruled out |
| Changing each step that relies on one writer, so that it locks what it is about to change | More places to change, and one missed is a fault that shows only when two writers meet. The strictest level keeps the other steps as they are, and only the four that number things change, to numbers the database gives out; its cost, a write run again now and then, is measured |
| Running a write again whenever PostgreSQL reports a duplicate number | A duplicate can also be a real fault, which trying again would hide. Numbers the database gives out cannot collide, so a duplicate is always a fault to stop for |
| Keeping the stand-ins on SQLite, in memory | The stores' code would have to run on both engines, which behave differently when two write at once, so a test passed on one would prove nothing about the other |
| A database run by a cloud service | Locked matter content would be kept off NM's computer (AD-19), by a new processor (FR-35), and every read and write would cross the internet |
| PostgreSQL inside a container | One more layer to install and keep running on Windows 11 Home, with nothing gained on one computer |
| A key for each matter, destroyed when the matter is deleted, so that nothing left on the disk could be read | Already looked at and not proposed ([reuse.md](../03_design/reuse.md), section 6). Kept with the matters, such keys add nothing: whoever opens the store opens the keys, and in PostgreSQL a destroyed key would linger on the disk as the matter's rows do. Kept apart from the matters and out of the backups, losing the computer would lose every matter. It is looked at again if NM moves to hosted servers, where a key service can destroy a key for certain |

## Choices and consequences

- **One more thing to keep running.** The health check asks the server whether it answers. If it does not, NM says it is
  unavailable and the owner is emailed, under a new code in the one list ([shared.md](../03_design/shared.md), section 5).
- **Tests take longer, and every machine that runs them needs the test server,** wherever a store is used, the stand-ins
  included. The time is measured.
- **A write is now and then run again.** How often, and how long it adds, is measured under load (point 4).
- **What the move leaves behind is deleted in time,** under the same rule as a backup (point 9).
- **What "deleted" means is written down** in FR-51, so that nothing more is promised than is kept.
- **No paid model calls.** The move costs Claude's time, and the owner's steps under point 8.
- **What does not change:** the cards of the matter store and of records, the locking, and every part above the store.
- **The restore drill is done again** before NM is offered to users, timed against the day FR-62 allows. Installing
  PostgreSQL is now part of it, and so is checking that the restored NM is whole (point 6).
- **S2's test is run again:** a made-up phrase, sent in a matter, is found nowhere on the disk in readable form.

## For the next design pass

- data.md: DD-1 restated; its sections 2, 3 and 7 to 13 written for PostgreSQL; the code for a server that does not answer;
  and the rule that a file is written before the row that names it, and never changed.
- data.md: the counters and the sequence that give out numbers; which refusals are run again, and how many times; and the
  check before a backup is kept.
- The tests' set-up on GitHub starts PostgreSQL, makes a store of its own for the tests, and stops if the version differs from
  NM's computer.
- The code rule that no other part opens the matters file becomes: no other part uses the matters login.
- Whether changing a store's shape needs a login that the running programs do not hold, so that they cannot change it.
- Whether the logins can use Windows' own sign-in in place of passwords, which would spare the owner three of them.
- reuse.md: the agreed piece that puts a new database file in place whole no longer applies.
- The package NM uses to reach PostgreSQL is named, fixed to one version with why NM needs it (AD-21). The one most used from
  Python, psycopg, is proposed.
