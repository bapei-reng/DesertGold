import json
from pathlib import Path

CONFIG = json.loads(Path(__file__).with_name("splits.json").read_text(encoding="utf-8"))
SPLITS = {name: range(*CONFIG[name]) for name in ("train", "validation", "test", "demo")}
TRAINING_RNG = tuple(CONFIG["training_rng"])
