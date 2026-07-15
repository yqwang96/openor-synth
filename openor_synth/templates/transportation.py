from __future__ import annotations

from random import Random

from openor_synth.ir import InstanceIR
from openor_synth.templates.base import InstanceBundle


class TransportationTemplate:
    template_id = "transportation/balanced/v1"
    version = "1"
    domain = "transportation"
    problem_type = "LP"

    def sample_parameters(self, rng: Random, difficulty_target: str) -> dict[str, object]:
        source_count, customer_count = {"easy": (2, 2), "medium": (3, 3), "hard": (4, 5)}[difficulty_target]
        demand = [rng.randint(4, 15) for _ in range(customer_count)]
        remaining = sum(demand)
        supply: list[int] = []
        for source in range(source_count - 1):
            allocation = rng.randint(0, remaining)
            supply.append(allocation)
            remaining -= allocation
        supply.append(remaining)
        rng.shuffle(supply)
        return {
            "source_count": source_count,
            "customer_count": customer_count,
            "supply": supply,
            "demand": demand,
            "cost": [[rng.randint(1, 20) for _ in range(customer_count)] for _ in range(source_count)],
        }

    def build_instance(self, parameters: dict[str, object]) -> InstanceBundle:
        source_count = int(parameters["source_count"])
        customer_count = int(parameters["customer_count"])
        supply = parameters["supply"]
        demand = parameters["demand"]
        cost = parameters["cost"]
        assert isinstance(supply, list) and isinstance(demand, list) and isinstance(cost, list)
        def name(source: int, customer: int) -> str:
            return f"ship_s{source}_c{customer}"
        variables = [{"name": name(source, customer), "lower_bound": 0} for source in range(source_count) for customer in range(customer_count)]
        constraints = [
            {
                "name": f"supply_{source}",
                "expression": {"terms": {name(source, customer): 1 for customer in range(customer_count)}},
                "sense": "<=",
                "rhs": supply[source],
            }
            for source in range(source_count)
        ] + [
            {
                "name": f"demand_{customer}",
                "expression": {"terms": {name(source, customer): 1 for source in range(source_count)}},
                "sense": "==",
                "rhs": demand[customer],
            }
            for customer in range(customer_count)
        ]
        ir = InstanceIR.model_validate(
            {
                "problem_id": "transportation_pending_id",
                "lineage_id": self.template_id,
                "template_id": self.template_id,
                "problem_type": self.problem_type,
                "variables": variables,
                "objective": {
                    "sense": "minimize",
                    "expression": {
                        "terms": {name(source, customer): cost[source][customer] for source in range(source_count) for customer in range(customer_count)}
                    },
                },
                "constraints": constraints,
                "semantic": self.semantic_slots(parameters),
                "provenance": {"seed_source": "programmatic", "mutation_path": []},
            }
        )
        solution = {variable["name"]: 0.0 for variable in variables}
        remaining_supply = list(supply)
        for customer, required in enumerate(demand):
            for source in range(source_count):
                allocation = min(remaining_supply[source], required)
                solution[name(source, customer)] = float(allocation)
                remaining_supply[source] -= allocation
                required -= allocation
                if required == 0:
                    break
        return InstanceBundle(ir=ir, parameters=parameters, constructive_solution=solution)

    def semantic_slots(self, parameters: dict[str, object]) -> dict[str, object]:
        return {"entities": ["sources", "customers"], "units": {"ship": "units"}, "assumptions": ["balanced demand and supply"]}
