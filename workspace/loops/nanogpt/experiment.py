import csv
import os
import subprocess

import torch


def save_results(result_path, **fields):
    os.makedirs(os.path.dirname(result_path), exist_ok=True)
    with open(result_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields.keys())
        writer.writeheader()
        writer.writerow(fields)


def git_commit_hash(short=True):
    args = ["git", "rev-parse", "--short", "HEAD"] if short else ["git", "rev-parse", "HEAD"]
    return subprocess.check_output(args, text=True).strip()


STEP_FIELDS = ["step", "pct_done", "loss", "lrm", "dt_ms", "tok_per_sec", "mfu_percent", "epoch", "remaining_s", "power_w"]

class StepLogger:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._f = open(path, "w", newline="")
        self._writer = csv.DictWriter(self._f, fieldnames=STEP_FIELDS)
        self._writer.writeheader()

    def log(self, **fields):
        self._writer.writerow(fields)

    def close(self):
        self._f.close()


class PowerTracker:
    def __init__(self):
        self._samples = []

    def sample(self):
        self._samples.append(torch.cuda.power_draw())

    @property
    def avg_watts(self):
        return (sum(self._samples) / len(self._samples) / 1000) if self._samples else 0.0

    @property
    def peak_watts(self):
        return (max(self._samples) / 1000) if self._samples else 0.0

    def energy_wh(self, training_seconds):
        return self.avg_watts * training_seconds / 3600
