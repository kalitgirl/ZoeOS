# Capability Completion Evidence Orchestration

This control keeps ZoeOS next-step planning advisory while making “already complete” a stronger claim than mere file existence.

1. Inspect the verified stable baseline, `NEXT_STEP_POLICY.json`, the capability backlog, and this policy before ranking self-development work.
2. For candidates with `completion_checks`, inspect only paths already declared in that candidate’s `completion_markers`.
3. Parse JSON directly and parse Python with the standard-library AST. Never import, execute, eval, or shell-run a completion marker.
4. Treat a well-formed semantic check that does not pass as incomplete capability evidence, so the candidate remains pending.
5. Treat malformed policy/check specifications, duplicate identifiers, unsafe paths, or marker paths resolving outside the project root as fail-closed backlog errors.
6. Preserve marker-presence behavior for legacy candidates that do not declare `completion_checks`.
7. Carry the resulting planner evidence into self-build readiness and revalidate it at the handoff boundary. Backlog or completion-evidence drift must invalidate stale readiness.
8. This component has no authority to edit files, execute commands, stage or push changes, merge, or promote releases.
