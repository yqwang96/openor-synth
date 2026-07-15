from __future__ import annotations

from random import Random

from openor_synth.ir import InstanceIR
from openor_synth.templates.base import InstanceBundle


class KnapsackTemplate:
    template_id = "knapsack/binary/v1"
    version = "1"
    domain = "knapsack"
    problem_type = "MILP"

    def sample_parameters(self, rng: Random, difficulty_target: str) -> dict[str, object]:
        items = {"easy": 4, "medium": 8, "hard": 16}[difficulty_target]
        weight = [rng.randint(1, 15) for _ in range(items)]
        return {"item_count": items, "weight": weight, "value": [rng.randint(3, 30) for _ in range(items)], "capacity": max(1, sum(weight) // 2)}

    def build_instance(self, parameters: dict[str, object]) -> InstanceBundle:
        items, capacity = int(parameters["item_count"]), int(parameters["capacity"])
        weight, value = parameters["weight"], parameters["value"]
        assert isinstance(weight, list) and isinstance(value, list)
        variables = [{"name": f"take_i{index}", "variable_type": "binary", "lower_bound": 0, "upper_bound": 1} for index in range(items)]
        ir = InstanceIR.model_validate(
            {
                "problem_id": "knapsack_pending_id", "lineage_id": self.template_id, "template_id": self.template_id, "problem_type": self.problem_type,
                "variables": variables,
                "objective": {"sense": "maximize", "expression": {"terms": {f"take_i{index}": value[index] for index in range(items)}}},
                "constraints": [{"name": "weight_capacity", "expression": {"terms": {f"take_i{index}": weight[index] for index in range(items)}}, "sense": "<=", "rhs": capacity}],
                "semantic": self.semantic_slots(parameters), "provenance": {"seed_source": "programmatic", "mutation_path": []},
            }
        )
        return InstanceBundle(ir, parameters, {variable["name"]: 0.0 for variable in variables})

    def semantic_slots(self, parameters: dict[str, object]) -> dict[str, object]:
        return {"entities": ["items", "capacity"], "units": {"take": "binary decision"}, "assumptions": ["each item can be selected at most once"]}
