# Beta release procedure

This project uses a clean-repository release boundary. The inherited
development checkout and its Git object database are never release inputs.

## Preconditions

- The exact candidate tree has passed the complete local test and verification
  suite.
- An independent R3 review has approved that immutable candidate.
- The user has approved the exact candidate revision.
- The existing public `prompt-assembly-tools/prompt-package-generator`
  repository, its clean neutral lineage, and an organization-managed role
  identity are available.
- Work begins in a fresh clone of the neutral public repository. An inherited
  or identity-bearing development checkout is never a release input.

## Clean history boundary

1. Clone the neutral public repository into a new empty directory. Do not copy
   `.git`, reflogs, ignored files, editor state, credentials, caches, generated
   receipts, build outputs, or development-only working directories from any
   other checkout.
2. Verify the clone's reachable history descends only from the approved clean
   Beta 1 root and that `origin` is the neutral organization repository.
3. Configure the branch and tag author to the approved organization-managed
   role identity. Do not use a contributor's personal name or address.
4. Commit only the approved candidate changes on a release branch descended
   from the verified public `main` revision.
5. Create the annotated tag for the approved release version only after all
   release checks and exact-revision approval pass.

The first Beta 1 publication began with one neutral root commit. Every later
release commit must descend from that clean root, contain only approved
release-candidate changes, and use the approved role identity. Every reachable
commit must remain in this clean lineage. Inherited commits or objects must
never be introduced.

Creating an orphan branch in the inherited checkout is insufficient: retained
objects, reflogs, configuration, and accidental ref publication can preserve
the old identity-bearing history.

## Required verification

After every explicitly approved correction and before each later push:

- confirm every reachable commit descends from the clean root commit, contains
  only approved release-candidate changes, and uses the approved role identity;
- confirm the reviewed release lineage has not been replaced or rewritten.

Before every push:

- confirm `git fsck --no-reflogs --unreachable` reports no inherited objects;
- confirm `git remote -v` contains only the neutral destination;
- scan every tracked file and path for personal identifiers, local paths,
  credentials, and secrets;
- build the wheel and verify its inventory, metadata, notices, and hashes;
- install the wheel in a clean environment and exercise every CLI command;
- run the complete test registry and all required release checks; and
- record the candidate tree, wheel, lock, SBOM, and test-evidence digests.

After every push, clone the repository into another new directory and repeat
the history, privacy, package, and test checks. Before release approval,
confirm the repository remains public but the candidate tag and release do not
yet exist. After approval and publication, repeat the checks without
authentication and confirm the release tag, notes, assets, and checksums are
publicly accessible.

## Publication gate

Do not create a GitHub release, publish a package, or push its release tag
without explicit user approval of the exact verified revision. Record the
approval, then verify the public repository and release without authentication.
Beta releases are distributed through GitHub and are not published to PyPI.
