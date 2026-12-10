package custodian

import rego.v1

default allow := false

review_decision if input.decision in {"approve", "reject", "request_info"}
review_decision if {
    input.decision == "escalate"
    input.route in {"standard", "senior"}
}

review_role if {
    input.route == "standard"
    input.role in {"manager", "compliance"}
}
review_role if {
    input.route == "senior"
    input.role == "manager"
}
review_role if {
    input.route == "compliance"
    input.role == "compliance"
}

allow if {
    input.action == "review"
    input.independent == true
    review_role
    review_decision
}

payment_scope if {
    input.action == "payment"
    input.actor == "payment-agent"
    input.currency == "USD"
    is_number(input.cents)
    input.cents > 0
    input.cents == floor(input.cents)
}

allow if {
    payment_scope
    input.route == "automatic"
    input.cents <= 500000
}
allow if {
    payment_scope
    input.route in {"standard", "senior", "compliance"}
    input.approved == true
}

allow if {
    input.action == "reversal"
    input.role == "compliance"
    input.currency == "USD"
}
