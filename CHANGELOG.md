# Changelog

All notable project changes are recorded here. The project follows Semantic
Versioning and identifies prereleases with SemVer prerelease labels. The
SemVer prerelease labels are represented by their PEP 440 equivalents in
Python distribution metadata.

## [0.1.0-beta.2] - 2026-08-09

### Added

- A mandatory **Agent Collaboration and Review** contract in every
  code-related Prompt Package.
- Mode-aware target-root `AGENTS.md` handling: create or merge for
  `change_authorized`; inspect and report without editing for `review_only`.
- Requirements for shared evidence, read-only cross-agent inspection by
  default, non-overlapping write ownership, durable communication, and
  takeover-safe handoffs.
- Schema and regression checks that reject an omitted or weakened
  collaboration contract.

### Changed

- Bounded independent review to one reviewer per integrated revision and its
  correction cycle, with the same reviewer verifying corrections.
- Limited a second specialist reviewer to genuinely critical work or a
  recorded expertise gap; more than two reviewers now requires user approval.
- Advanced the authoritative code-quality policy to `1.0.0-beta.3`.
- Advanced the prerelease Prompt Package, channel-bundle, receipt, and expert
  decision identifiers to `0.1.0-beta.2`. Beta 2 intentionally fails closed
  on historical Beta 1 identifiers; the archived Beta 1 CLI remains available
  for Beta 1 packages.
- Adapted release gates to preserve the neutral public lineage for subsequent
  prereleases instead of repeating the first private-to-public transition.

### Preserved

- Exactly two Prompt Package artifacts: Markdown and JSON. Target-repository
  `AGENTS.md` is not part of the package.
- Provider-neutral, model-API-free operation, local deterministic validation,
  MIT licensing, and GitHub-only prerelease distribution.

## [0.1.0-beta.1] - 2026-07-28

Public beta availability: 2026-07-29.

### Added

- Four-expert, user-selected clarification and review workflow.
- Iterative, attributed clarification questionnaires and structured expert
  debate.
- Unanimous 4–0 revision voting with two-round user adjudication.
- Provider-neutral `promptgen` CLI for package initialization, validation,
  deterministic assembly, revision receipts, and atomic directory publication.
- Whole-component RFC 8785 validation through `VAL_CANONICAL_JSON`, plus Draft
  2020-12 validation of embedded runtime and tool schemas.
- Revision-bound external exceptions for `VAL_COMPLETION`,
  `VAL_INPUT_DIGEST`, and `VAL_TRACEABILITY` that can yield
  `passed_with_exceptions`; every structural and integrity check remains
  non-exceptionable.
- Publication against the bundled authoritative schema and policy, with
  variable resolution and exception evidence evaluated before publishing the
  exact two-file package.
- Single-source code-quality policy and centralized test-registry contract.
- Complete Clean Code Rules appended in `SEC_CODE_QUALITY` as the final section
  of every code-related prompt, with matching structured JSON content.
- Revision-bound SHA-256 evidence and validation receipts.
- Cross-platform Python 3.11–3.13 support target.

### Changed

- Reduced the delegated-agent ceiling to eight, excluding the root
  orchestrator.
- Replaced the separate misread-tester phase with final technical validation.
- Simplified coordination state to controls Beta 1 can genuinely enforce.
- Renamed the product to Prompt Package Generator.
- Changed the license for new versions to MIT.
- Preserved atomic publication cleanup while allowing interrupts to reach the
  CLI's standard exit-130 handler.
- Required explicit code-policy classification during package initialization
  with a concrete applicability reason, prohibited policy overrides and
  package-local substitutes, and advanced the policy contract to
  `1.0.0-beta.2`.
- Modernized Python packaging metadata to use the SPDX `MIT` expression and an
  explicit bundled license file.
- Published the first public GitHub beta from the clean, depersonalized,
  neutral-organization release repository after explicit user approval.

### Removed

- Five-expert panel requirements.
- Separate Phase-3 misread-tester context.
- Speculative trusted-control-plane and cryptographic coordination claims.
