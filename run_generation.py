"""Small, explicit Generation entry point; run_experiment.py remains Retrieval-only."""
from src.experiments.generation_runner import main

if __name__ == "__main__":
    raise SystemExit(main())
