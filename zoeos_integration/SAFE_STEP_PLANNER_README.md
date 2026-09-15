# ZoeOS Safe Step Planner

This component turns verified stable provenance plus bounded build-loop learning evidence into a deterministic, review-only next-step plan.

It verifies the append-only publication contract, verifies the latest stable maintenance artifact against its published checksum, validates a bounded contiguous success/failure memory, and then either blocks with retained evidence or prepares a numeric-successor manifest intent for review.

The planner does not edit source, execute repository commands, stage, push, merge, deploy, or promote. A ready plan is advisory evidence only. Required gates explicitly include historical integrity-test scanning, preservation of checksum-bound history, focused tests, full repository CI on the exact packaged head, and explicit review before any promotion.
