# Errata engine

The Python package behind Errata: it loads the data, runs the contestants, scores them and
seals the record. Start with the [project README](../README.md), then the
[test protocol](../docs/protocol.md).

```bash
uv sync --all-groups
uv run pytest
uv run errata --help
```
