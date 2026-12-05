# Technical risks
- UI lags API: users cannot reach new features from the browser yet.
- SQLite default is single-writer; PostgreSQL path is migration-tested only as stated in TEST_REPORT.
- OCR accuracy on scans is limited; extracted fields require human verification (enforced in API).
- Sampling is reproducible (seed + population hash) but gives assurance, not a guarantee.
- FX rates are user-loaded with a recorded source; none are fetched or invented.
