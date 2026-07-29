# Prompt Package Generator — Beta 1 specification

Status: approved implementation baseline
Target release: `0.1.0-beta.1` (SemVer)
Python distribution version: `0.1.0b1` (PEP 440; the same release)

## Product outcome

Beta 1 turns an unstructured user request into one fully specified, AI-focused
Prompt Package. A package contains exactly two synchronized artifacts:
`<prompt-id>.md` and `<prompt-id>.json`.

Beta 1 is a hybrid:

- a complete conversational protocol operated by an AI environment with true
  independent agent contexts; and
- a provider-neutral Python CLI that scaffolds, validates, deterministically
  assembles, receipts, and atomically publishes Prompt Packages.

The CLI does not call model APIs in Beta 1.

## Approved conversational workflow

1. Accept the raw user request and approved supporting sources.
2. Propose ten relevant expert perspectives. The user selects four.
3. Reuse those same four experts for clarification, debate, revision review,
   and voting.
4. Each expert first works in a separate context and independently identifies
   ambiguity, contradictions, hidden assumptions, missing context, unsafe
   interpretations, failure modes, and undefined success criteria.
5. Present one deduplicated clarification questionnaire. Tag each question with
   the expert perspectives that raised it and show material disagreements
   separately. Do not expose private chain-of-thought.
6. Repeat expert questions and user answers until no material ambiguity remains
   and the user approves the requirements.
7. After the independent pass, give the four experts anonymized structured
   findings and conduct a structured, orchestrator-mediated debate.
8. Maintain the six-category Input Digest Register throughout:
   facts/goals/non-negotiable requirements; domain framing; environment and
   execution context; examples; prohibited behavior; and required checks or
   reasoning steps.
9. Draft and validate the Markdown and JSON components together.
10. The same four experts review and vote on the exact evidence-bound revision.
    Advancement normally requires a unanimous 4–0 vote.
11. Allow two revision-and-vote rounds. If the second vote is not unanimous,
    send every unresolved objection and the exact reviewed revision to the user
    for adjudication.
12. User adjudication may accept an exact reviewed revision. A substantive
    user-directed change creates a new revision and returns to the same four
    experts for another vote.
13. Do not run a separate Phase-3 misread-tester agent.
14. Run final technical validation, then require explicit user approval before
    saving or publishing the two artifacts atomically.

## Fully specified completion standard

A Prompt Package is final only when:

- no material `UNKNOWN`, `UNRESOLVED`, or `DECISION_REQUIRED` entries remain;
- every retained assumption is explicitly user-approved;
- every requirement is traced into Markdown, JSON, deterministic assembly, and
  validation;
- the complete JSON component passes `VAL_CANONICAL_JSON` and is representable
  by RFC 8785;
- `VAL_COMPLETION`, `VAL_INPUT_DIGEST`, and `VAL_TRACEABILITY` pass or have a
  narrow, documented, user-approved exception;
- every other mandatory check passes without exception;
- the exact revision has a unanimous 4–0 expert vote or an exact-revision user
  adjudication; and
- the user gives final approval.

## Agent and change-control rules

- Only the root orchestrator may create delegated contexts.
- At most eight delegated agents may be active simultaneously. The root does
  not count toward this ceiling, so the maximum active total is nine.
- Keep an active-agent register, persistent work queues, atomic slot
  reservation and release, bounded retry/checkpoint rules, and evidence-backed
  completion.
- Preserve SHA-256 content/revision identifiers and revision-bound validation
  receipts.
- Use R1 Routine, R2 Material, and R3 Critical risk classification.
- Remove requirements for speculative trusted control planes or cryptographic
  coordination enforcement that Beta 1 cannot genuinely provide.

## Code-related Prompt Packages

The complete code-quality policy applies when a prompt authorizes changes to
source code, tests, dependencies, configuration, infrastructure, migrations, or
deployment artifacts.

For a read-only code review, assess compliance and recommend missing work. Do
not implement changes until the user approves a change scope.

