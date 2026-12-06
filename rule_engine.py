class BonusRuleEngine:
    """동적 가산점 및 조건 검증 규칙 엔진"""
    @staticmethod
    def evaluate(rule_config, user_items):
        """
        rule_config: {
            "group_name": "TECH_CERT",
            "calculation_type": "HIGHEST", # HIGHEST, SUM, MAX_CAP
            "max_score": 20.0,
            "max_count": 2
        }
        user_items: [{ "name": "정보처리기사", "score": 10 }, ...]
        """
        calc_type = rule_config.get("calculation_type", "SUM")
        max_score = rule_config.get("max_score", 100.0)
        max_count = rule_config.get("max_count", len(user_items))

        applied = []
        excluded = []

        if calc_type == "SAME_EXAM_HIGHEST":
            # 원문: "동일 자격시험의 경우 높은 급수 1개만 인정" — exam별로 최고 점수 1개만 적용
            best_by_exam = {}
            for item in user_items:
                key = item.get("exam") or item.get("name")
                if key not in best_by_exam or item.get("score", 0) > best_by_exam[key].get("score", 0):
                    best_by_exam[key] = item
            for item in user_items:
                key = item.get("exam") or item.get("name")
                if best_by_exam[key] is item:
                    applied.append(item)
                else:
                    excluded.append({**item, "reason": "동일 자격시험 중 높은 급수 1개만 인정"})
        elif calc_type == "HIGHEST":
            if user_items:
                # 가장 점수가 높은 1개만 적용
                best = max(user_items, key=lambda x: x.get("score", 0))
                applied.append(best)
                for item in user_items:
                    if item != best:
                        excluded.append({**item, "reason": "동일 그룹 내 최고 가점 적용 제외"})
        elif calc_type == "MAX_CAP":
            # 최대 개수 제한 후 합산
            sorted_items = sorted(user_items, key=lambda x: x.get("score", 0), reverse=True)
            for i, item in enumerate(sorted_items):
                if i < max_count:
                    applied.append(item)
                else:
                    excluded.append({**item, "reason": f"최대 인정 개수({max_count}개) 초과 제외"})
        else: # SUM
            applied = user_items

        total_score = sum(item.get("score", 0) for item in applied)
        if total_score > max_score:
            total_score = max_score

        return {
            "group_name": rule_config.get("group_name"),
            "total_score": total_score,
            "applied": applied,
            "excluded": excluded
        }

if __name__ == "__main__":
    # 테스트 검증 (한국전력기술 서류 자격 3개 입력 중 최대 2개 인정 시나리오)
    config = {
        "group_name": "TECH_CERT",
        "calculation_type": "MAX_CAP",
        "max_score": 20.0,
        "max_count": 2
    }
    inputs = [
        {"name": "자격증A", "score": 10},
        {"name": "자격증B", "score": 10},
        {"name": "자격증C", "score": 10}
    ]
    result = BonusRuleEngine.evaluate(config, inputs)
    print("Rule Engine Test Result:", result)
