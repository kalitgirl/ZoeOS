# Zoeevolution owner-review contract

`EvolutionOwnerReviewCoordinator` is an additive review layer in front of the existing prepared Evolution preview/apply path.

It asks the existing trusted `ZoeCodeHost` to create and retain the prepared preview first. It then builds a deterministic review packet that contains only the candidate summary, rollback plan, repository/base identity, edit paths and hashes, trusted-test coverage, expiry and provenance fingerprints. Generated edit content, approval signatures, test output and credentials are deliberately excluded.

The packet says exactly what is known at review time. Trusted tests shown in the packet are **declared and mapped, not executed**. Test execution still occurs only inside the existing staged executor after explicit approval.

To delegate application through this coordinator, the owner must return the exact `review_fingerprint` with `confirmed=True`. A wrong fingerprint, expired review, incomplete trusted-test coverage, false execution claim, malformed lineage or tampered packet fails closed before delegation.

The coordinator adds no autonomous edit, execution, approval, Git, push, merge, deploy, promotion or learning authority. It keeps only a bounded in-memory fingerprint record and expires it with the underlying host preview.

```python
from zoeos_integration.evolution_review import EvolutionOwnerReviewCoordinator

review = EvolutionOwnerReviewCoordinator(zoecode_host)
preview = review.preview(
    retained_preparation,
    repository="kalitgirl/ZoeOS",
    declared_paths=reviewed_paths,
)
packet = preview["evolution_owner_review"]

# After the owner has reviewed the packet and normal diff:
result = review.apply(
    preview["request_id"],
    review_fingerprint=packet["review_fingerprint"],
    confirmed=True,
)
```

The next bounded integration step is to expose this review coordinator through an owner-session-only workspace route. That route should display the packet and the existing diff, require confirmation of the exact review fingerprint, and continue to delegate execution to the unchanged ZoeCode authority path.
