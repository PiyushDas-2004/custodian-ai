# Cost analysis

The default offline workflow has no model-provider usage. It consumes local compute and storage. The operational profile adds continuous background collection, dashboard storage and memory overhead. No paid services were provisioned for the project.

For live usage, attribute input and output tokens to a configured alias. Estimate expense as input tokens times the configured input price plus output tokens times the configured output price, each divided by one million. Record fallback usage and maintain a cost rate snapshot so historical estimates remain explainable. Compare this estimate with the gateway's metering before treating it as spend.

Set `CUSTODIAN_LLM_COST_PER_MTOK_PROMPT` and `CUSTODIAN_LLM_COST_PER_MTOK_COMPLETION` for the primary alias. Set `CUSTODIAN_LLM_FALLBACK_COST_PER_MTOK_PROMPT` and `CUSTODIAN_LLM_FALLBACK_COST_PER_MTOK_COMPLETION` for the fallback. Usage includes provider attempts that reported counts before schema validation failed. The total cost estimate is unavailable if the pricing for any provider attempt is incomplete.

Control expense with bounded requests, per-model limits, gateway quotas and explicit authorization before any paid run.
