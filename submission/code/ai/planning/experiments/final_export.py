"""Export raw final-test records into the formal ``results/planning`` layout.

Copy a raw final-test directory (written by ``final_test.py``) into a new
results run directory and add the v1 manifest and a human-readable README.
The run directory name must equal the recorded ``run_id``.
"""
import argparse
import hashlib
import json
import shlex
import shutil
from pathlib import Path

DATA_FILES = ['episodes.csv', 'episode_details.csv', 'summary.json',
              'run_stats.json', 'decisions.jsonl.gz', 'trajectories.jsonl.gz',
              'config.json', 'plans.csv']


def _sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as file:
        for block in iter(lambda: file.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _public_command(command):
    """Remove the local interpreter path before publishing a run manifest."""
    if not command:
        return command
    parts = shlex.split(command)
    if parts and ('/' in parts[0] or '\\' in parts[0]):
        parts[0] = 'python3'
    return shlex.join(parts)


def build_manifest(out_dir, metadata):
    files = sorted(path.name for path in out_dir.iterdir() if path.is_file())
    config = out_dir / 'config.json'
    validation = metadata['validation']
    evaluation = metadata['evaluation']
    return {
        'schema_version': 1,
        'run_id': metadata['run_id'],
        'agent': metadata['agent'],
        'variant': metadata['variant'],
        'model_version': (f"{metadata['agent']} deterministic planning solver "
                          f"(git {(metadata['source_commit'] or 'unknown')[:7]})"),
        'source_commit': metadata['source_commit'],
        'rules_commit': metadata['rules_commit'],
        'split_version': 1,
        'started_at': metadata['started_at'],
        'finished_at': metadata['finished_at'],
        'dirty_tree': metadata['dirty_tree'],
        'environment': metadata['environment'],
        'training': {
            'training_rng': metadata['config']['agent_config'].get('model_seed'),
            'seed_first': None,
            'seed_last': None,
            'loss_definition': None,
            'reward_scale': 1.0,
            'target_updates': None,
            'completed_updates': None,
            'checkpoint_step': None,
            'observed_at': None,
            'duration_seconds': None,
            'hyperparameters': metadata['hyperparameters'],
            'features': [],
        },
        'validation': {
            'seed_first': validation.get('seed_first'),
            'seed_last': validation.get('seed_last'),
            'selection_rule': ('configuration frozen before final test; '
                               'final test was not used for selection'),
            'chosen_step_or_candidate': metadata['variant'],
            'mean_score': validation.get('mean_score'),
        },
        'evaluation': {
            'split': evaluation['split'],
            'open': evaluation['open'],
            'seed_first': evaluation['seed_first'],
            'seed_last': evaluation['seed_last'],
            'episodes': evaluation['episodes'],
            'evaluation_rng': evaluation['evaluation_rng'],
            'exploration_enabled': evaluation['exploration_enabled'],
            'learning_enabled': evaluation['learning_enabled'],
            'pack': evaluation.get('pack'),
            'route_rule': evaluation.get('route_rule'),
            'refill_rule': evaluation.get('refill_rule'),
            'decision_scope': evaluation.get('decision_scope'),
            'timing_scope': evaluation.get('timing_scope'),
        },
        'commands': {
            'train_or_solve': 'not applicable: deterministic planning solver',
            'resume': None,
            'evaluate': _public_command(metadata['command']),
            'replay': _public_command(metadata['command']),
        },
        'artifacts': {
            'config_path': 'config.json',
            'config_sha256': _sha256(config),
            'frozen_model_path': None,
            'frozen_model_sha256': None,
            'archive_location': None,
            'log_path': None,
            'outputs': files,
        },
        'trace_coverage': metadata['trace_coverage'],
        'missing_fields': metadata['missing_fields'],
        'notes': metadata['notes'],
    }


def _readme(metadata, summary, stats, out_dir):
    validation = metadata['validation']
    lines = [
        f"# {metadata['run_id']}",
        '',
        f"- 代理：`{metadata['agent']}`（`{metadata['variant']}`）",
        f"- 条件：balanced 规则、公开天气矩阵、test 划分 seed "
        f"{metadata['evaluation']['seed_first']}–{metadata['evaluation']['seed_last']}，"
        f"共 {summary['episodes']} 局",
        f"- 方法：{metadata['description']}",
        f"- 代码提交：`{metadata['source_commit']}`（dirty_tree={metadata['dirty_tree']}）；"
        f"规则提交：`{metadata['rules_commit']}`",
        f"- 验证集参考：mean_score={validation.get('mean_score')}，"
        f"seed {validation.get('seed_first')}–{validation.get('seed_last')}",
        '',
        '## 最终测试结果',
        '',
        '| 指标 | 值 |',
        '|---|---:|',
        f"| episodes | {summary['episodes']} |",
        f"| mean_score | {summary['mean_score']:.4f} |",
        f"| gold_rate | {summary['gold_rate']:.4f} |",
        f"| empty_rate | {summary['empty_rate']:.4f} |",
        f"| death_rate | {summary['death_rate']:.4f} |",
        f"| timeout_rate | {summary['timeout_rate']:.4f} |",
        f"| reached/mine_rate | {summary['mine_rate']:.4f} |",
        f"| mean_score_given_mine | {summary['mean_score_given_mine']} |",
        f"| mean_decision_ms（每行动） | {summary['mean_decision_ms']:.6f} |",
        f"| mean_episode_decision_ms（每局累计） | "
        f"{stats['mean_episode_decision_ms']:.4f} |",
        '',
        '## 记录说明',
        '',
        '- `episodes.csv`：逐局结果，列顺序与 `results/templates/episodes.csv` 一致。',
        '- `episode_details.csv`：逐局附加字段，通过 `(split, open, seed)` 连接逐局表。',
        '- `decisions.jsonl.gz`：每次金山决策（含强制返程），通过 `step_index` 连接轨迹。'
        '`value_mine` / `value_return` 为当时规划器输出的原始均分；'
        '`diagnostics` 保存预测概率、估值方法、模拟预算和候选计划。',
        '- `trajectories.jsonl.gz`：完整原始动作轨迹，`step_index` 从 1 连续递增。',
        '- `summary.json`：与公共评测器汇总字段一致；'
        '`mean_decision_ms` 是总决策纳秒除以总步数。',
        '- `run_stats.json` 和 `config.json` 保存本运行的补充统计与冻结配置。',
    ]
    if (out_dir / 'plans.csv').exists():
        lines.append('- `plans.csv`：自由采购扩展每局第 0 天选定的计划及执行统计。')
    lines += [
        '',
        '## 限制与缺失',
        '',
        f"- {metadata['missing_fields']}",
        f"- {metadata['notes']}",
        '- 未包含天气预测 `weather.csv`；本次记录聚焦策略逐局结果、轨迹和决策。',
        '',
    ]
    return '\n'.join(lines)


def export(raw_dir, out_dir):
    raw_dir = Path(raw_dir)
    out_dir = Path(out_dir)
    if not raw_dir.is_dir():
        raise FileNotFoundError(raw_dir)
    if out_dir.exists():
        raise FileExistsError(out_dir)
    metadata = json.loads((raw_dir / 'run_metadata.json').read_text(encoding='utf-8'))
    if out_dir.name != metadata['run_id']:
        raise ValueError('output directory name must match manifest run_id')
    out_dir.mkdir(parents=True)
    copied = []
    for name in DATA_FILES:
        source = raw_dir / name
        if source.exists():
            shutil.copy2(source, out_dir / name)
            copied.append(name)
    summary = json.loads((out_dir / 'summary.json').read_text(encoding='utf-8'))
    stats = json.loads((out_dir / 'run_stats.json').read_text(encoding='utf-8'))
    (out_dir / 'README.md').write_text(
        _readme(metadata, summary, stats, out_dir), encoding='utf-8')
    manifest = build_manifest(out_dir, metadata)
    (out_dir / 'manifest.json').write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return out_dir


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(export(args.raw, args.out))


if __name__ == '__main__':
    main()
