# Prompt Package Generator — Beta 2 specification

Target release: `0.1.0-beta.2` (SemVer)

Python distribution version: `0.1.0b2` (PEP 440; the same release)

Authoritative code-quality policy: `CQP-001` version `1.0.0-beta.3`

## Baseline

Beta 2 retains the Beta 1 product model described in
[`BETA-1-SPEC.md`](BETA-1-SPEC.md): one unstructured request becomes one
provider-neutral Prompt Package containing exactly two synchronized artifacts,
`<prompt-id>.md` and `<prompt-id>.json`. The CLI makes no model API calls.

This document is the normative Beta 2 delta. Where it conflicts with the
historical Beta 1 specification, this document controls Beta 2.

## Agent Collaboration and Review contract

Every code-related Prompt Package embeds the complete authoritative policy in
both synchronized components. That policy requires the executor to maintain a
section titled **Agent Collaboration and Review** in `AGENTS.md` at the target
repository root.

- In `change_authorized` mode, create the file when absent or merge the section
  into the existing file. Preserve unrelated and stricter instructions, avoid
  an equivalent duplicate, and send genuine conflicts to the user.
- In `review_only` mode, inspect the file and report missing, weakened,
  duplicated, or conflicting requirements. Do not edit the file.
- `AGENTS.md` is an execution-time target-repository file. It is not a third
  Prompt Package artifact and `promptgen publish` still exposes exactly the
  Markdown and JSON pair.

The required section organizes agents as a connected team. It requires shared
work evidence, read-only cross-agent inspection by default, non-overlapping
write ownership, separate branches or worktrees for independent experiments,
direct communication where supported, durable records, complete task
handoffs, and this exact workflow:

> Implement → independent review → correct → verify → integrate

## Bounded independent review

One independent reviewer reviews each integrated revision: the complete
candidate change set plus all corrections in its review cycle. The reviewer
must not have implemented that revision and must receive the requirements,
exact immutable revision, changed files or diff, and test results.

The same reviewer verifies corrections. Corrections do not create new
reviewers. A second specialist reviewer is allowed only for work involving
security, privacy, safety, destructive or data-loss risk, licensing, release
integrity, or a specific expertise gap recorded by the first reviewer. More
than two independent reviewers requires prior user approval.

Integration remains blocked until findings are corrected and reverified or
the user explicitly accepts the unresolved findings.

## Validation and compatibility

Beta 2 identifies its Prompt Package schema, deterministic assembly bundle,
validation receipt, and expert decision record as `0.1.0-beta.2`. It requires
the complete `CQP-001` version `1.0.0-beta.3` policy for code-related packages.
Beta 2 therefore fails closed on Beta 1 package or policy identifiers instead
of silently treating them as the new contract. Historical Beta 1 packages can
still be processed with the archived Beta 1 release.

The canonical policy and bundled schema copies must remain byte-identical to
their authoring sources. `VAL_CODE_POLICY` rejects omission, substitution,
weakening, and target-policy drift.

## Release boundary

Beta 2 descends only from the clean, neutral Beta 1 public lineage. Release
artifacts are an annotated `v0.1.0-beta.2` tag, one pure-Python wheel, and its
`SHA256SUMS.txt`. The release is a GitHub prerelease and is not published to
PyPI.
