# 4. Keep the record as files in Git

**Decision.** Results are plain files, chained by SHA-256 and committed to a public
repository. There is no database.

**Why.** The record has to be checkable by people who do not trust us. Files can be downloaded
and re-hashed by anyone. A push to GitHub adds a timestamp from a third party.

**Cost.** A repository owner can still rewrite Git history. The chain shows that something
changed only to those who kept an older copy, so the final hash should also be posted
somewhere we do not control.
