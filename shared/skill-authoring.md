# Skill authoring

Assume the agent is capable. Keep the goal, necessary constraints, project knowledge, and pitfalls it cannot reliably infer.
State how to reason and which goal to reach. Leave out what the model already knows from training, such as standard types or constraints.
Delete generic advice and repeated instructions. Explain a reason when it helps apply a rule.
Leave implementation choices to the agent unless a fragile operation needs specific steps.
Write plainly with the [writing contract](writing.md).

Give each concept one owner. The [development loop](development-loop.md) owns the workflow; [create-test](../skills/create-test/SKILL.md) owns done and verification.
Skills contain their purpose and differences. Project conventions live in the project's rules, outside the skills.
Add a reference only when it lets unrelated tasks skip substantial detail.
Link it where it is needed, and inspect callers before moving or deleting it.

Keep descriptions specific and preserve invocation policies. User instructions and existing authorization take precedence.
Automatic skill selection does not authorize external actions.
Validate packaging, links, and meaningful behavior. Tests should allow wording to improve without changing the contract.
