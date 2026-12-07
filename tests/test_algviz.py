import json
import subprocess
import importlib.util
from pathlib import Path
import sys
import unittest

path = Path(__file__).resolve().parents[1] / 'examples/algorithm-lab/bucket-sort/visualizer.py'
spec = importlib.util.spec_from_file_location('visualizer', path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

PUBLIC = [8, 3, 1, 7, 4, 9, 2, 6, 3, 5, 1, 8]
SOLUTION = (path.parents[2] / 'solutions/bucket_sort.py').read_text()


def run(values, n=3, index=None, sort=True):
    """Drive the operations directly, the way a correct BUCKET-SORT(A, n) would."""
    index = index or (lambda v: n * v // 10)
    events = []
    viz = module.Visualizer(values, events.append, n)
    buckets = [viz.create_bucket() for _ in range(n)]
    for card in viz.cards:
        viz.insert(card, buckets[index(int(card))])
    if sort:
        for bucket in buckets:
            viz.insertion_sort(bucket)
    viz.concatenate(buckets)
    return events


def run_runner(code, values, n=3):
    result = subprocess.run([sys.executable, str(path.with_name('runner.py'))],
                            input=json.dumps({'code': code, 'values': values, 'n': n}),
                            text=True, capture_output=True, check=True, timeout=5)
    return [json.loads(line[len(module.EVENT_PREFIX):]) for line in result.stdout.splitlines()]


class AlgorithmTests(unittest.TestCase):
    def test_student_runner_with_provided_and_custom_sort(self):
        source = """def bucket_sort(A, n):
    B = [create_bucket() for i in range(n)]
    for i in range(len(A)):
        insert(A[i], B[int(n * (A[i] / 10))])
    for i in range(n):
        insertion_sort(B[i])
    return concatenate(B)
"""
        custom = """
def insertion_sort(bucket):
    for i in range(1, len(bucket)):
        j = i
        while j > 0 and compare(bucket[j - 1], bucket[j]) > 0:
            swap(bucket, j - 1, j)
            j -= 1
"""
        for suffix in ('', custom, '\ndef insertion_sort(bucket):\n    pass\n'):
            for values in ([3, 1, 3, 2, 9, 7], [], [5]):
                with self.subTest(custom=suffix, values=values):
                    events = run_runner(source + suffix, values)
                    self.assertNotIn('error', [event['op'] for event in events])
                    if 'pass' in suffix and len(values) > 1:
                        # A student's no-op must really override the provided algorithm.
                        with self.assertRaisesRegex(ValueError, 'Sort each bucket'):
                            module.validate(values, events, 3)
                    else:
                        self.assertTrue(module.validate(values, events, 3))
                        if len(values) > 1:
                            self.assertIn('compare', [event['op'] for event in events])
                            self.assertIn('swap', [event['op'] for event in events])

    def test_reference_solution_for_several_n(self):
        lines = SOLUTION.splitlines()
        cases = [(PUBLIC, 3), ([], 3), ([5] * 8, 5), (list(range(9, 0, -1)), 2), (PUBLIC, 10), (PUBLIC, 1)]
        for values, n in cases:
            for code in (SOLUTION, SOLUTION.split('# Optional')[0]):
                with self.subTest(values=values, n=n, own_sort='# Optional' in code):
                    events = run_runner(code, values, n)
                    self.assertTrue(module.validate(values, events, n))
                    start = events[0]
                    self.assertEqual((start['op'], start['n']), ('start', n))
                    self.assertNotIn('line', start)
                    # Steps carry the student's source line so the editor can highlight it.
                    for event in events:
                        if event['op'] in ('create', 'move', 'collect'):
                            call = {'create': 'create_bucket', 'move': 'insert', 'collect': 'concatenate'}[event['op']]
                            self.assertIn(call, lines[event['line'] - 1])

    def test_elements_are_plain_numbers_that_remember_their_card(self):
        viz = module.Visualizer([8, 8, 3], lambda event: None, 3)
        A = viz.cards
        self.assertEqual((A[0], A[1], A[2]), (8, 8, 3))
        self.assertEqual((sum(A), sorted(A), 3 * (A[0] / 10)), (19, [3, 8, 8], 3 * 0.8))
        self.assertEqual(A[0], A[1])
        self.assertIsNot(A[0], A[1])  # equal numbers, different cards
        B = [viz.create_bucket() for _ in range(3)]
        viz.insert(A[1], B[2])  # the second 8, not the first one with the same value
        self.assertEqual([c.id for c in viz.remaining], [0, 2])
        with self.assertRaisesRegex(ValueError, 'elements of A|element of A'):
            viz.insert(A[0] + 0, B[2])  # a calculated number is not an element of A
        with self.assertRaisesRegex(ValueError, 'exactly once'):
            viz.insert(A[1], B[2])

    def test_float_formula_is_always_accepted(self):
        for n in range(1, 11):
            for value in range(1, 10):
                self.assertIn(int(n * (value / 10)), module.expected_buckets(value, n))

    def test_steps_carry_variables(self):
        move = next(e for e in run_runner(SOLUTION, [8, 3, 1]) if e['op'] == 'move')
        self.assertEqual(move['vars']['index'], '2')
        self.assertEqual(move['vars']['B'], '[[], [], []]')
        self.assertEqual(move['vars']['n'], '3')
        first, last = move['scope']
        self.assertTrue(first <= move['line'] <= last)
        swap = next(e for e in run_runner(SOLUTION, [3, 2, 1]) if e['op'] == 'swap')
        self.assertEqual(set(swap['vars']) & {'i', 'j'}, {'i', 'j'})  # own insertion_sort loop variables

    def test_crash_is_reported_with_line_and_variables(self):
        code = '''def bucket_sort(A, n):
    B = [create_bucket() for i in range(n)]
    for i in range(len(A)):
        index = A[i] // 2
        insert(A[i], B[index])
    return concatenate(B)
'''
        crash = run_runner(code, [8, 3, 1])[-1]
        self.assertEqual(crash['op'], 'error')
        self.assertIn('IndexError', crash['message'])
        self.assertEqual((crash['line'], crash['vars']['index']), (5, '4'))

    def test_syntax_error_reports_line(self):
        crash = run_runner('def bucket_sort(A, n):\n    x = (\n', [1])[-1]
        self.assertEqual(crash['op'], 'error')
        self.assertIn('SyntaxError', crash['message'])

    def test_concatenate_takes_the_list_of_buckets_and_returns_it(self):
        code = '''def bucket_sort(A, n):
    B = [create_bucket() for i in range(n)]
    for i in range(len(A)):
        insert(A[i], B[n * A[i] // 10])
    for i in range(n):
        insertion_sort(B[i])
    %s
'''
        values = [8, 3, 1, 7, 4, 9, 2, 6]
        events = run_runner(code % 'return concatenate(B)', values)
        self.assertEqual([e['op'] for e in events].count('collect'), 3)  # one step per bucket, in order
        self.assertEqual({e['line'] for e in events if e['op'] == 'collect'}, {7})
        self.assertTrue(module.validate(values, events, 3))
        one_by_one = run_runner(code % 'concatenate(B[0]); return concatenate(B[1:])', values)
        self.assertTrue(module.validate(values, one_by_one, 3))
        with self.assertRaisesRegex(ValueError, 'in order'):
            module.validate(values, run_runner(code % 'return concatenate(B[::-1])', values), 3)
        self.assertEqual(run_runner(code % 'return concatenate(5)', values)[-1]['op'], 'error')

    def test_missing_return_is_reported(self):
        code = '''def bucket_sort(A, n):
    B = [create_bucket() for i in range(n)]
    for i in range(len(A)):
        insert(A[i], B[n * A[i] // 10])
    for i in range(n):
        insertion_sort(B[i])
    %s
'''
        crash = run_runner(code % 'concatenate(B)', [8, 3, 1])[-1]
        self.assertEqual(crash['op'], 'error')
        self.assertIn('return concatenate(B)', crash['message'])
        crash = run_runner(code % 'pass', [8, 3, 1])[-1]
        self.assertIn('Call concatenate(B)', crash['message'])

    def test_bucket_reads_and_recorded_mutations(self):
        viz = module.Visualizer([2, 1], lambda event: None, 3)
        b = viz.create_bucket('Any label')
        for card in viz.cards:
            viz.insert(card, b)
        self.assertEqual(len(b), 2)
        self.assertEqual(int(b[0]), 2)
        with self.assertRaises(TypeError):
            b[0] = b[1]
        viz.swap(b, 0, 1)
        self.assertEqual(int(b[0]), 1)
        foreign = module.Visualizer([], lambda event: None, 3).create_bucket('Other run')
        with self.assertRaises(ValueError):
            viz.concatenate(foreign)

    def test_default_label_matches_pseudocode_notation(self):
        events = []
        viz = module.Visualizer([], events.append, 2)
        viz.create_bucket()
        viz.create_bucket('1–3')
        self.assertEqual([e['label'] for e in events if e['op'] == 'create'], ['B[0]', '1–3'])

    def test_correct_and_edge_cases(self):
        cases = [([], 3), ([1], 3), ([9, 1, 9, 1], 4), ([5] * 8, 5), (list(range(9, 0, -1)), 2),
                 (PUBLIC, 3), (PUBLIC, 10), (PUBLIC, 1)]
        for values, n in cases:
            with self.subTest(values=values, n=n):
                self.assertTrue(module.validate(values, run(values, n), n))

    def test_wrong_bucket_rejected_even_if_output_sorted(self):
        with self.assertRaisesRegex(ValueError, r'belongs in B\[⌊n · A\[i\]⌋\]'):
            module.validate([1, 4, 9], run([1, 4, 9], index=lambda v: 0), 3)

    def test_formula_must_use_n(self):
        # (value - 1) // 3 gives valid ranges for n = 3 but is wrong for n = 4.
        with self.assertRaisesRegex(ValueError, 'belongs in'):
            module.validate([9], run([9], n=4, index=lambda v: (v - 1) // 3), 4)

    def test_exactly_n_buckets(self):
        viz = module.Visualizer([1], lambda event: None, 3)
        for _ in range(module.MAX_BUCKETS):
            viz.create_bucket()
        with self.assertRaisesRegex(ValueError, 'At most'):
            viz.create_bucket()
        with self.assertRaisesRegex(ValueError, 'exactly n = 3'):
            module.validate([1], run([1], n=4), 3)
        with self.assertRaisesRegex(ValueError, 'Create n = 3 buckets'):
            module.validate([], run([], n=2), 3)

    def test_runner_reports_more_buckets_than_n(self):
        code = SOLUTION.replace('def bucket_sort(A, n):\n', 'def bucket_sort(A, n):\n    n = 5\n', 1)
        events = run_runner(code, [8, 3, 1], 3)
        self.assertEqual(len([e for e in events if e['op'] == 'create']), 5)
        self.assertEqual(events[-1]['op'], 'error')
        self.assertIn('5 buckets, but n = 3', events[-1]['message'])

    def test_unsorted_bucket_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Sort each bucket'):
            module.validate([2, 1, 5], run([2, 1, 5], sort=False), 3)

    def test_missing_and_duplicate_cards_rejected(self):
        with self.assertRaises(ValueError):
            module.validate([1, 2], run([1, 2])[:-1], 3)
        viz = module.Visualizer([1], lambda event: None, 3)
        b = viz.create_bucket()
        viz.insert(viz.cards[0], b)
        with self.assertRaisesRegex(ValueError, 'exactly once'):
            viz.insert(viz.cards[0], b)

    def test_trace_limit(self):
        viz = module.Visualizer([1], lambda event: None, 3)
        with self.assertRaisesRegex(ValueError, 'Operation limit'):
            for _ in range(401):
                viz.compare(viz.cards[0], viz.cards[0])

    def test_forged_card_id(self):
        events = run([1])
        next(e for e in events if e['op'] == 'move')['card'] = -1
        with self.assertRaisesRegex(ValueError, 'Invalid card'):
            module.validate([1], events, 3)


if __name__ == '__main__':
    unittest.main()
