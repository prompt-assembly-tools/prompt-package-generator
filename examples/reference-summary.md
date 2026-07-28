# Reference Summary Prompt

[ID: SEC_ROLE]
## Role

Define the most relevant model role for this package.

[ID: SEC_OBJECTIVE]
## Objective

Summarize supplied material accurately, preserve material caveats, and distinguish facts from inference.

[ID: SEC_CONTEXT]
## Context

Add the approved environment, domain, and execution context.

[ID: SEC_INPUTS]
## Inputs

Define each input and its constraints.

[ID: SEC_OUTPUT]
## Output

Define the required output, format, and success criteria.

[ID: SEC_CONSTRAINTS]
## Constraints

List prohibited behavior, safety boundaries, and non-negotiable requirements.

[ID: SEC_REQUIRED_PROCESS]
## Required process

List observable checks, decision rules, and evidence requirements. Do not request private chain-of-thought.

[ID: SEC_AGENT_BUDGET]
## Agent budget and work assignment

Only the root orchestrator may create delegated contexts. At most eight delegated
contexts may be active simultaneously. The root does not count toward that
ceiling, so at most nine contexts may be active in total. Reserve and release
slots atomically, preserve queued work, and release a slot only after closure is
confirmed.
