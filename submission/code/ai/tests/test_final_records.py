import csv
import json
import tempfile
import unittest
from pathlib import Path

from ai.planning.agent import Agent
from ai.planning.experiments.final_export import export
from ai.planning.experiments.final_test import (DETAIL_FIELDS, EPISODE_FIELDS,
                                                PLAN_FIELDS, ROOT, _summary,
                                                play)
from ai.planning.joint_agent import JointAgent


class FinalRecordTests(unittest.TestCase):
    def test_play_records_are_consistent(self):
        agent = Agent(samples=16, max_mines=1, seed=17)
        result = play(2000000, agent, run_id='fixture', agent_label='fixture',
                      split='test')
        episode = result['episode']
        self.assertEqual(tuple(episode), tuple(EPISODE_FIELDS))
        self.assertEqual(tuple(result['details']), tuple(DETAIL_FIELDS))
        self.assertEqual(episode['steps'], len(result['trajectories']))
        self.assertEqual(
            [row['step_index'] for row in result['trajectories']],
            list(range(1, episode['steps'] + 1)))
        self.assertEqual(sum(row['decision_ns'] for row in result['trajectories']),
                         episode['decision_ns'])
        self.assertTrue(result['trajectories'][-1]['done'])
        self.assertEqual(result['trajectories'][-1]['end'], episode['end'])
        for decision in result['decisions']:
            self.assertIn(decision['choice'], ('mine', 'return'))
            self.assertEqual(decision['choices'],
                             ['mine', 'return'] if 'mine' in
                             result['trajectories'][decision['step_index'] - 1]
                             ['legal']['actions'] else ['return'])
        summary = _summary([episode], 1.0)
        self.assertEqual(summary['episodes'], 1)
        self.assertEqual(summary['split'], 'test')
        self.assertTrue(summary['open'])

    def test_joint_plan_and_decision_record(self):
        agent = JointAgent(samples=4, pre_samples=2, top=4, max_mines=2)
        result = play(2000000, agent, run_id='fixture', agent_label='fixture',
                      split='test')
        self.assertIsNotNone(result['plan'])
        self.assertEqual(tuple(result['plan']), tuple(PLAN_FIELDS))
        self.assertTrue(result['decisions'])
        for decision in result['decisions']:
            self.assertEqual(decision['diagnostics']['value_method'],
                             'day0_joint_plan_monte_carlo')

    def test_exporter_writes_manifest_readme_and_copies_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / 'raw'
            raw.mkdir()
            metadata = {
                'run_id': 'fixture-run',
                'agent': 'fixture',
                'variant': 'fixture-v1',
                'model_version': 'ignored',
                'source_commit': 'a' * 40,
                'rules_commit': 'b' * 40,
                'dirty_tree': False,
                'started_at': '2026-12-22T08:00:00+00:00',
                'finished_at': '2026-12-22T08:01:00+00:00',
                'environment': {'python_version': '3', 'dependencies': {},
                                'os': 'test', 'cpu': 'test', 'gpu': None},
                'config': {'agent_config': {'model_seed': 17}},
                'hyperparameters': {'model_seed': 17},
                'validation': {'seed_first': 1, 'seed_last': 2,
                               'mean_score': 3.0},
                'evaluation': {'split': 'test', 'open': True,
                               'seed_first': 2000000, 'seed_last': 2000000,
                               'episodes': 1, 'evaluation_rng': 17,
                               'exploration_enabled': False,
                               'learning_enabled': False, 'pack': None,
                               'route_rule': None, 'refill_rule': None,
                               'decision_scope': None, 'timing_scope': None},
                'description': 'fixture description',
                'command': '/Users/example/bin/python -m fixture',
                'trace_coverage': 'all',
                'missing_fields': 'none',
                'notes': 'fixture notes',
            }
            (raw / 'run_metadata.json').write_text(json.dumps(metadata),
                                                   encoding='utf-8')
            (raw / 'config.json').write_text('{}', encoding='utf-8')
            (raw / 'summary.json').write_text(json.dumps({
                'episodes': 1, 'mean_score': 1.0, 'gold_rate': 1.0,
                'empty_rate': 0.0, 'death_rate': 0.0, 'timeout_rate': 0.0,
                'mine_rate': 1.0, 'mean_score_given_mine': 1.0,
                'mean_decision_ms': 0.5}), encoding='utf-8')
            (raw / 'run_stats.json').write_text(
                json.dumps({'mean_episode_decision_ms': 0.5}), encoding='utf-8')
            (raw / 'episodes.csv').write_text(
                ','.join(EPISODE_FIELDS) + '\n', encoding='utf-8')
            out = root / 'fixture-run'
            export(raw, out)
            manifest = json.loads((out / 'manifest.json').read_text(
                encoding='utf-8'))
            self.assertEqual(manifest['run_id'], 'fixture-run')
            self.assertEqual(manifest['source_commit'], 'a' * 40)
            self.assertEqual(manifest['evaluation']['seed_first'], 2000000)
            self.assertEqual(manifest['commands']['evaluate'],
                             'python3 -m fixture')
            self.assertIn('episodes.csv', manifest['artifacts']['outputs'])
            self.assertIn('manifest.json', [p.name for p in out.iterdir()])
            self.assertTrue((out / 'README.md').exists())
            self.assertTrue((out / 'summary.json').exists())

    def test_exporter_rejects_wrong_directory_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / 'raw'
            raw.mkdir()
            (raw / 'run_metadata.json').write_text(
                json.dumps({'run_id': 'expected'}), encoding='utf-8')
            with self.assertRaises(ValueError):
                export(raw, root / 'other')

    def test_columns_match_formal_templates(self):
        with (ROOT / 'results/templates/episodes.csv').open(encoding='utf-8') as f:
            self.assertEqual(next(csv.reader(f)), EPISODE_FIELDS)
        template = json.loads((ROOT / 'results/templates/manifest.json').read_text(
            encoding='utf-8'))
        self.assertEqual(set(template), {
            'schema_version', 'run_id', 'agent', 'variant', 'model_version',
            'source_commit', 'rules_commit', 'split_version', 'started_at',
            'finished_at', 'dirty_tree', 'environment', 'training',
            'validation', 'evaluation', 'commands', 'artifacts',
            'trace_coverage', 'missing_fields', 'notes'})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / 'fixture-run'
            out.mkdir()
            (out / 'config.json').write_text('{}', encoding='utf-8')
            (out / 'episodes.csv').write_text('', encoding='utf-8')
            from ai.planning.experiments.final_export import build_manifest
            metadata = {
                'run_id': 'fixture-run', 'agent': 'a', 'variant': 'v',
                'source_commit': 'a' * 40, 'rules_commit': 'b' * 40,
                'dirty_tree': False, 'started_at': 't', 'finished_at': 't',
                'environment': {}, 'config': {'agent_config': {}},
                'hyperparameters': {}, 'validation': {},
                'evaluation': {'split': 'test', 'open': True,
                               'seed_first': 1, 'seed_last': 1,
                               'episodes': 1, 'evaluation_rng': 17,
                               'exploration_enabled': False,
                               'learning_enabled': False},
                'command': 'cmd', 'trace_coverage': 'all',
                'missing_fields': 'none', 'notes': 'none',
            }
            manifest = build_manifest(out, metadata)
            self.assertEqual(set(manifest), set(template))


if __name__ == '__main__':
    unittest.main()
