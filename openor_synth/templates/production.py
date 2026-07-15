from __future__ import annotations

from random import Random

from openor_synth.ir import InstanceIR
from openor_synth.templates.base import InstanceBundle


class ProductionTemplate:
    template_id = "production/basic/v1"
    version = "1"
    domain = "production"
    problem_type = "LP"

    def sample_parameters(self, rng: Random, difficulty_target: str) -> dict[str, object]:
        product_count = {"easy": 2, "medium": 3, "hard": 5}[difficulty_target]
        resource_count = {"easy": 1, "medium": 2, "hard": 3}[difficulty_target]
        usage = [[rng.randint(1, 5) for _ in range(product_count)] for _ in range(resource_count)]
        plan = [rng.randint(2, 8) for _ in range(product_count)]
        capacities = [sum(usage[row][col] * plan[col] for col in range(product_count)) + rng.randint(3, 12) for row in range(resource_count)]
        return {
            "product_count": product_count,
            "resource_count": resource_count,
            "usage": usage,
            "capacities": capacities,
            "profit": [rng.randint(8, 30) for _ in range(product_count)],
        }

    def build_instance(self, parameters: dict[str, object]) -> InstanceBundle:
        product_count = int(parameters["product_count"])
        resource_count = int(parameters["resource_count"])
        usage = parameters["usage"]
        capacities = parameters["capacities"]
        profit = parameters["profit"]
        assert isinstance(usage, list) and isinstance(capacities, list) and isinstance(profit, list)
        variables = [{"name": f"make_{product}", "lower_bound": 0} for product in range(product_count)]
        constraints = [
            {
                "name": f"capacity_{resource}",
                "expression": {"terms": {f"make_{product}": usage[resource][product] for product in range(product_count)}},
                "sense": "<=",
                "rhs": capacities[resource],
            }
            for resource in range(resource_count)
        ]
        ir = InstanceIR.model_validate(
            {
                "problem_id": "production_pending_id",
                "lineage_id": self.template_id,
                "template_id": self.template_id,
                "problem_type": self.problem_type,
                "variables": variables,
                "objective": {
                    "sense": "maximize",
                    "expression": {"terms": {f"make_{product}": profit[product] for product in range(product_count)}},
                },
                "constraints": constraints,
                "semantic": self.semantic_slots(parameters),
                "provenance": {"seed_source": "programmatic", "mutation_path": []},
            }
        )
        return InstanceBundle(ir=ir, parameters=parameters, constructive_solution={variable["name"]: 0.0 for variable in variables})

    def semantic_slots(self, parameters: dict[str, object]) -> dict[str, object]:
        return {"entities": ["products", "resources"], "units": {"make": "units"}, "assumptions": ["linear resource use"]}
