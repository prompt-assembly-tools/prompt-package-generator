# Contributing

Prompt Package Generator is in public beta. Contributions are governed by the
repository's MIT License and current contribution controls.

## Before changing anything

1. State the intended outcome and affected requirements.
2. Classify the change as R1 Routine, R2 Material, or R3 Critical.
3. Record the approved scope, protected files, and source precedence.
4. Use role or context identifiers in project evidence; do not add personal
   names, private email addresses, machine-specific paths, credentials, or
   production data.

## Required change cycle

1. Produce the smallest coherent change.
2. Update or add traceable tests and test-registry entries.
3. Run the complete applicable validation suite.
4. Obtain fresh, read-only adversarial review from a context that did not
   implement the change.
5. Correct every finding or record a narrow user-approved exception.
6. Re-run affected checks after corrections.

Material corrections require re-review. A completion claim must identify the
exact commands, environment, exit status, and retained evidence.

## Documentation and policy

- Update `README.md` when user-facing behavior changes.
- Update `CHANGELOG.md` for release-relevant changes.
- Treat `policies/code-quality-policy.yaml` as the single source for the
  generated code-quality contract.
- Follow its complete `clean_code` standard for code changes, tests,
  configuration, infrastructure, migrations, and deployment artifacts.
- Do not manually maintain competing copies of generated policy content.
- Keep Prompt Package Markdown and JSON synchronized and traceable.

## Commit identity

The clean beta history uses neutral role-based authorship. Do not commit private
addresses or personalized attribution.
