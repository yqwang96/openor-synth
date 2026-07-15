from __future__ import annotations

from random import Random

from openor_synth.ir import InstanceIR
from openor_synth.templates.base import InstanceBundle


class WorkforceTemplate:
    template_id = "workforce/coverage/v1"
    version = "1"
    domain = "workforce"
    problem_type = "MILP"

    def sample_parameters(self, rng: Random, difficulty_target: str) -> dict[str, object]:
        employees, periods = {"easy": (3, 3), "medium": (5, 6), "hard": (8, 10)}[difficulty_target]
        return {"employee_count": employees, "period_count": periods, "required": [rng.randint(1, employees) for _ in range(periods)], "cost": [[rng.randint(4, 20) for _ in range(periods)] for _ in range(employees)]}

    def build_instance(self, parameters: dict[str, object]) -> InstanceBundle:
        employees, periods = int(parameters["employee_count"]), int(parameters["period_count"])
        required, cost = parameters["required"], parameters["cost"]
        assert isinstance(required, list) and isinstance(cost, list)

        def name(employee: int, period: int) -> str:
            return f"work_e{employee}_p{period}"

        variables = [{"name": name(employee, period), "variable_type": "binary", "lower_bound": 0, "upper_bound": 1} for employee in range(employees) for period in range(periods)]
        constraints = [
            {"name": f"coverage_{period}", "expression": {"terms": {name(employee, period): 1 for employee in range(employees)}}, "sense": ">=", "rhs": required[period]}
            for period in range(periods)
        ] + [
            {"name": f"employee_limit_{employee}", "expression": {"terms": {name(employee, period): 1 for period in range(periods)}}, "sense": "<=", "rhs": periods}
            for employee in range(employees)
        ]
        ir = InstanceIR.model_validate({"problem_id": "workforce_pending_id", "lineage_id": self.template_id, "template_id": self.template_id, "problem_type": self.problem_type, "variables": variables, "objective": {"sense": "minimize", "expression": {"terms": {name(employee, period): cost[employee][period] for employee in range(employees) for period in range(periods)}}}, "constraints": constraints, "semantic": self.semantic_slots(parameters), "provenance": {"seed_source": "programmatic", "mutation_path": []}})
        solution = {variable["name"]: 0.0 for variable in variables}
        for period, count in enumerate(required):
            for employee in range(count):
                solution[name(employee, period)] = 1.0
        return InstanceBundle(ir, parameters, solution)

    def semantic_slots(self, parameters: dict[str, object]) -> dict[str, object]:
        return {"entities": ["employees", "periods"], "units": {"work": "binary shift"}, "assumptions": ["coverage is additive"]}
