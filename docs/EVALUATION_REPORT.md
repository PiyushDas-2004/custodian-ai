# Evaluation report

Measurements are from local offline runs on Windows and Python 3.12.7. All invoices, vendors, accounts and labels are synthetic. No model provider was contacted.

## Extraction and policy retrieval

| Metric | Observed |
|---|---:|
| Digital PDF fixtures | 7 |
| Exact field matches | 27 of 27 |
| Extraction latency, 70 measured runs | 4.017 ms p95 |
| Curated policy queries | 7 |
| Precision@3 | 0.500 |
| Recall@3 | 1.000 |
| Citations matching original clauses | 18 of 18 |
| Expected abstentions | 1 of 1 |

Field values came from the bundled fixtures. This sample does not measure general invoice formats or OCR accuracy. Retrieval correctness checks source matches over a small curated policy set. Reproduce with `python -m evaluations.run --output data/evaluation.json`. [Raw offline evaluation](benchmarks/intelligence-offline.json)

## Fraud ranking and triage

The generator produced 5,000 invoices with seed 42. Training, validation and test contained 3,242, 922 and 836 rows, respectively. The vendor-disjoint groups contained 216, 58 and 59 vendors. The test set contained 92 labeled fraud cases.

| Method | Precision | Recall | F1 | ROC-AUC | Average precision | False-positive rate |
|---|---:|---:|---:|---:|---:|---:|
| Rules baseline | 0.740 | 0.772 | 0.755 | 0.906 | 0.729 | 0.034 |
| Isolation Forest | 0.493 | 0.772 | 0.602 | 0.919 | 0.729 | 0.098 |
| Logistic regression | 0.890 | 0.793 | 0.839 | 0.979 | 0.922 | 0.012 |

The logistic regression confusion matrix was 735 true negatives, 9 false positives, 19 false negatives and 73 true positives. Its cutoff was selected before test scoring. These results characterize the generator's attachment of labels to features and should only be compared to matching synthetic evaluations. [Raw synthetic fraud results](benchmarks/fraud-synthetic.json)

SHAP 0.54.1 scored all 836 held-out invoices using a background sample drawn from training data. The largest mean absolute contributions to linear-model log-odds were reference similarity (1.774), purchase-order variance (1.462), recent invoice count (0.757) and payment reference change (0.433). These reflect synthetic model behavior.

MLflow 3.18.1 logged the evaluation metrics and model artifacts to a local SQLite-backed experiment and registered `custodian-synthetic-fraud` version 1.

```sh
python -m ml.training.train --size 5000 --output data/fraud-model.joblib
# With SHAP installed:
python -m ml.training.train --size 5000 --shap --output data/fraud-model.joblib
# With MLflow and SHAP installed:
python -m ml.training.train --size 5000 --seed 42 --output data/fraud-model.joblib --shap --tracking-uri sqlite:///data/mlflow.sqlite --register-as custodian-synthetic-fraud
```

## Workflow measurements

The native FastAPI, LangGraph and OPA smoke run processed five seeded invoices to their expected first branch in 3.437 seconds. The separately measured health-route benchmark used 250 localhost requests and eight concurrent clients. [Benchmark details](benchmarks/NATIVE_API.md)
