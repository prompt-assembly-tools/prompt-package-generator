# Prompt Package Generator

Prompt Package Generator turns one unstructured request into one fully
specified, AI-focused Prompt Package.

## Mission

Prompt Package Generator exists to help people turn their ideas into clear,
reliable, and reusable instructions for AI systems. It is created in the spirit
of service, shared learning, and helping others succeed. The project is
committed to remaining free and open source so its MIT-licensed releases can be
used, studied, modified, and shared.

Current public beta: `0.1.0-beta.2`. Python distribution metadata uses the
PEP 440 equivalent `0.1.0b2`; both names identify the same release.

A package contains exactly two synchronized artifacts:

- `<prompt-id>.md` — the narrative instructions an AI reads; and
- `<prompt-id>.json` — the typed structure, assembly contract, traceability,
  and validation requirements used by an execution layer.

Markdown owns narrative meaning. JSON owns typed structure. Neither silently
overrides the other.

## Beta 2 scope

Beta 2 is both:

- a conversational workflow for an AI environment that can run true,
  independent agent contexts; and
- a provider-neutral Python CLI that scaffolds, validates, assembles, receipts,
  and atomically publishes Prompt Packages.

The CLI does not call model APIs.

Supported runtime: Python 3.11 through 3.13 on Windows, macOS, and Linux.

## Quick start

Install the project in a Python environment:

```shell
python -m pip install -e .
```

Then use:

```text
promptgen init <prompt-id> --objective "<one executable objective>" --code-mode <not_applicable|review_only|change_authorized> --applicability-reason "<why>"
promptgen validate <package>
promptgen assemble <package> [--var NAME=VALUE]
promptgen receipt <package> [--var NAME=VALUE] [--exceptions FILE]
promptgen publish <package> <existing-destination-root> [--var NAME=VALUE] [--exceptions FILE]
```

Run `promptgen <command> --help` for command options.

`promptgen init` creates an editable two-file draft with staged writes and
best-effort rollback. It requires an explicit code-policy classification so a
coding prompt cannot silently omit the policy, plus a concrete applicability
reason. Beta 2 does not infer semantic code-relatedness from objective prose;
the user-approved classification and reason are the authority. It does not
claim a crash-atomic two-file transaction.
`validate` checks schema and semantic rules. `assemble` produces the
deterministic provider-neutral request view. `receipt` records revision-bound
technical evidence. A receipt is workflow evidence, not a third Prompt Package
artifact. Every supported operation anchors code-policy content to the bundled
authoritative policy; custom overrides and package-local substitutes are not
accepted.

After the exact revision has passed the conversational approval gate,
`publish` loads, canonicalizes, validates, and assembles it using only the
bundled authoritative schema and code-quality policy. It then stages both
components in a private directory on the destination volume and exposes
`<existing-destination-root>/<prompt-id>/` with one atomic directory rename.
It refuses an existing final directory and stops if the destination cannot
provide the required rename semantics.

`--exceptions FILE` supplies external, revision-bound approval evidence. Valid
exceptions can produce the aggregate status `passed_with_exceptions`. Beta 2
allows exceptions only for `VAL_COMPLETION`, `VAL_INPUT_DIGEST`, and
`VAL_TRACEABILITY`. Every structural, synchronization, schema,
canonicalization, identity, assembly-pointer, embedded-schema, and code-policy
check is non-exceptionable.
Variables and exceptions are evaluated during publication but are not copied
into the result: a published Prompt Package still contains exactly its
Markdown and JSON components.

The synchronized
[`examples/reference-summary.md`](examples/reference-summary.md) and
[`examples/reference-summary.json`](examples/reference-summary.json) pair is a
small validated reference package.

Run the complete local test suite with:

```shell
python -m unittest discover -s tests -v
```

## Conversational workflow

Start a new assistant session with [`MASTER.md`](MASTER.md), your raw request,
and any approved supporting sources.

### 1. Select the discovery panel

The orchestrator proposes ten relevant expert perspectives. You select four
before drafting begins. The same four expert contexts are reused for
clarification, debate, revision review, and voting.

