# Beta release procedure

This project uses a clean-repository release boundary. The inherited
development checkout and its Git object database are never release inputs.

## Preconditions

- The exact candidate tree has passed the complete local test and verification
  suite.
- An independent R3 review has approved that immutable candidate.
- The user has approved the exact candidate revision.
- A neutral GitHub organization, organization-managed role identity, and an
  empty repository named `prompt-package-generator` are available. The
  repository remains private through verification and until explicit public
  release approval.
- The inherited repository has been made private as an immediate containment
  measure.

## Clean history boundary

1. Export only the approved candidate files. Do not copy `.git`, reflogs,
   ignored files, editor state, credentials, caches, generated receipts, build
   outputs, or development-only working directories.
2. Initialize a new repository in a new empty directory.
3. Configure the commit author to the approved organization-managed role
   identity. Do not use a contributor's personal name or address.
4. Create one root commit containing the approved candidate tree.
5. Create the annotated `v0.1.0-beta.1` tag only after all release checks pass.
6. Add only the neutral-organization remote.

The first publication must begin with exactly the single neutral root commit
described above. After that first push, a release candidate may contain
additional commits only when every additional commit is explicitly approved,
descends from the clean root commit, contains only approved release-candidate
changes, and uses the approved role identity. Every reachable commit must
remain in this clean lineage. Inherited commits or objects must never be
introduced.

Creating an orphan branch in the inherited checkout is insufficient: retained
objects, reflogs, configuration, and accidental ref publication can preserve
the old identity-bearing history.

## Required verification

Before the first push:

- confirm `git log --all` contains only the clean root commit and approved
  role identity.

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
the history, privacy, package, and test checks. Before public-release approval,
confirm through GitHub repository settings that visibility remains `private`.
After approval and publication, repeat the checks from the public repository
and confirm the release tag, notes, assets, and checksums are publicly
accessible.

## Publication gate

Do not create a GitHub release, publish a package, or make the repository public
without a separate explicit user approval of the exact verified revision.
Record the approval, then verify the public repository and release from an
unauthenticated perspective. Beta 1 is released through GitHub and is not
published to PyPI.
