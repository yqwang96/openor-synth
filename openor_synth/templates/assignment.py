from __future__ import annotations

import math
from random import Random

from openor_synth.ir import InstanceIR
from openor_synth.templates.base import InstanceBundle


class AssignmentTemplate:
    template_id = "assignment/capacitated/v1"
    version = "1"
    domain = "assignment"
    problem_type = "MILP"

    def sample_parameters(self, rng: Random, difficulty_target: str) -> dict[str, object]:
        workers, tasks = {"easy": (2, 3), "medium": (3, 6), "hard": (5, 12)}[difficulty_target]
        return {
            "worker_count": workers,
            "task_count": tasks,
            "capacity": math.ceil(tasks / workers),
            "cost": [[rng.randint(1, 20) for _ in range(tasks)] for _ in range(workers)],
        }

    def build_instance(self, parameters: dict[str, object]) -> InstanceBundle:
        workers, tasks, capacity = int(parameters["worker_count"]), int(parameters["task_count"]), int(parameters["capacity"])
        cost = parameters["cost"]
        assert isinstance(cost, list)

        def name(worker: int, task: int) -> str:
            return f"assign_w{worker}_t{task}"

        variables = [{"name": name(worker, task), "variable_type": "binary", "lower_bound": 0, "upper_bound": 1} for worker in range(workers) for task in range(tasks)]
        constraints = [
            {"name": f"task_{task}", "expression": {"terms": {name(worker, task): 1 for worker in range(workers)}}, "sense": "==", "rhs": 1}
            for task in range(tasks)
        ] + [
            {"name": f"worker_capacity_{worker}", "expression": {"terms": {name(worker, task): 1 for task in range(tasks)}}, "sense": "<=", "rhs": capacity}
            for worker in range(workers)
        ]
        ir = InstanceIR.model_validate(
            {
                "problem_id": "assignment_pending_id", "lineage_id": self.template_id, "template_id": self.template_id, "problem_type": self.problem_type,
                "variables": variables,
                "objective": {"sense": "minimize", "expression": {"terms": {name(worker, task): cost[worker][task] for worker in range(workers) for task in range(tasks)}}},
                "constraints": constraints, "semantic": self.semantic_slots(parameters), "provenance": {"seed_source": "programmatic", "mutation_path": []},
            }
        )
        solution = {variable["name"]: 0.0 for variable in variables}
        for task in range(tasks):
            solution[name(task % workers, task)] = 1.0
        return InstanceBundle(ir, parameters, solution)

    def semantic_slots(self, parameters: dict[str, object]) -> dict[str, object]:
        return {"entities": ["workers", "tasks"], "units": {"assign": "binary decision"}, "assumptions": ["each task has exactly one worker"]}
