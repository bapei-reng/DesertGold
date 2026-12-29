"""Local JSONL metrics and atomic JSON checkpoints for small CPU experiments."""

import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _atomic_json(path, data):
    tmp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with tmp.open("x", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        # Windows can deny replacement while a monitor briefly reads latest.json.
        # Keep the previous complete checkpoint intact throughout retries.
        for attempt in range(7):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if os.name != "nt" or attempt == 6:
                    raise
                time.sleep(.025 * (2 ** attempt))
    finally:
        tmp.unlink(missing_ok=True)


class Run:
    """One writer per directory. Use a fresh directory or explicitly resume.

    snapshot() must produce JSON data including model, optimizer, sampler and any
    extra RNG/scheduler/AMP state used by the caller. Global Python RNG is automatic.
    """

    def __init__(self, folder, target, *, resume=False, interval=1800):
        if target < 1 or interval <= 0:
            raise ValueError("Positive update target and checkpoint interval required")
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "latest.json"
        self.target, self.interval = target, interval
        self.step = self.saved_step = 0
        self.restored = None
        self.session = uuid4().hex
        log = self.folder / "updates.jsonl"
        if resume:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if saved["version"] != 1 or saved["step"] > target:
                raise ValueError("Incompatible checkpoint or target")
            self.step = self.saved_step = saved["step"]
            self.restored = saved["state"]
            version, values, gaussian = saved["python_rng"]
            random.setstate((version, tuple(values), gaussian))
            # Keep an interrupted final record separate from the first resumed update.
            if log.exists() and log.stat().st_size:
                with log.open("rb+") as stream:
                    stream.seek(-1, os.SEEK_END)
                    if stream.read(1) != b"\n":
                        stream.write(b"\n")
        elif self.path.exists() or log.exists():
            raise FileExistsError("Use resume=True or choose a new run directory")
        self._last_save = time.monotonic()
        self._log = log.open("a" if resume else "x", encoding="utf-8")

    def update(self, *, loss, lr, seconds, episode, snapshot, metrics=None):
        """Call once immediately after each parameter update, not once per game."""
        if self.step >= self.target:
            raise ValueError("Update target already reached")
        self.step += 1
        row = dict(time=_timestamp(), session=self.session, step=self.step,
                   target=self.target, loss=loss, lr=lr, seconds=seconds, episode=episode)
        if metrics:
            if row.keys() & metrics.keys():
                raise ValueError("Extra metrics cannot replace standard log fields")
            row.update(metrics)
        self._log.write(json.dumps(row, allow_nan=False) + "\n")
        self._log.flush()
        if (self.step in (1, self.target)
                or time.monotonic() - self._last_save >= self.interval):
            self.save(snapshot)

    def save(self, snapshot):
        state = snapshot()
        for key in ("model", "optimizer", "sampler"):
            if key not in state:
                raise ValueError(f"Missing restart field: {key}")
        _atomic_json(self.path, dict(version=1, time=_timestamp(), step=self.step,
                                    target=self.target, session=self.session,
                                    python_rng=random.getstate(), state=state))
        self.saved_step = self.step
        self._last_save = time.monotonic()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._log.close()