Candidates are descriptions only. Selecting a candidate does not create an
agent until the orchestrator has reserved a delegated-agent slot.

### 2. Clarify the request

Each selected expert independently reviews the raw request and identifies:

- ambiguity and contradictions;
- hidden assumptions and missing context;
- unsafe interpretations and failure modes; and
- undefined success criteria.

The orchestrator presents one deduplicated questionnaire. Every question names
the expert perspectives that raised it, and material disagreements are shown
separately. The workflow never exposes private chain-of-thought.

You answer the questions. The experts may ask attributed follow-up questions.
This loop continues until no material ambiguity remains and you approve the
requirements.

### 3. Debate and approve the requirements

After the independent pass, the orchestrator gives the panel anonymized,
structured findings and mediates a bounded debate. The panel challenges
assumptions, proposed interpretations, success criteria, and failure handling.

The orchestrator maintains one Input Digest Register throughout. It contains:

1. facts, goals, and non-negotiable requirements;
2. domain or expertise framing;
3. environment and execution context;
4. examples;
5. prohibited behavior; and
6. required checks or reasoning steps.

You approve the register before drafting. A package may have only one primary
executable objective. Independent objectives become separate packages.

### 4. Draft both components

[`A1.md`](A1.md) directs the orchestrator to draft the Markdown and JSON
together, build the deterministic assembled view, and create traceability from
every requirement to:

- Markdown section IDs;
- JSON pointers;
- assembly channels; and
- validation checks.

You review the complete two-file draft and its effective assembled view.

### 5. Review and vote

[`A2.md`](A2.md) directs the same four experts to review the exact,
evidence-bound revision. Each expert votes independently.

- A unanimous `4–0` approval advances the package.
- A non-unanimous first vote starts one revision-and-vote round.
- If the second vote is not unanimous, you receive every unresolved objection
  and the exact reviewed revision for adjudication.
- You may accept that exact reviewed revision.
- A substantive user-directed change creates a new revision and returns to the
  same four experts for another vote.

### 6. Validate, approve, and save

The orchestrator and CLI run final technical validation. The complete JSON
component must pass the non-exceptionable RFC 8785 canonicalizability check
(`VAL_CANONICAL_JSON`). Only `VAL_COMPLETION`, `VAL_INPUT_DIGEST`, and
`VAL_TRACEABILITY` are exception-eligible; they must pass or have a narrow,
documented, revision-bound exception that you explicitly approve. All other
required checks must pass.

At the final gate you receive:

- both complete package components;
- the approved Input Digest Register;
- the assembled request view and its digest;
- Markdown, JSON, register, and package revision identifiers;
- the expert decision record;
- the validation receipt and any exceptions; and
- a short changelog.

After your explicit approval and destination confirmation, the two package
files are staged, verified, and published together. External receipts and
exception records remain workflow evidence rather than package artifacts. If
the destination cannot support an all-or-none publication, the workflow stops
without claiming an atomic save.

## Completion standard

A Prompt Package is final only when:

- no material `UNKNOWN`, `UNRESOLVED`, or `DECISION_REQUIRED` digest entry
  remains;
- every retained assumption is explicitly user-approved;
- every requirement is traced through Markdown, JSON, assembly, and
  validation;
- the complete JSON component passes `VAL_CANONICAL_JSON`;
- every exception-eligible mandatory check passed or has a narrow, documented,
  user-approved exception;
- the exact revision has a unanimous `4–0` vote or exact-revision user
  adjudication; and
- the user explicitly approves the final package.

## Agent budget

Only the root orchestrator may create delegated contexts.

At most eight delegated agents may be active at one time. The root does not
count toward that ceiling, so the maximum active total is nine.

The workflow maintains an active-agent register, persistent work queues,
atomic slot reservation and release, bounded retry checkpoints, and
evidence-backed completion. Capacity delays work; it never removes required
work.

Beta 2 does not claim runtime enforcement that the environment cannot
demonstrate. SHA-256 identifiers bind content and evidence; they do not prove
who authorized an action.

## Code-related packages

