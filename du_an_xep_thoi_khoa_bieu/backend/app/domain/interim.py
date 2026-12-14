"""Copy the API/React app needs but the content owners have not delivered yet.

Empty: every key requested during the migration (api.error.*, error.input.cap.*,
web.*, job.*, diagnose.*, cancel.*) is now delivered by content/input.vi.toml
or content/results.vi.toml with the exact placeholders the code supplies.
A new key goes here only until its owner delivers it; backend/tests/test_copy.py
checks the registry.
"""
INTERIM: dict[str, str] = {}
