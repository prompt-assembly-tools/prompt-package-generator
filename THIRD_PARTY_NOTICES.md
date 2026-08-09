# Third-party notices

Prompt Package Generator's resolved Beta 2 runtime dependency set is recorded
below. Versions come from `requirements/runtime.lock`; the machine-readable
component and dependency graph is `supply-chain/runtime.cdx.json`.

| Package | Resolved version | Relationship | Declared license |
|---|---:|---|---|
| `arrow` | 1.4.0 | Transitive | Apache-2.0 |
| `attrs` | 26.1.0 | Transitive | MIT |
| `fqdn` | 1.5.1 | Transitive | MPL-2.0 |
| `idna` | 3.18 | Transitive | BSD-3-Clause |
| `isoduration` | 20.11.0 | Transitive | ISC |
| `jsonpointer` | 3.1.1 | Transitive | BSD-3-Clause |
| `jsonschema` | 4.26.0 | Direct | MIT |
| `jsonschema-specifications` | 2025.9.1 | Transitive | MIT |
| `lark` | 1.3.1 | Transitive | MIT |
| `python-dateutil` | 2.9.0.post0 | Transitive | Apache-2.0 OR BSD-3-Clause |
| `PyYAML` | 6.0.3 | Direct | MIT |
| `referencing` | 0.37.0 | Transitive | MIT |
| `rfc3339-validator` | 0.1.4 | Transitive | MIT |
| `rfc3986-validator` | 0.1.1 | Transitive | MIT |
| `rfc3987-syntax` | 1.1.0 | Transitive | MIT |
| `rfc8785` | 0.1.4 | Direct | Apache-2.0 |
| `rpds-py` | 2026.6.3 | Transitive | MIT |
| `six` | 1.17.0 | Transitive | MIT |
| `typing-extensions` | 4.16.0 | Transitive | PSF-2.0 |
| `tzdata` | 2026.3 | Transitive | Apache-2.0 |
| `uri-template` | 1.3.0 | Transitive | MIT |
| `webcolors` | 25.10.0 | Transitive | BSD-3-Clause |

These packages are installed separately by Python packaging tools and are not
vendored into this repository. This inventory is a convenience notice, not a
substitute for the controlling license text and notices shipped in each
distribution.

The project requests `jsonschema`'s `format-nongpl` extra. This selects the
non-GPL format-validation dependency set declared by that package; it is not a
claim about dependencies outside the resolved lock.

Build-front-end packages used by CI are separately pinned in
`requirements/bootstrap.lock`. They are installation tooling rather than
runtime components, so they are not represented as application runtime
dependencies in this notice or runtime SBOM.

Dependency hashes establish artifact-byte integrity against the committed lock.
They do not prove that a package is defect-free or non-malicious. The scheduled
CI advisory audit needs network access and current advisory-service data; an
unavailable service is an incomplete/failed check, not evidence of zero known
vulnerabilities. See `docs/SUPPLY_CHAIN.md` for the full control boundary.
