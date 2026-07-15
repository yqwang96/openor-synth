from __future__ import annotations

from random import Random

from openor_synth.ir import InstanceIR
from openor_synth.templates.base import InstanceBundle


class FacilityLocationTemplate:
    template_id = "facility_location/capacitated/v1"
    version = "1"
    domain = "facility_location"
    problem_type = "MILP"

    def sample_parameters(self, rng: Random, difficulty_target: str) -> dict[str, object]:
        facilities, customers = {"easy": (2, 2), "medium": (3, 4), "hard": (5, 7)}[difficulty_target]
        demand = [rng.randint(4, 15) for _ in range(customers)]
        total = sum(demand)
        capacity = [rng.randint(max(1, total // facilities), total) for _ in range(facilities)]
        capacity[-1] += max(0, total - sum(capacity))
        return {"facility_count": facilities, "customer_count": customers, "capacity": capacity, "demand": demand, "fixed_cost": [rng.randint(20, 100) for _ in range(facilities)], "shipping_cost": [[rng.randint(1, 20) for _ in range(customers)] for _ in range(facilities)]}

    def build_instance(self, parameters: dict[str, object]) -> InstanceBundle:
        facilities, customers = int(parameters["facility_count"]), int(parameters["customer_count"])
        capacity, demand, fixed, shipping = parameters["capacity"], parameters["demand"], parameters["fixed_cost"], parameters["shipping_cost"]
        assert isinstance(capacity, list) and isinstance(demand, list) and isinstance(fixed, list) and isinstance(shipping, list)

        def ship(facility: int, customer: int) -> str:
            return f"ship_f{facility}_c{customer}"

        variables = [{"name": f"open_f{facility}", "variable_type": "binary", "lower_bound": 0, "upper_bound": 1} for facility in range(facilities)] + [{"name": ship(facility, customer), "lower_bound": 0} for facility in range(facilities) for customer in range(customers)]
        constraints = [
            {"name": f"capacity_{facility}", "expression": {"terms": {**{ship(facility, customer): 1 for customer in range(customers)}, f"open_f{facility}": -capacity[facility]}}, "sense": "<=", "rhs": 0}
            for facility in range(facilities)
        ] + [
            {"name": f"demand_{customer}", "expression": {"terms": {ship(facility, customer): 1 for facility in range(facilities)}}, "sense": "==", "rhs": demand[customer]}
            for customer in range(customers)
        ]
        terms = {f"open_f{facility}": fixed[facility] for facility in range(facilities)} | {ship(facility, customer): shipping[facility][customer] for facility in range(facilities) for customer in range(customers)}
        ir = InstanceIR.model_validate({"problem_id": "facility_location_pending_id", "lineage_id": self.template_id, "template_id": self.template_id, "problem_type": self.problem_type, "variables": variables, "objective": {"sense": "minimize", "expression": {"terms": terms}}, "constraints": constraints, "semantic": self.semantic_slots(parameters), "provenance": {"seed_source": "programmatic", "mutation_path": []}})
        solution, remaining = ({variable["name"]: 0.0 for variable in variables}, list(capacity))
        for customer, required in enumerate(demand):
            for facility in range(facilities):
                amount = min(remaining[facility], required)
                solution[ship(facility, customer)] = float(amount)
                if amount:
                    solution[f"open_f{facility}"] = 1.0
                remaining[facility] -= amount
                required -= amount
                if required == 0:
                    break
        return InstanceBundle(ir, parameters, solution)

    def semantic_slots(self, parameters: dict[str, object]) -> dict[str, object]:
        return {"entities": ["facilities", "customers"], "units": {"open": "binary decision", "ship": "units"}, "assumptions": ["capacitated facilities"]}
