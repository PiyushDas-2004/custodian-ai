package custodian

import rego.v1

automatic := {"action": "payment", "actor": "payment-agent", "currency": "USD", "cents": 500000, "route": "automatic", "approved": false}
review := {"action": "review", "role": "manager", "route": "senior", "independent": true, "decision": "approve"}

test_allow_automatic if allow with input as automatic
test_block_large_automatic if not allow with input as object.union(automatic, {"cents": 500001})
test_block_actor_without_capability if not allow with input as object.union(automatic, {"actor": "operator"})
test_block_unreviewed_large_payment if not allow with input as object.union(automatic, {"route": "senior", "cents": 1000000})
test_allow_reviewed_large_payment if allow with input as object.union(automatic, {"route": "senior", "cents": 1000000, "approved": true})
test_allow_independent_manager if allow with input as review
test_block_submitter if not allow with input as object.union(review, {"independent": false})
test_block_manager_for_compliance_case if not allow with input as object.union(review, {"route": "compliance"})
test_allow_compliance_reversal if allow with input as {"action": "reversal", "role": "compliance", "currency": "USD"}
test_block_unknown_operation if not allow with input as {"action": "wire"}
