# Data

Raw data files are never committed. Dataset manifests, ground-truth labels and the generator are.

## Datasets

| Dataset ID | Purpose | Size |
| --- | --- | --- |
| `synthetic_mini` | CI regression tests and the E2E / demo seed | 2 accounts, 6 campaigns, 45 days (270 rows), 4 planted anomalies |
| `synthetic_v1` | Main evaluation and demo set | 3 accounts, 12 campaigns, 120 days (1,440 rows), 15 planted anomalies covering all 9 types |

Layout: `manifests/*.yaml` (committed), `labels/*.labels.csv` (committed for synthetic sets), `raw/*.csv` (git-ignored, regenerated). Format: [dataset-manifest-spec](../docs/data/dataset-manifest-spec.md).

## How to generate

From the repository root:

```bash
cd backend
uv run anometrics data generate ../data/manifests/synthetic_mini.yaml
uv run anometrics data generate ../data/manifests/synthetic_v1.yaml
uv run anometrics data validate ../data/manifests/synthetic_v1.yaml
```

The same seed always gives the same CSV byte for byte. The command writes `data/raw/<id>.csv`, the labels file, and the SHA-256 checksum back into the manifest. Commit the manifest and labels; never the raw CSV. Changing a manifest after results were published from it means a new `dataset_id`.
