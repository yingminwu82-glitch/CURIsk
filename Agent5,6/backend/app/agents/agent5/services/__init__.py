"""Corporate Risk Assessment agent package (corporate_risk_v1).

Fully isolated from the transaction-fraud model (transaction_fraud_v1). The
transaction engine lives in ``app.services.risk_engine``; this package owns its
own registry, schemas, scoring strategy and tests.
"""
