# Operating protocol — code review and approved remediation

Version: `0.1.0-beta.2`

Use this protocol when a Final Prompt Package has `code_policy.mode` set to
`review_only` or `change_authorized`.

Follow [`AGENT_PROTOCOL.md`](AGENT_PROTOCOL.md) for delegation, evidence, risk,
security, exceptions, and completion.

## Outcomes

### Review-only

Assess the codebase and its evidence against the approved requirements and
embedded code-quality policy. Report findings and recommendations. Do not
modify code, tests, dependencies, configuration, infrastructure, migrations,
or deployment artifacts until the user approves a change scope. Inspect the
target repository root `AGENTS.md` and report policy gaps or conflicts, but do
not create, edit, or delete that file.

### Change-authorized

Implement only the approved scope. Create or merge the required **Agent
Collaboration and Review** section in target-root `AGENTS.md`, preserving
unrelated and stricter instructions and avoiding equivalent duplication. Send
genuine conflicts to the user. Verify the implementation, then send the
complete integrated revision to one fresh, read-only adversarial reviewer that
did not implement it. The same reviewer verifies corrections.

## Required review brief

The Prompt Package and assembled request must define:

- repository or codebase location;
- immutable revision or snapshot;
- language and technology stack;
- domain and primary review objective;
- included and excluded scope;
- untouchable files and systems;
- permissions and prohibited actions;
- source precedence;
- supported environments;
- threat and privacy scope;
- allowed tools and network access;
- baseline build, test, lint, and scan commands;
- code-policy source, ID, version, digest, and resolved content; and
- the current target-root `AGENTS.md` state, or confirmation that it is absent.

Missing material information produces a clarification gate, not a guessed
default.

## Code-quality policy

The authoritative source is
[`policies/code-quality-policy.yaml`](policies/code-quality-policy.yaml).

Before review:

1. require policy ID `CQP-001`;
2. require version `1.0.0-beta.3`;
3. parse the resolved YAML object;
4. canonicalize it according to RFC 8785;
5. verify its SHA-256 against `code_policy.source.sha256`;
6. verify the JSON component's `code_policy.resolved` is equal to that parsed
   object;
7. verify Markdown section `SEC_CODE_QUALITY` embeds the same resolved policy
   and metadata as the final section at the end of the prompt;
8. verify the resolved policy includes the complete `clean_code` standard and
   requires changed or produced code to adhere to it, while `review_only`
   packages require reporting deviations without modifying code; and
9. verify the resolved policy includes the complete `agent_collaboration`
   contract and its mode-specific target-root `AGENTS.md` behavior.

Use only the bundled authoritative policy. Reject custom overrides,
package-local substitutes, or a resolved policy that differs from it.

If policy identity, content, or digest differs, stop before review.

## Stage 0 — scope and immutable baseline

Run Stage 0 in the root context.

1. Inventory source, tests, build scripts, dependency manifests,
   configuration, migrations, infrastructure, deployment artifacts, and CI.
2. Record repository revision, clean-tree state, toolchain, dependency state,
   supported environments, and existing failures.
3. Confirm source precedence and permissions.
4. Classify the work R1, R2, or R3.
5. Map approved requirements and policy controls to review units.
6. Run only approved baseline checks and preserve exact evidence.
7. Identify generated files, hooks, network use, secrets, production access,
   and destructive commands before they can run.

**Gate:** the user approves the baseline, scope, risk level, units, and allowed
checks.

## Stage 1 — policy and test-registry assessment

Assess every applicable policy category.

When the policy is first applied to an existing codebase:

- inventory every executable test;
- assign each test one stable `test_id`;
- bring every test into the full per-test metadata contract;
- store metadata in the central machine-readable registry;
- link each registry item to its executable test;
- use role or context IDs rather than personal names; and
- report every orphaned test, stale registry item, and untested requirement.

For every `not_applicable` category exclusion, require:

- the excluded category;
- a concrete reason;
- a role owner;
- a review date;
- independent review evidence; and
- explicit user approval.

An absent test category is not implicitly `not_applicable`.

Assess the release standard: no known unaccepted defects or vulnerabilities
within the approved requirements, supported environments, threat model, and
privacy scope.

