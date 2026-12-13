"""Recheck soc-fetch-recovery-v1 with the pinned measurement and qualification inputs."""
import json

from review_soc_regression import review as review_experiment


def review():
    return review_experiment("soc-fetch-recovery-v1")


if __name__ == "__main__":
    print(json.dumps(review(), indent=2))
