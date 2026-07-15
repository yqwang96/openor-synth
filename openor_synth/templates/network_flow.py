from __future__ import annotations

from random import Random

from openor_synth.ir import InstanceIR
from openor_synth.templates.base import InstanceBundle


class NetworkFlowTemplate:
    template_id = "network_flow/source_sink/v1"
    version = "1"
    domain = "network_flow"
    problem_type = "LP"

    def sample_parameters(self, rng: Random, difficulty_target: str) -> dict[str, object]:
        sources, sinks = {"easy": (2, 2), "medium": (3, 4), "hard": (5, 7)}[difficulty_target]
        demand = [rng.randint(3, 12) for _ in range(sinks)]
        remaining, supply = sum(demand), []
        for _ in range(sources - 1):
            allocation = rng.randint(0, remaining)
            supply.append(allocation)
            remaining -= allocation
        supply.append(remaining)
        rng.shuffle(supply)
        return {"source_count": sources, "sink_count": sinks, "supply": supply, "demand": demand, "cost": [[rng.randint(1, 20) for _ in range(sinks)] for _ in range(sources)]}

    def build_instance(self, parameters: dict[str, object]) -> InstanceBundle:
        sources, sinks = int(parameters["source_count"]), int(parameters["sink_count"])
        supply, demand, cost = parameters["supply"], parameters["demand"], parameters["cost"]
        assert isinstance(supply, list) and isinstance(demand, list) and isinstance(cost, list)

        def arc(source: int, sink: int) -> str:
            return f"flow_s{source}_t{sink}"

        variables = [{"name": arc(source, sink), "lower_bound": 0} for source in range(sources) for sink in range(sinks)]
        constraints = [
            {"name": f"source_balance_{source}", "expression": {"terms": {arc(source, sink): 1 for sink in range(sinks)}}, "sense": "<=", "rhs": supply[source]}
            for source in range(sources)
        ] + [
            {"name": f"sink_demand_{sink}", "expression": {"terms": {arc(source, sink): 1 for source in range(sources)}}, "sense": "==", "rhs": demand[sink]}
            for sink in range(sinks)
        ]
        ir = InstanceIR.model_validate({"problem_id": "network_flow_pending_id", "lineage_id": self.template_id, "template_id": self.template_id, "problem_type": self.problem_type, "variables": variables, "objective": {"sense": "minimize", "expression": {"terms": {arc(source, sink): cost[source][sink] for source in range(sources) for sink in range(sinks)}}}, "constraints": constraints, "semantic": self.semantic_slots(parameters), "provenance": {"seed_source": "programmatic", "mutation_path": []}})
        solution, remaining_supply = ({variable["name"]: 0.0 for variable in variables}, list(supply))
        for sink, required in enumerate(demand):
            for source in range(sources):
                amount = min(remaining_supply[source], required)
                solution[arc(source, sink)] = float(amount)
                remaining_supply[source] -= amount
                required -= amount
                if required == 0:
                    break
        return InstanceBundle(ir, parameters, solution)

    def semantic_slots(self, parameters: dict[str, object]) -> dict[str, object]:
        return {"entities": ["source nodes", "sink nodes", "arcs"], "units": {"flow": "units"}, "assumptions": ["single-commodity flow"]}
