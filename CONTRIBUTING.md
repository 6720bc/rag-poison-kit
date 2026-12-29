# Contributing

Use only synthetic or redistributable data. Keep course packages and personal records outside this tree. Explain why a proposed rule improves both the clean and mixed cases, and include at least one false-positive regression test.

Run `python -m unittest discover -s tests -v` from the root. If you intentionally change a metric, regenerate the aggregate with `python -m ragpk evaluate examples/cases.jsonl --compact -o docs/results.json --force`. Document the effect on both arms and update the table. Keep the D13 adapter standard-library only.

To repeat the optional static check in a separate development environment, install Bandit 1.9.4 and run `python -m bandit -r ragpk apps`.
