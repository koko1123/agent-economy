import unittest

from agent_economy.real.collect import parse_bid
from agent_economy.real.replay import MECHANISMS, Cell, Cfg, Matrix, baselines, calibration, simulate
from agent_economy.real.tasks import grade, make_tasks


def toy_matrix() -> Matrix:
    tasks = make_tasks(30)
    # Agent 0 is always right and dear, agent 1 is right on easy tasks and cheap, agent 2 is always wrong.
    def cell(agent: int, t) -> Cell:
        correct = agent == 0 or (agent == 1 and t.difficulty < 0.5)
        usd = (0.004, 0.0005, 0.0005)[agent]
        return Cell(confidence=0.9, est_tokens=500, bid_usd=usd / 10, bid_s=1.0, correct=correct, usd=usd, seconds=5.0, tokens_in=200)

    names = ['strong', 'cheap', 'broken']
    return Matrix(names, tasks, [[cell(a, t) for t in tasks] for a in range(3)], {n: [1.0, 4.0] for n in names})


class TaskTest(unittest.TestCase):
    def test_tasks_are_deterministic_and_typed(self):
        a, b = make_tasks(12), make_tasks(12)
        self.assertEqual(a, b)
        self.assertEqual({t.type for t in a}, {'arith', 'trace', 'string'})

    def test_grade_reads_the_last_answer_line(self):
        task = make_tasks(1)[0]
        self.assertTrue(grade(task, f'working...\nANSWER: 12\nno wait\nANSWER: {task.answer}'))
        self.assertTrue(grade(task, f'**ANSWER: {task.answer}**'))
        self.assertFalse(grade(task, f'the answer is {task.answer}'))
        self.assertFalse(grade(task, 'ANSWER: definitely wrong'))

    def test_parse_bid(self):
        self.assertEqual(parse_bid('```json\n{"confidence": 0.85, "tokens": 400}\n```'), (0.85, 400))
        self.assertEqual(parse_bid(''), (None, None))
        self.assertEqual(parse_bid('{"confidence": 7}')[0], 1.0)


class ReplayTest(unittest.TestCase):
    def test_replay_is_deterministic_and_bounded(self):
        m, cfg = toy_matrix(), Cfg(stream=200)
        for mech in MECHANISMS:
            r = simulate(mech, m, cfg, 3)
            self.assertEqual(r, simulate(mech, m, cfg, 3))
            self.assertLessEqual(r['completion_rate'] + r['abandon_rate'] + r['expire_rate'], 1.0 + 1e-9)
            self.assertGreater(r['completion_rate'], 0.3)

    def test_central_has_no_bid_cost(self):
        self.assertEqual(simulate('central', toy_matrix(), Cfg(stream=200), 1)['bid_share_of_burn'], 0.0)
        self.assertGreater(simulate('lowest_price', toy_matrix(), Cfg(stream=200), 1)['bid_share_of_burn'], 0.0)

    def test_baselines_and_calibration(self):
        m = toy_matrix()
        base = baselines(m, Cfg())
        self.assertEqual(base['strong']['accuracy'], 1.0)
        self.assertEqual(base['broken']['accuracy'], 0.0)
        self.assertGreaterEqual(base['oracle']['welfare_per_task'], max(base[a]['welfare_per_task'] for a in m.agents))
        self.assertIsNone(calibration(m)['strong']['auc'])


if __name__ == '__main__':
    unittest.main()
