"""Run the selected single policy on a public-weather balanced game."""
import argparse
import json

from ai.evaluate import play
from .race import ROOT, build_native_source, make_policy


def load_selected():
    config = json.loads((ROOT/"selected-model.json").read_text(encoding="utf8"))
    name = config["candidate"]
    if name.startswith(("bellman","summit")) and not (ROOT/"horizon_balanced.cpp").is_file():
        build_native_source()
    return make_policy(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(play(load_selected(), args.seed, rules="balanced"), ensure_ascii=False, indent=2))