## Stage 2 — scoped assessment

For `review_only`, one independent reviewer performs the requested assessment
and remains read-only. For `change_authorized`, producer contexts perform the
pre-implementation assessment; do not create another independent reviewer
solely for this stage. Stage 6 assigns the one reviewer for the complete
integrated revision and its correction-verification cycle.

R2 and R3 review uses a different model family from the implementer when the
environment provides one. A second specialist is allowed only for genuinely
critical work or a specific expertise gap recorded by the first reviewer.
More than two independent reviewers requires prior user approval. All
delegated contexts share the single eight-agent ceiling.

Each finding contains:

```text
finding_id:
revision_inspected:
reviewer_context_id:
policy_requirement_ids:
source_requirement_ids:
file_and_line:
severity: BLOCKING | MAJOR | MINOR
claim:
concrete_failure_scenario:
evidence:
recommended_correction:
```

A `BLOCKING` finding requires a reproducible failure or a clear violation of an
approved non-waivable requirement. If safe reproduction is impossible, state
the limitation and confidence.

Ask reviewers to inspect the complete approved scope and to try to refute
important claims. Preserve refuted findings with their disposition.

**Gate:** show raw findings, coverage gaps, scope not inspected, uncertainty,
and recommendations. The user may adjust the review scope.

## Stage 3 — test integrity and coverage

Check:

- requirement-to-test traceability;
- executable-test to registry linkage;
- positive, negative, boundary, error-path, and invariant coverage;
- applicable functional, integration, system, acceptance, and regression
  coverage;
- applicable data, concurrency, performance, operations, security, privacy,
  and static-review coverage;
- whether representative defects cause the relevant tests to fail; and
- whether exclusions meet the policy contract.

Use mutation or defect-seeding only in an approved disposable copy. Never alter
tracked source during a read-only review.

**Gate:** the user accepts the assessed coverage, expands scope, or requests a
change plan.

## Stage 4 — recommendation decision

Deduplicate supported findings into ranked recommendations. For each item show:

- linked finding and requirement IDs;
- affected files or systems;
- expected benefit;
- implementation effort;
- risk level;
- required tests and review; and
- rollback approach.

The user approves, rejects, or redirects each recommendation.

For `review_only`, stop after delivering the approved review record unless the
user explicitly authorizes remediation. That authorization creates a new
change scope and risk gate.

## Stage 5 — approved remediation

Only producer contexts may modify the codebase.

For each approved remediation:

1. record the expected file and test impact;
2. update or add central test-registry entries;
3. implement the smallest coherent change;
4. run mapped checks;
5. inspect the complete diff;
6. record exact evidence; and
7. preserve unrelated user changes.

Do not weaken CI, remove tests, broaden exclusions, or lower thresholds to make
checks pass.

## Stage 6 — independent adversarial review and verification

After implementation freezes, give the complete integrated revision and
retained evidence to one fresh, read-only reviewer that did not implement the
change. Give the reviewer the applicable requirements, exact immutable
revision identifier, changed files or diff, and relevant test results.

The reviewer checks:

- every changed file;
- approved-scope conformance;
- functional correctness and regressions;
- policy and test-registry compliance;
- security and privacy impact;
- data and migration safety;
- dependency and supply-chain changes;
- operational and deployment impact;
- exception validity; and
- whether evidence actually supports completion.

Completion is blocked until every finding is:

- corrected and verified by the same reviewer; or
- explicitly accepted by the user as a narrow, documented exception.

The implementer makes corrections. The same reviewer verifies them and records
the result; corrections do not trigger additional independent reviewers.

> Implement → independent review → correct → verify → integrate

## Final gate

Run the clean-environment checks required by the approved risk level and policy.
Then show:

- baseline and final revision;
- complete changed-file list;
- final diff summary;
- test-registry changes;
- commands, tool versions, exit codes, and raw evidence;
- all review findings and dispositions;
- coverage and policy status;
- exceptions and residual risk;
- rollback instructions; and
- every check or scope item not completed.

The user reviews every changed file and explicitly approves or rejects the
result.

Do not merge, push, publish, or deploy unless that separate action is explicitly
authorized.
