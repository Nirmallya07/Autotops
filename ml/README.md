# Member 3 — Failure prediction (starter)

This folder is a scaffold, not a trained model. The current repository status describes ML failure prediction as planned work, so do not report model accuracy or a trained model until real labelled monitoring data has been collected and evaluated.

## Dataset schema

Create `data/metrics.csv` with these columns:

`cpu_percent,memory_percent,error_rate,latency_ms,restart_count,request_rate,failure`

Use `failure=0` for no failure and `failure=1` for failure. Labels must come from documented incident outcomes, not guesses based only on high CPU or memory.

## Train

Install dependencies:

```bash
pip install pandas scikit-learn joblib
```

Then run:

```bash
python ml/train.py
```

The script refuses to train if the dataset is missing, has too few rows, or contains only one class. Use a chronological train/test split for time-ordered monitoring data.
