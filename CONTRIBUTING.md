# Contributing

```bash
pip install -e ".[dev]"
pytest
```

Test expectations must be derived by hand from the rule table, never copied from the tool's output. Change `src/contract_diff/data/rules.csv` when a rule changes.
