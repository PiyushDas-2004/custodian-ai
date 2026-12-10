# ADR 001 — Keep financial authority in server code

**Status** Accepted.

Advisory extraction and contextual output can improve evidence collection. Model outputs can be wrong and may reflect untrusted document content. Require structured validation and determine protected routes and financial authority in code using trusted state. Deny protected operations when required checks are unavailable.

Allowing the model to call the payment service would shorten the agent integration but enlarge the trust boundary. The adopted design permits auditable service-layer authorization, targeted replay and concurrency testing, and the same financial behavior in offline and live-provider modes.
