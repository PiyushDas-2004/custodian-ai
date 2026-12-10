# Demo guide

1. Start the frontend and backend using [deployment](DEPLOYMENT.md).
2. Sign in with a synthetic operator role. Use the workbench's available sample cases or a generated fictional document.
3. Submit an invoice and follow the recorded extraction, match, risk and policy evidence.
4. Exercise a clean case and a case that requires review. Switch to a distinct authorized synthetic reviewer to submit a reason.
5. Inspect the sandbox payment reference, journal and reconciliation. Check that a replay does not produce a second posting.
6. Inspect the audit export and compare events across intake, routing, human review and settlement. If the monitoring profile is running, compare the activity to the API metrics in Grafana.

Check [limitations](LIMITATIONS.md) for the validated scope and [test report](TEST_REPORT.md) for fixture and check results.
