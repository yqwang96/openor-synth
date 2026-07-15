from __future__ import annotations

from random import Random

from openor_synth.ir import InstanceIR
from openor_synth.templates.base import InstanceBundle


class BlendingTemplate:
    template_id = "blending/nutrient/v1"
    version = "1"
    domain = "blending"
    problem_type = "LP"

    def sample_parameters(self, rng: Random, difficulty_target: str) -> dict[str, object]:
        ingredients = {"easy": 2, "medium": 4, "hard": 7}[difficulty_target]
        nutrient = [rng.randint(2, 10) for _ in range(ingredients)]
        demand = rng.randint(20, 80)
        return {"ingredient_count": ingredients, "demand": demand, "nutrient": nutrient, "minimum_nutrient": min(nutrient) * demand, "cost": [rng.randint(1, 15) for _ in range(ingredients)]}

    def build_instance(self, parameters: dict[str, object]) -> InstanceBundle:
        ingredients, demand = int(parameters["ingredient_count"]), int(parameters["demand"])
        nutrient, minimum, cost = parameters["nutrient"], parameters["minimum_nutrient"], parameters["cost"]
        assert isinstance(nutrient, list) and isinstance(cost, list)
        variables = [{"name": f"use_i{index}", "lower_bound": 0} for index in range(ingredients)]
        ir = InstanceIR.model_validate(
            {
                "problem_id": "blending_pending_id", "lineage_id": self.template_id, "template_id": self.template_id, "problem_type": self.problem_type,
                "variables": variables,
                "objective": {"sense": "minimize", "expression": {"terms": {f"use_i{index}": cost[index] for index in range(ingredients)}}},
                "constraints": [
                    {"name": "blend_total", "expression": {"terms": {f"use_i{index}": 1 for index in range(ingredients)}}, "sense": "==", "rhs": demand},
                    {"name": "nutrient_minimum", "expression": {"terms": {f"use_i{index}": nutrient[index] for index in range(ingredients)}}, "sense": ">=", "rhs": minimum},
                ],
                "semantic": self.semantic_slots(parameters), "provenance": {"seed_source": "programmatic", "mutation_path": []},
            }
        )
        best = max(range(ingredients), key=lambda index: nutrient[index])
        solution = {variable["name"]: 0.0 for variable in variables}
        solution[f"use_i{best}"] = float(demand)
        return InstanceBundle(ir, parameters, solution)

    def semantic_slots(self, parameters: dict[str, object]) -> dict[str, object]:
        return {"entities": ["ingredients", "blend"], "units": {"use": "mass units"}, "assumptions": ["linear nutrient composition"]}