The complete code-quality policy applies when a package authorizes changes to
source code, tests, dependencies, configuration, infrastructure, migrations,
or deployment artifacts.

The authoritative policy is
[`policies/code-quality-policy.yaml`](policies/code-quality-policy.yaml).
A code-related package embeds the resolved policy in both components and
records its source path, version, and SHA-256 digest. Its complete user-approved
Clean Code Rules are appended as the final Markdown section. Code produced or
modified under the prompt must adhere to them; a read-only review assesses and
reports deviations without changing code. The installed bundled copy is the
runtime authority and must match this authoring source byte-for-byte.

The same final policy requires the prompt executor to maintain an
`AGENTS.md` file at the target repository root. In `change_authorized` mode,
the executor creates or merges the required **Agent Collaboration and Review**
section while preserving unrelated and stricter instructions and avoiding an
equivalent duplicate. Genuine conflicts go to the user. In `review_only`
mode, the executor inspects and reports gaps but must not edit the file.
`AGENTS.md` belongs to the target repository and is never a third Prompt
Package artifact.

Use `code_policy.mode: review_only` for a read-only code review: assess
compliance and recommend missing work, but do not implement changes until the
user approves a change scope. Use `change_authorized` only when the package
actually authorizes changes.

Each integrated revision receives one fresh, read-only adversarial review by
an agent that did not implement it. The same reviewer verifies corrections in
that review cycle. A second specialist is allowed only for genuinely critical
work or a recorded expertise gap; more than two reviewers requires prior user
approval. Integration remains blocked until each finding is corrected and
reverified or the user explicitly accepts it as a documented exception.

See [`CODE_REVIEW_PROTOCOL.md`](CODE_REVIEW_PROTOCOL.md) and
[`AGENT_PROTOCOL.md`](AGENT_PROTOCOL.md).

## Files

| Path | Purpose |
|---|---|
| [`MASTER.md`](MASTER.md) | End-to-end conversational orchestrator. |
| [`A1.md`](A1.md) | Clarification, structured debate, requirements approval, and joint drafting. |
| [`A2.md`](A2.md) | Four-expert revision review, voting, and adjudication. |
| [`AGENT_PROTOCOL.md`](AGENT_PROTOCOL.md) | Delegation, evidence, risk, and change-control rules. |
| [`CODE_REVIEW_PROTOCOL.md`](CODE_REVIEW_PROTOCOL.md) | Read-only review and approved remediation workflow. |
| [`PROMPT_PACKAGE_SCHEMA.json`](PROMPT_PACKAGE_SCHEMA.json) | Beta 2 JSON component and evidence schemas. |
| [`docs/BETA-2-SPEC.md`](docs/BETA-2-SPEC.md) | Approved Beta 2 implementation baseline and Beta 1 compatibility boundary. |
| [`docs/BETA-1-SPEC.md`](docs/BETA-1-SPEC.md) | Historical Beta 1 implementation baseline. |
| [`docs/RELEASE.md`](docs/RELEASE.md) | Clean-lineage beta release gates and verification. |
| [`policies/code-quality-policy.yaml`](policies/code-quality-policy.yaml) | Versioned code-quality policy embedded in applicable packages. |
| [`schemas/test-registry.schema.json`](schemas/test-registry.schema.json) | Per-test metadata and exclusion contract. |
| [`examples/`](examples/) | Validated Prompt Package and test-registry examples. |
| [`src/promptgen/`](src/promptgen/) | Provider-neutral Python CLI implementation. |

## Identity, privacy, and release

The product name is **Prompt Package Generator**, the repository name is
`prompt-package-generator`, and the CLI is `promptgen`.

Beta 1 and Beta 2 use the MIT License with the neutral contributor notice.
Earlier public versions were distributed under GPLv3; rights already granted
for those versions are unaffected.

Release SemVer `0.1.0-beta.2` (Python distribution version `0.1.0b2`) adds the
mandatory target-repository collaboration contract and bounded independent
review cycle. The clean, depersonalized Beta 1 lineage remains intact. Beta 2
is distributed through its public GitHub release and is not published to PyPI.
