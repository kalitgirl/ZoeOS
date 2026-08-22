# Cycle Plan Binding Resume Policy v1.21.5.5.19.55.12.39

Resume a checkpointed ZoeOS self-improvement cycle only when the ledger is bound to the exact fingerprint-valid cycle plan that defined it. Require the ledger's source cycle fingerprint and stage count to match the plan, require every completed checkpoint stage name to match the plan's stage at that order, and expose the exact next plan stage in the resume decision. Any mismatch requires fresh inspection rather than continuation. This guard is non-mutating and grants no execution or repository authority.
