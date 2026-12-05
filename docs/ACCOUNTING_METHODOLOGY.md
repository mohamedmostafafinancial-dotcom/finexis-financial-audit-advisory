# Accounting methodology
- Input is a trial balance (debit/credit per account). Import validates: numeric amounts, both-sided rows, duplicates, and total debits = total credits. An unbalanced TB can be imported for review but cannot be approved.
- Accounts are classified to statement lines by code range and name keywords (`engines/accounting.py`). Classification is editable per line by a user (edits reset approval) and always visible.
- Statements are derived from approved lines only: income statement, balance sheet, with a balance check (assets = liabilities + equity including current profit).
- IFRS helpers (`engines/ifrs.py`): leases (IFRS 16), expected credit loss (IFRS 9 matrix), NRV (IAS 2), impairment (IAS 36), provisions (IAS 37), revenue five steps (IFRS 15), deferred tax (IAS 12), goodwill, depreciation. They are calculators with visible workings, not accounting-policy decisions.
- Multi-currency: the six currencies are supported as labels and formatting. **There is no live FX feed**; rates must be entered by the user.
