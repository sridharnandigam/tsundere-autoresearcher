"""Modal app definition for the autoresearch worker.

This file defines the container image and app that run_remote_experiment.py
uses to create Sandboxes. It does NOT run locally — it tells Modal what
environment to provision on their infrastructure.
"""

import modal

app = modal.App("autoresearch-worker")

experiment_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "curl")
    .pip_install(
        "torch",
        "numpy",
        "tiktoken",
        "transformers",
        "datasets",
    )
    .run_commands("curl -LsSf https://astral.sh/uv/install.sh | sh")
)