The authoritative policy is one versioned YAML file. Generated code-related
packages embed the resolved policy content into their Markdown and JSON and
record the policy source, version, and digest. The complete user-approved Clean
Code Rules are part of that policy. `SEC_CODE_QUALITY` is the final Markdown
section: change-authorized code must adhere to those rules, while review-only
packages assess and report deviations without modifying code.

CLI scaffold creation requires an explicit `--code-mode` classification and a
non-empty `--applicability-reason`; `not_applicable` is never silently assumed.
Beta 1 treats the user-approved classification as authoritative and does not
infer semantic code-relatedness from objective prose. Every supported
operation uses the bundled authoritative policy; custom overrides and
package-local substitutes are prohibited.

When first applied to an existing codebase:

- every existing test must be brought into the full per-test metadata contract;
- metadata lives in a machine-readable central test registry keyed by stable
  `test_id` and linked to executable tests;
- authors, owners, and reviewers use role or context identifiers rather than
  personal names;
- every `not_applicable` test-category exclusion requires a reason, role owner,
  review date, independent review, and explicit user approval; and
- the release standard is no known unaccepted defects or vulnerabilities within
  the approved requirements, supported environments, threat model, and privacy
  scope.

Every authorized codebase change receives at least one fresh, read-only
adversarial reviewer that did not implement the change. R2/R3 work uses a
different model family when available and adds applicable security, privacy,
architecture, operations, or domain specialists. The reviewer examines the
complete change set and retained evidence. Completion is blocked until every
finding is corrected or explicitly accepted by the user as a documented
exception. Material corrections are re-reviewed.

## Package boundaries

- One Prompt Package has one primary executable objective.
- Independent goals become separately reviewed packages.
- Shared approved requirements remain traceable without merging independent
  objectives.
- Markdown owns narrative instructions and JSON owns typed structure. Neither
  silently overrides the other.

## CLI scope

The command is `promptgen`. Complete command forms are:

- `promptgen init <prompt-id> --objective "<one executable objective>"
  --code-mode <not_applicable|review_only|change_authorized>
  --applicability-reason "<why>"`
- `promptgen validate <package>`
- `promptgen assemble <package> [--var NAME=VALUE]`
- `promptgen receipt <package> [--var NAME=VALUE] [--exceptions FILE]`
- `promptgen publish <package> <existing-destination-root> [--var NAME=VALUE]
  [--exceptions FILE]`

`VAL_CANONICAL_JSON` applies RFC 8785 representability checks to the entire
JSON component, including values that assembly does not select. Runtime input,
output, and tool input schemas are independently checked as JSON Schema Draft
2020-12 by `VAL_EMBEDDED_SCHEMAS`.

Publication uses only the bundled authoritative Prompt Package schema and
code-quality policy. An exception file is external, revision-bound approval
evidence. Only `VAL_COMPLETION`, `VAL_INPUT_DIGEST`, and `VAL_TRACEABILITY` are
exception-eligible; valid exceptions for those IDs may yield
`passed_with_exceptions`. All structural and integrity checks—including JSON
Schema, RFC 8785, embedded schemas, identity, synchronization, assembly
pointers, and code-policy integrity—are non-exceptionable. Variables, receipts,
and exceptions are not published. The resulting directory contains exactly
`<prompt-id>.md` and `<prompt-id>.json`.

Runtime: Python 3.11–3.13. Supported operating systems: Windows, macOS, and
Linux. CI validates every supported Python version.

## Identity, privacy, and licensing

- Product: **Prompt Package Generator**
- Repository: `prompt-package-generator`
- CLI: `promptgen`
- New beta versions use the MIT License.
- Neutral notice: `Copyright (c) 2026 Prompt Package Generator contributors`
- Record that earlier public versions were distributed under GPLv3; their
  already-granted rights are unaffected.
- Remove personal names, usernames, email addresses, machine paths, and
  personalized copyright from the new reachable beta history.
- Before public release, use a private neutral-organization repository, a
  clean depersonalized history, and a fresh verification clone. Change
  visibility only after explicit user approval of the exact verified revision.

## Release target

Release SemVer `0.1.0-beta.1`, represented in Python distribution metadata as
PEP 440 `0.1.0b1`, is the first public beta. It is distributed through the
neutral organization's GitHub release after explicit user approval and is not
published to PyPI.
