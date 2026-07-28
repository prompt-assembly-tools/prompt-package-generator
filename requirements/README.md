# Reproducible dependency inputs

`bootstrap.lock` pins and hashes the CI installation front end. `runtime.lock`
pins and hashes the complete runtime dependency graph resolved from
`pyproject.toml`.

CI installs them in this order:

```text
python -m pip install --require-hashes --no-deps -r requirements/bootstrap.lock
python -m pip install --require-hashes -r requirements/runtime.lock
python -m pip install --no-build-isolation --no-deps -e .
```

The one runtime lock is intentionally used by every supported CI combination:
CPython 3.11, 3.12, and 3.13 on Linux, macOS, and Windows. Its pinned graph has
no environment-conditional package versions, and its hash sets include the
published artifacts for those environments. A matrix job is the authoritative
proof that a particular combination can install the lock; generating it on one
machine alone is not proof of all nine environments.

## Regeneration

Use Python 3.12 and `pip-tools==7.6.0`:

```text
python -m piptools compile requirements/bootstrap.in --allow-unsafe --generate-hashes --strip-extras --output-file requirements/bootstrap.lock
python -m piptools compile pyproject.toml --generate-hashes --strip-extras --output-file requirements/runtime.lock
```

Normalize the generated comments so they contain repository-relative commands
only. Never commit a generator's machine-local path. Then regenerate the SBOM
and source-integrity manifest, run all offline supply-chain tests, and let the
full CI matrix prove install compatibility.

## Security boundary

Hashes protect installation against artifacts whose bytes do not match the
reviewed lock. They do not establish that a dependency is defect-free or
non-malicious. The committed SBOM and offline tests detect repository drift but
cannot know about advisories published after the last online query.

The dedicated CI advisory job uses the official `pip-audit` action pinned to a
full commit. That job requires GitHub and advisory-service network access.
Service unavailability is reported as a failed/incomplete advisory check, never
as evidence that no vulnerabilities exist.
