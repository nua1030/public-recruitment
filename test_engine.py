import unittest
from rule_engine import BonusRuleEngine

class TestBonusRuleEngine(unittest.TestCase):
    def test_max_cap_rule(self):
        # 한국전력기술 서류 자격 3개 입력, 최대 2개(20점) 인정
        config = {"group_name": "TECH", "calculation_type": "MAX_CAP", "max_score": 20, "max_count": 2}
        items = [{"name": "A", "score": 10}, {"name": "B", "score": 10}, {"name": "C", "score": 10}]
        res = BonusRuleEngine.evaluate(config, items)
        self.assertEqual(len(res["applied"]), 2)
        self.assertEqual(len(res["excluded"]), 1)
        self.assertEqual(res["total_score"], 20)

    def test_highest_rule(self):
        # 코레일테크/대전교통공사 필기 자격증 중 최고 1개
        config = {"group_name": "CERT", "calculation_type": "HIGHEST", "max_score": 5, "max_count": 1}
        items = [{"name": "일반기계기사", "score": 5}, {"name": "전기기사", "score": 3}]
        res = BonusRuleEngine.evaluate(config, items)
        self.assertEqual(len(res["applied"]), 1)
        self.assertEqual(res["applied"][0]["name"], "일반기계기사")
        self.assertEqual(len(res["excluded"]), 1)

class TestSameExamHighest(unittest.TestCase):
    def test_same_exam_keeps_only_highest_level(self):
        # 원문: "동일 자격시험의 경우 높은 급수 1개만 인정"
        config = {"group_name": "한국사능력검정시험", "calculation_type": "SAME_EXAM_HIGHEST", "max_score": 10, "max_count": 1}
        items = [{"name": "한국사능력검정시험 2급", "score": 5, "exam": "한국사"},
                 {"name": "한국사능력검정시험 1급", "score": 10, "exam": "한국사"}]
        res = BonusRuleEngine.evaluate(config, items)
        self.assertEqual([i["name"] for i in res["applied"]], ["한국사능력검정시험 1급"])
        self.assertEqual(res["total_score"], 10)
        self.assertEqual(res["excluded"][0]["reason"], "동일 자격시험 중 높은 급수 1개만 인정")


if __name__ == "__main__":
    unittest.main()
