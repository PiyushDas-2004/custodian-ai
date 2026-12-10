# Fraud detection

Fraud findings give investigators reasons to inspect an invoice. Deterministic checks can explain duplicates, purchase-order discrepancies, supplier status and outlier amounts. A statistical anomaly model adds a ranking signal. An Isolation Forest output measures relative abnormality under the training distribution and should be labeled as a score.

Set `CUSTODIAN_FRAUD_MODEL` to a trusted trained artifact to add Isolation Forest and logistic-regression inference. Runtime explanations report the strongest standardized feature contributions on the logistic scale. The separate `--shap` training option measures global feature effects on the held-out synthetic set. [Measured evaluation](EVALUATION_REPORT.md)

Compare supervised and unsupervised approaches against the same synthetic held-out outcomes. Group by vendor to reduce entity leakage. Report precision, recall, average precision and false positives alongside prevalence. Synthetic labels test fixture behavior. Real-world validation would require a governed dataset, leakage analysis, operational threshold selection and drift monitoring.
