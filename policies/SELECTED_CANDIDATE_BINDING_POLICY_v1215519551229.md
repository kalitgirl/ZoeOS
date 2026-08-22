# Selected Candidate Binding Policy v1.21.5.5.19.55.12.29

Before ZoeOS prepares any execution plan, independently verify the selected safe candidate and a clean current project snapshot, require the selection's snapshot fingerprint to exactly match the current snapshot, and confirm every selected file still exists in that snapshot. Any mismatch requires reinspection and reselection. This component is binding-only and grants no execution, repository mutation, network, project-command, push, merge, release, or promotion authority.
