import random
import unittest
from dataclasses import replace

from agent_economy.sim import MECHANISMS, Config, Task, gini, make_agents, make_bid, simulate

SMALL = Config(ticks=400, warmup=50, tail=50)


class SimTest(unittest.TestCase):
    def test_same_seed_same_result(self):
        for m in MECHANISMS:
            self.assertEqual(simulate(m, SMALL, 7), simulate(m, SMALL, 7))

    def test_rates_partition_tasks(self):
        for m in MECHANISMS:
            r = simulate(m, SMALL, 1)
            self.assertLessEqual(r['completion_rate'] + r['abandon_rate'] + r['expire_rate'], 1.0 + 1e-9)
            self.assertGreater(r['completion_rate'], 0.5)

    def test_markets_never_pay_over_budget(self):
        for m in ('lowest_price', 'reputation'):
            self.assertLessEqual(simulate(m, SMALL, 2)['spend_pct_budget'], 1.0)

    def test_central_agents_never_go_bust(self):
        self.assertEqual(simulate('central', SMALL, 3)['survivors'], SMALL.n_agents)

    def test_bid_respects_budget_and_capital(self):
        agent = make_agents(SMALL, random.Random(0))[0]
        task = Task(id=0, type=0, difficulty=0.2, work=2.0, budget=6.0, value=9.0, arrival=0)
        bid = make_bid(agent, task, SMALL)
        if bid is not None:
            self.assertLessEqual(bid, task.budget)
        agent.capital = 0.0
        self.assertIsNone(make_bid(agent, task, SMALL))
        agent.capital = 50.0
        self.assertIsNone(make_bid(agent, replace(task, budget=0.01), SMALL))

    def test_gini(self):
        self.assertEqual(gini([1, 1, 1, 1]), 0.0)
        self.assertAlmostEqual(gini([0, 0, 0, 1]), 0.75)
        self.assertEqual(gini([0, 0]), 0.0)


if __name__ == '__main__':
    unittest.main()
