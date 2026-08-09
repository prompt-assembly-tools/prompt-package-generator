# Supply-chain controls

Beta 2 uses a small set of complementary controls. Each control answers a
different question; none is treated as a substitute for independent review.

## Locked installation inputs

`requirements/runtime.lock` pins every resolved runtime dependency and records
all accepted distribution hashes. `requirements/bootstrap.lock` does the same
for the build/install front end used in CI. The authoritative CI order is:

```text
python -m pip install --require-hashes --no-deps -r requirements/bootstrap.lock
python -m pip install --require-hashes -r requirements/runtime.lock
python -m pip install --no-build-isolation --no-deps -e .
python -m pip check
python -m compileall -q src tests
python -m unittest discover -s tests -v
promptgen --help
```

The single runtime lock targets every supported CI environment: CPython 3.11,
3.12, and 3.13 on Linux, macOS, and Windows. The lock contains no conditional
versions. A successful job in the nine-cell matrix is the compatibility
evidence for that environment; producing the lock on one machine is not.

Hashes make an unexpected artifact fail installation. They do not show that
the expected artifact is bug-free, safe, or non-malicious. Instructions for
regeneration are in `requirements/README.md`.

## SBOM and notices

`supply-chain/runtime.cdx.json` is a reproducible CycloneDX 1.6 inventory of the
application, the complete runtime lock, declared licenses, and dependency
edges. It intentionally omits a generation timestamp and random serial number
so equivalent inputs produce equivalent bytes. Offline tests require the SBOM
component versions to match the runtime lock in both directions.

`THIRD_PARTY_NOTICES.md` provides the human-readable companion inventory.
License entries report upstream declarations; the license files and notices in
the installed distributions remain controlling.

## Source-integrity manifest

`supply-chain/source-provenance.json` records SHA-256 digests for release-control
inputs, the supported environment matrix, and the commands used to verify them.
Offline tests recalculate every listed digest.

The manifest is deliberately labelled as an unsigned source-integrity manifest.
It is not a SLSA provenance attestation, a signature, proof of builder identity,
or proof that a published artifact came from a particular CI run. A future
signed release pipeline can add those guarantees without changing the meaning
of this Beta 2 record.

## Advisory checks

CI runs the official `pip-audit` GitHub Action, pinned to a full commit, against
`requirements/runtime.lock`. It runs on pushes and pull requests and is also
scheduled weekly so newly published advisories can be detected without a source
change.

This is an online control. GitHub, the package index, and advisory services must
be reachable and current. Timeouts, service failures, or stale upstream data
cannot support a “no vulnerabilities” conclusion. CI must report an unavailable
or failed audit as incomplete/failing. The committed SBOM and offline integrity
tests detect local drift but cannot discover advisories published after the
last successful online query.

## Release use

The root `test-registry.yaml` retains the automated integrity checks and the
manual/release gates. A release reviewer should require:

1. all nine unit-test matrix jobs to pass from the exact release revision;
2. the online advisory job to complete successfully;
3. lock, SBOM, notice, and source-integrity-manifest agreement;
4. an independent review of dependency licenses and any reported advisories;
5. publication from a fresh clone of the verified, depersonalized public
   release repository described in `docs/BETA-2-SPEC.md`, with no candidate
   tag or release created before explicit exact-revision approval.

A local pass is evidence for the local environment only. It is not evidence for
the entire matrix or for the exact-revision public-release boundary.
