# OpenOR-Synth：开源求解器约束的 OR 数据合成、增强与训练验证方案

版本：0.1（实现规格草案）  
目标读者：负责实现数据流水线、训练系统和论文实验的 Code Agent / 工程人员  
目标硬件：单机 6 × NVIDIA A100 40GB；推理与训练分时复用 GPU  
核心约束：开放权重模型、本地推理、开源求解器、可恢复、可审计、严格防止数据泄漏

本文档描述的是一个独立 pipeline，不要求沿用 OR-Agent-R1 当前的 action protocol 或训练实现。后续若集成，可以通过 adapter 复用已有 typed IR、verifier 和 experiment runner，但不能让现有代码结构反向限制数据方案。

## 1. 一句话研究主张

本项目拟验证以下主张：

> 在相同监督训练 token 预算下，采用 typed IR、OR 专用结构变异、多开源求解器验证、自然语言到模型的双向一致性检查，以及错误—诊断—修复轨迹构造的数据合成方法，能够比原始公开数据、普通 paraphrase 和未验证的 LLM 合成数据更有效地提升小型开放权重模型在未见优化模板上的建模与求解能力。

主要论文指标不是自然语言相似度或最终数值答案正确率，而是 **strict semantic pass rate**：模型输出的变量域、目标函数、约束、可行解和目标值全部通过形式化验证。

## 2. 研究定位与已有工作的边界

现有工作已经覆盖了部分关键思想，因此实现和论文不能把“从数学模型反向生成题面”或“反向建模后拒绝采样”单独作为创新点：

- [MetaMath](https://arxiv.org/abs/2309.12284) 通过多视角重写数学问题进行数据扩充。
- [WizardLM / Evol-Instruct](https://arxiv.org/abs/2304.12244) 通过逐步演化指令复杂度扩充训练数据。
- [ToRA](https://arxiv.org/abs/2309.17452) 将自然语言推理与外部计算工具结合，并训练工具交互轨迹。
- [ORLM / OR-Instruct](https://arxiv.org/abs/2405.17743) 已提出面向优化建模的半自动数据合成框架。
- [ReSocratic / OptiBench](https://arxiv.org/abs/2407.09887) 已从结构化优化示范反向合成问题并构建 29K 数据。
- [OptMATH](https://arxiv.org/abs/2502.11102) 已采用数学形式、问题数据、自然语言之间的双向生成和拒绝采样。

本项目应集中验证以下组合贡献：

1. 面向 LP/MILP 的、带前置条件和后置条件的结构变异算子库，而非自由文本 Evol-Instruct。
2. solver-independent typed IR 作为唯一语义真值，禁止把 LLM 生成代码或最终答案当作真值。
3. HiGHS 与 SCIP/CBC 的多求解器证书和数值一致性检查。
4. 从程序化注入错误构造错误—诊断—补丁—复验轨迹。
5. 全谱系记录和先切分后增强，避免参数替换、paraphrase 和结构子代跨集合泄漏。
6. 在严格相同的 target-token 预算下测量数据质量、OOD 泛化和训练 token efficiency。

建议论文名称：

> OpenOR-Synth: A Solver-Guided Agentic Workflow for Verifiable Operations Research Data Synthesis

## 3. MVP 范围

### 3.1 第一阶段纳入

- 确定性、单目标 LP 和 MILP。
- 连续、整数和二元变量。
- 线性目标和线性等式/不等式约束。
- 自然语言、自然语言加 Markdown 表格、紧凑业务说明三种输入形态。
- 正常建模、错误诊断、模型修复三类训练任务。
- 英文为主，中文作为一个语言增强分支和 OOD 测试分支。
- HiGHS 作为主求解器，SCIP 或 CBC 作为交叉求解器。

### 3.2 第二阶段再扩展

- OR-Tools CP-SAT 的排班、调度和组合约束模板。
- 车辆路径、列生成、大规模网络优化。
- 多目标、随机、鲁棒和动态优化。
- QP、MINLP、锥优化和非凸优化。
- 含糊业务需求澄清和人机交互式建模。

MVP 不应混入上述问题。先在可严格验证的 LP/MILP 范围证明数据增强有效，能够降低实现风险并增强结论可信度。

## 4. 开源技术栈与硬件布局

### 4.1 求解器

| 层 | 默认组件 | 用途 |
|---|---|---|
| 主求解器 | [HiGHS](https://highs.dev/) | LP、MIP、QP；MIT License |
| 交叉求解器 A | [SCIP](https://www.scipopt.org/index.php) | MIP、复杂约束；Apache 2.0（8.0.3 起） |
| 交叉求解器 B | [CBC](https://github.com/coin-or/Cbc) | 可移植 MILP 基线；EPL 2.0 |
| 第二阶段 | [OR-Tools CP-SAT](https://developers.google.com/optimization/cp/) | 调度、排班、组合约束 |
| 建模接口 | 直接 IR 编译，必要时使用 PuLP/PySCIPOpt | 不接受 LLM 生成的任意 Python 作为验证真值 |

publication 数据默认对每个 LP/MILP 实例做双求解器验证。开发模式允许配置为抽样交叉验证，但最终数据发布必须重新全量检查。

### 4.2 本地模型角色

模型名必须配置化，不能写死在业务逻辑中。默认部署建议：

| GPU | 默认模型角色 | 任务 |
|---|---|---|
| 0–1 | 32B 级开放权重 reasoning/instruct 模型 | 结构提议、形式化候选、修复 |
| 2–3 | 不同模型家族的 24B 级 critic | NL 反向建模、歧义和一致性审查 |
| 4–5 | 30B 级高吞吐 instruct/coder 模型 | 题面渲染、表格视图、代码目标 |

所有模型通过 OpenAI-compatible HTTP 接口访问。实现层只依赖 `base_url/model/api_key_placeholder`，建议使用 vLLM 部署。生成阶段三个服务可以同时常驻；训练阶段停止推理服务，让 6 张卡全部参与训练。

默认推理约束：

- BF16，tensor parallel size = 2。
- 初始 `max_model_len=8192`，验证稳定后再升到 16384。
- 每个服务低并发运行，优先保证结构化输出稳定性。
- 记录模型仓库、不可变 revision、推理参数、prompt hash、输入/输出 token 和延迟。

## 5. 总体架构

```text
公开训练数据 / 人工模板 / 程序模板
                │
                ▼
        Seed Registry + License Audit
                │
                ▼
       Parametric Template Plugin
                │
       ┌────────┼──────────┐
       ▼        ▼          ▼
   参数采样   结构变异    错误注入
       └────────┼──────────┘
                ▼
        Canonical Instance IR
                │
        ┌───────┴────────┐
        ▼                ▼
  HiGHS solve       SCIP/CBC solve
        └───────┬────────┘
                ▼
        Solver Certificate Gate
                │
                ▼
       Renderer Agent: IR -> NL
                │
                ▼
      Reconstructor Agent: NL -> IR
                │
                ▼
    Semantic/Structural Round-trip Gate
                │
        ┌───────┴────────┐
        ▼                ▼
   正样本目标        诊断/修复目标
        └───────┬────────┘
                ▼
     去重、谱系切分、质量审计、导出
```

系统是受控 agentic workflow：LLM 负责语义创造、自然语言渲染和诊断；程序负责参数采样、状态机、重试和数据治理；求解器负责客观裁决。

gold IR 原则上必须由经过测试的 template/mutation 代码生成。LLM Formal Generator 仅用于提出结构计划、辅助导入外部 seed 或给出 repair patch；其输出在通过 schema、模板 invariant、双求解器和 round-trip 之前只能是 candidate，不能直接成为 gold。

## 6. 建议工程目录

建议将实现放入独立 package 或独立仓库，目录约定如下：

```text
openor_synth/
  pyproject.toml
  README.md
  configs/
    models.yaml
    solvers.yaml
    generation_pilot.yaml
    generation_publication.yaml
    training_sft.yaml
    experiment_suite.yaml
  schemas/
    seed_record.schema.json
    instance_ir.schema.json
    dataset_record.schema.json
  openor_synth/
    config.py
    hashing.py
    registry.py
    storage.py
    seeds/
      base.py
      nl4opt.py
      mamo.py
      nlp4lp.py
    ir/
      models.py
      canonicalize.py
      validate.py
      diff.py
    templates/
      base.py
      registry.py
      production.py
      transportation.py
      assignment.py
      blending.py
      facility_location.py
      knapsack.py
      network_flow.py
      workforce.py
    mutations/
      base.py
      parameter.py
      structural.py
      language.py
      negative.py
    solvers/
      base.py
      router.py
      highs.py
      scip.py
      cbc.py
      verify.py
    llm/
      client.py
      prompts.py
      structured_output.py
      roles.py
    workflow/
      states.py
      engine.py
      tasks.py
      retry.py
    render/
      renderer.py
      roundtrip.py
      bindings.py
    curation/
      gates.py
      score.py
      dedup.py
      split.py
      audit.py
    export/
      sft.py
      agent.py
      repair.py
  scripts/
    ingest_seeds.py
    generate_dataset.py
    resume_generation.py
    curate_dataset.py
    build_splits.py
    export_training_data.py
    audit_dataset.py
    train_sft.py
    evaluate_model.py
    run_experiment_suite.py
    report_experiments.py
  tests/
    unit/
    integration/
    fixtures/
  artifacts/
  runs/
```

实现不得依赖 notebook 才能运行。所有核心步骤必须有 CLI、配置文件和测试。

## 7. 数据的两层表示

### 7.1 Parametric Template

Template 是产生实例的程序化插件，不要求第一阶段实现通用符号表达式语言。每个模板负责采样参数并输出扁平的 Instance IR。

```python
class ProblemTemplate(Protocol):
    template_id: str
    version: str
    domain: str
    problem_type: Literal["LP", "MILP"]

    def sample_parameters(
        self, rng: Random, difficulty_target: str
    ) -> dict: ...

    def build_instance(self, parameters: dict) -> "InstanceBundle": ...

    def semantic_slots(self, parameters: dict) -> dict: ...

    def validate_invariants(self, bundle: "InstanceBundle") -> list["CheckResult"]: ...
```

每个模板必须定义：

- 参数范围和单位。
- 哪些参数保证可行，哪些组合有意制造不可行。
- 变量数量、整数变量比例和约束规模范围。
- 至少一个构造性可行解，供程序快速检查。
- 语义槽位：实体、动作、资源、成本/收益、单位、时间索引。
- 模板版本；模板逻辑变化必须增加版本。

### 7.2 Canonical Instance IR

Instance IR 是整个系统唯一可信的数学模型表示。MVP 使用展开后的标量变量和仿射表达式，避免在验证边界执行生成代码。

```json
{
  "schema_version": "1.0",
  "problem_id": "facility_location__v1__000001",
  "lineage_id": "lin_8f2...",
  "template_id": "facility_location/capacitated/v1",
  "problem_type": "MILP",
  "variables": [
    {
      "name": "open[plant=0]",
      "type": "binary",
      "lower_bound": 0,
      "upper_bound": 1
    }
  ],
  "objective": {
    "sense": "minimize",
    "terms": {"open[plant=0]": 120.0},
    "constant": 0.0
  },
  "constraints": [
    {
      "name": "capacity[plant=0]",
      "terms": {"ship[plant=0,customer=0]": 1.0},
      "sense": "<=",
      "rhs": 50.0
    }
  ],
  "semantic": {
    "entities": [],
    "units": {},
    "assumptions": []
  },
  "provenance": {
    "seed_source": "programmatic",
    "seed_id": null,
    "parent_problem_id": null,
    "mutation_path": []
  }
}
```

IR 校验必须检查：

- 名称唯一，所有表达式变量均已声明。
- 系数、边界和 RHS 为有限数值，不接受 NaN/Inf。
- 二元变量边界合法，整数变量边界与单位约束合法。
- 目标方向和约束方向属于枚举值。
- 空目标、恒等约束、零行、重复约束和被意外覆盖的 term 有显式告警。
- 变量和约束按 canonical key 排序后产生稳定 SHA-256。

## 8. 核心记录 Schema

### 8.1 SeedRecord

```json
{
  "seed_id": "nl4opt/train/001",
  "source": "NL4Opt",
  "source_split": "train",
  "source_url": "...",
  "license": "MIT",
  "redistribution_allowed": true,
  "question": "...",
  "reference_ir": {},
  "template_id": "...",
  "domain": "production",
  "content_sha256": "..."
}
```

未知 license 或不允许衍生发布的数据只能进入 `internal_only` registry，不能进入公开发布数据。禁止将公开 benchmark 的 validation/test 部分作为生成 seed。

外部 seed 的准入分三级：

- `gold_formulation`：来源提供完整数学模型，可规范化为 IR 后自动进入后续检查。
- `answer_only`：只有最终答案或代码；必须人工复核 IR，不能仅因 solver 复现答案就作为语义 gold。
- `text_only`：只有题面；只能用于模板灵感或人工标注队列，不能自动加入训练。

### 8.2 SolverCertificate

```json
{
  "backend": "highs",
  "backend_version": "...",
  "status": "OPTIMAL",
  "objective": 128.4,
  "primal_solution": {"x": 4.0},
  "max_primal_residual": 2.1e-9,
  "max_integrality_residual": 0.0,
  "mip_gap": 0.0,
  "runtime_seconds": 0.18,
  "solver_seed": 17,
  "time_limit_seconds": 30,
  "raw_log_path": "artifacts/.../solver.log"
}
```

### 8.3 DatasetRecord

最终一条正样本至少包含：

```json
{
  "record_id": "rec_...",
  "problem_id": "...",
  "lineage_id": "...",
  "template_id": "...",
  "split_group_id": "...",
  "domain": "facility_location",
  "difficulty": "medium",
  "language": "en",
  "view_type": "prose_table",
  "task_type": "nl_to_ir",
  "question": "...",
  "reference_ir": {},
  "reference_answer": {},
  "solver_certificates": [],
  "roundtrip_report": {},
  "quality_report": {},
  "generation_provenance": {
    "models": [],
    "prompt_versions": [],
    "config_hash": "...",
    "code_revision": "..."
  }
}
```

错误修复样本额外包含：

```json
{
  "task_type": "diagnose_and_repair",
  "corruption": {
    "operator": "flip_constraint_sense",
    "operator_version": "1.0",
    "target_path": "/constraints/3/sense",
    "before": "<=",
    "after": ">="
  },
  "corrupted_ir": {},
  "expected_diagnosis_labels": ["constraint_direction"],
  "repair_patch": [],
  "repaired_ir": {},
  "repair_solver_certificates": []
}
```

不要把教师模型的私有长 CoT 直接作为训练标签。保存简短、可验证的 formulation rationale、结构化 diff 和工具交互事件即可。

## 9. 增强算子接口

所有增强都必须通过注册算子执行，禁止把“请自由改写得更复杂”作为主合成方式。

```python
class MutationOperator(Protocol):
    name: str
    version: str
    level: Literal["representation", "parameter", "structure", "negative"]

    def applicable(self, parent: InstanceBundle) -> bool: ...
    def apply(self, parent: InstanceBundle, rng: Random) -> "MutationResult": ...
    def validate(self, parent: InstanceBundle, result: "MutationResult") -> list["CheckResult"]: ...
```

`MutationResult` 必须包含 `child`、`expected_relation`、`changed_paths`、`rationale` 和随机种子。

`expected_relation` 取值：

- `same_mathematics`：仅表达变化，canonical IR 相同。
- `unit_equivalent`：单位和数值共同变化，物理问题等价。
- `same_template_new_parameters`：模板相同，参数不同。
- `child_structure`：形成新结构子代，必须产生新的 template_id。
- `known_corruption`：有确定 diff 的错误样本。

### 9.1 表达增强

| 算子 | 说明 | 硬性验证 |
|---|---|---|
| `entity_rename` | 工厂/仓库/产品名称替换 | IR 不变，binding 完整 |
| `prose_to_table` | 部分参数转 Markdown 表格 | 数值集合完全一致 |
| `table_to_prose` | 表格转自然语言 | 数值集合完全一致 |
| `constraint_order_shuffle` | 改变条件叙述顺序 | IR 不变 |
| `unit_rescale` | kg↔ton、minute↔hour | 数值按单位规则同步变化 |
| `irrelevant_fact_injection` | 加入不参与模型的信息 | round-trip 不新增变量/约束 |
| `implicit_bound_rendering` | 用业务语义表达非负/上界 | round-trip 恢复边界 |
| `bilingual_rendering` | 中英文视图 | 同一 IR 双向恢复 |

普通 paraphrase 只作为 baseline，不是完整方法的核心算子。

### 9.2 参数增强

- `interior_feasible_sampling`：构造具有明显可行域的普通实例。
- `near_binding_sampling`：使指定约束在最优解附近紧约束。
- `boundary_feasible_sampling`：生成接近不可行边界的实例。
- `constructed_infeasible_sampling`：通过可证明矛盾生成不可行实例。
- `scale_up_entities`：增加工厂、客户、商品或周期数量，模板不变。
- `coefficient_rescale`：改变数值尺度并控制条件数风险。
- `symmetry_injection`：构造多个同质实体和多最优解。
- `parameter_permutation`：交换实体参数，测试是否依赖位置模式。

参数采样不得只从独立均匀分布抽样。优先从构造性可行解反推容量/RHS，再通过求解器校准紧约束比例。

### 9.3 结构增强

每个结构算子必须定义适用模板、结构 diff、可行性生成方法和新 template_id 规则。

- 增加/移除一个资源容量族。
- 增加跨实体耦合约束。
- 连续变量改为整数或二元变量。
- 增加固定启用成本和 linking constraint。
- 增加最小开工量或半连续语义的线性化表达。
- 增加逻辑蕴含、互斥、至少/至多选择约束。
- 单产品扩展为多产品共享容量。
- 单阶段扩展为两阶段确定性库存流。
- 平衡运输扩展为带缺货惩罚的非平衡运输。
- 单设施分配扩展为 capacitated facility location。

结构增强不能仅改题面措辞；必须在 canonical IR 上产生可追踪的结构差异。

### 9.4 程序化错误注入

至少实现以下错误族：

- 目标方向翻转。
- 约束方向翻转。
- RHS 使用错误参数。
- 漏掉一条约束或一个索引实例。
- 变量下标错位。
- 求和范围少一个或多一个实体。
- 二元/整数变量错误地放松为连续变量。
- 忘记 linking constraint。
- 单位换算错误。
- 成本和收益符号错误。
- 上界/下界遗漏。
- Big-M 过小导致错误不可行。

错误样本必须满足：

1. corruption diff 唯一可定位。
2. corrupted IR 与 gold IR 确实不同。
3. 不允许错误后碰巧仍与 gold 等价。
4. repair patch 应用后必须精确恢复 gold canonical hash。
5. 修复后重新通过双求解器验证。

## 10. Workflow 状态机

每个 candidate 使用显式状态，不使用只存在于进程内的隐式流程：

```text
SEED_REGISTERED
  -> TEMPLATE_READY
  -> INSTANCE_BUILT
  -> IR_VALIDATED
  -> PRIMARY_SOLVED
  -> CROSS_SOLVER_VERIFIED
  -> TEXT_RENDERED
  -> ROUNDTRIP_RECONSTRUCTED
  -> ROUNDTRIP_VERIFIED
  -> TARGETS_BUILT
  -> QUALITY_GATED
  -> ACCEPTED | REJECTED | QUARANTINED
```

失败状态必须保存 `error_code`、结构化错误、当前 artifact hash、重试次数和可恢复入口。

### 10.1 幂等和恢复

- 每个 stage 的幂等键为 `sha256(stage_name + input_hash + config_hash + code_revision)`。
- 相同幂等键已有成功结果时直接复用。
- SQLite WAL 保存 job/state/attempt；大对象使用 content-addressed 文件保存。
- artifact 路径使用 `artifacts/<sha256-prefix>/<sha256>/...`。
- LLM 原始输出、结构化解析结果、solver log 和 verifier report 分开保存。
- 进程中断后 `resume_generation.py` 只领取未完成或可重试任务。
- 每条候选最多两次 LLM schema 修复和两次 semantic repair；超出后 quarantine，不无限循环。

建议 SQLite 至少包含以下表：

- `candidates(candidate_id, lineage_id, state, input_hash, config_hash, created_at, updated_at)`。
- `stage_attempts(attempt_id, candidate_id, stage, idempotency_key, status, error_code, started_at, finished_at)`。
- `artifacts(artifact_hash, media_type, relative_path, size_bytes, created_at)`。
- `llm_calls(call_id, attempt_id, role, model_revision, prompt_hash, input_tokens, output_tokens, latency_ms, artifact_hash)`。
- `solver_runs(run_id, attempt_id, backend, backend_version, status, objective, runtime_ms, certificate_hash)`。

所有表只保存索引和小型元数据；完整 prompt、raw completion、IR、solver log 和 certificate 保存在 content-addressed artifacts 中。

### 10.2 Agent 角色

| 角色 | 输入 | 输出 | 温度建议 |
|---|---|---|---:|
| Structure Planner | template 摘要、难度目标 | mutation plan JSON | 0.4–0.7 |
| Formal Generator | seed/slots/mutation plan | IR candidate 或 patch | 0.1–0.3 |
| Renderer | 已验证 IR、semantic slots、view spec | text + bindings JSON | 0.6–0.9 |
| Reconstructor | 仅题面和 IR schema | reconstructed IR | 0–0.2 |
| Critic/Repair | discrepancy report、候选 | diagnosis + JSON Patch | 0.1–0.3 |
| Code Renderer | 已验证 IR | 可选 Pyomo/PuLP/OR-Tools 代码 | 0.1–0.3 |

Formal Generator 和 Reconstructor/Critic 默认使用不同模型家族。最终准入绝不由 LLM critic 单独决定。

### 10.3 Prompt 契约

每个 prompt 模板必须有：

- `prompt_id` 和语义版本。
- 输入 Pydantic schema。
- 输出 JSON schema。
- 至少两个 few-shot，其中包含一个应拒绝案例。
- 明确禁止添加未给出的业务事实。
- 明确要求只输出 JSON，不输出 Markdown fence。
- prompt 的 SHA-256 写入每条记录。

解析失败时只把 JSON schema 错误反馈给模型；不要发送隐藏 reference answer 让模型复制答案。

## 11. 求解器与验证契约

### 11.1 SolverAdapter

```python
class SolverAdapter(Protocol):
    backend_name: str

    def supports(self, ir: InstanceIR) -> bool: ...
    def solve(self, ir: InstanceIR, options: SolverOptions) -> SolverCertificate: ...
```

每个 adapter 必须：

- 直接从 IR 构造模型。
- 在独立进程中运行并支持硬超时。
- 标准化状态为 `OPTIMAL/FEASIBLE/INFEASIBLE/UNBOUNDED/TIME_LIMIT/ERROR`。
- 返回完整 primal solution；可用时返回 bound、gap 和 node 数。
- 使用统一的可行性检查器重新计算约束残差，不盲信 solver status。
- 固定线程数和随机种子用于 publication run。

### 11.2 Gold 准入条件

正常可行样本：

- 两个求解器均返回 OPTIMAL。
- `max_primal_residual <= 1e-6`。
- `max_integrality_residual <= 1e-6`。
- 两个目标值满足 `abs(z1-z2) <= atol + rtol * max(1, abs(z1), abs(z2))`，默认 `atol=1e-6, rtol=1e-6`。
- 两个解都在 canonical IR 下重新验证可行。
- 多最优解只比较目标值和可行性，不要求决策向量完全相同。

不可行样本：

- 必须来自 `constructed_infeasible_sampling` 或已知错误算子。
- 两个求解器均返回 INFEASIBLE。
- 记录导致矛盾的构造元数据。

MVP 中 UNBOUNDED、TIME_LIMIT 和数值错误样本不作为答案型 gold，可进入单独的 hardness/debug 数据池。

### 11.3 Round-trip 验证

Renderer 必须同时输出题面和 surface-to-canonical bindings，例如：

```json
{
  "text": "Plant A can produce ...",
  "bindings": {
    "Plant A": "plant[0]",
    "Product Red": "product[0]"
  }
}
```

Reconstructor 只看到题面和输出 schema，不看到 reference IR。随后程序使用 bindings 规范化变量名，比较：

- 变量类型和边界。
- 目标方向、系数和常数。
- 约束 multiset，忽略顺序和名称。
- 允许约束整体乘正数后的等价。
- reconstructed solution 在 reference IR 中是否可行。
- reference solution 在 reconstructed IR 中是否可行。
- 两个模型最优目标是否一致。

第一阶段不声称解决任意扩展变量/替代模型的数学等价判定。无法严格映射的记录进入 quarantine 或人工复核。

## 12. 难度控制与配额

难度不能只由题面长度决定。每个 instance 记录：

- 变量、整数变量、二元变量和约束数量。
- 约束矩阵非零元素数量和密度。
- 系数/RHS 数值范围。
- 最优解的 binding constraint 比例。
- MIP node 数、root gap、最终 gap、运行时间。
- 题面 token 数、表格行列数和无关事实数量。
- mutation depth 和结构算子数量。

难度分桶使用可复现规则，不让 LLM 自评：

- Easy：单模板、低维、无结构变异、短题面。
- Medium：一个结构变异或多个实体/索引，存在整数变量。
- Hard：两个受控结构变异、边界参数、长表格或多步修复。

生成配置明确规定 domain × difficulty × view_type × task_type 的目标配额。curator 不得只保留最容易通过的实例，否则会造成验证选择偏差。

## 13. 数据治理、去重与切分

### 13.1 先切分、后增强

流程必须是：

1. 对 seed/template/人工模板建立 lineage。
2. 在 lineage/template 层分 train/validation/heldout。
3. 只有 train lineage 可以进入训练数据增强流水线。
4. validation/heldout 的参数实例、paraphrase 和结构子代禁止用于生成训练记录。
5. 一个 parent 的所有文本视图、参数实例、结构子代和错误样本必须属于同一 split group。

### 13.2 ID 约定

- `source_id`：原始公开数据记录。
- `lineage_id`：由同一个语义祖先产生的全部记录。
- `template_id`：数学结构模板；参数变化不改变该 ID。
- `structural_parent_template_id`：结构变异前的模板。
- `split_group_id`：分割时不可拆开的连通分量。

### 13.3 去重

至少执行：

- 规范化题面 exact hash。
- canonical IR hash。
- 数字 masking 后的文本 fingerprint。
- template/lineage overlap。
- MinHash 或 embedding 近重复只作为人工审查队列，不替代显式 lineage。
- train 与 test 的变量/约束模式 fingerprint 审计。

### 13.4 公开数据使用策略

- [NL4Opt](https://github.com/nl4opt/nl4opt-competition) 可作为 LP seed 和外部测试来源，但必须尊重原始 split。
- [MAMO](https://arxiv.org/abs/2405.13144) 可用于外部建模评估；MVP 只选择其 LP/MILP 子集。
- NLP4LP 规模较小且数据卡标注 research-use-only，默认仅用于外部评估或内部研究，不自动重发布衍生数据。
- OR-Instruct、ReSocratic、OptMATH 可作为对比训练数据，但必须单独记录 license、来源和潜在 benchmark contamination。

任何来源在进入 pipeline 前都必须通过 license registry；不能从论文中的“公开”二字推断可自由重发布。

## 14. Dataset 导出格式

同一 canonical record 可以导出三种训练格式。

### 14.1 单轮建模 SFT

```json
{
  "messages": [
    {"role": "system", "content": "Convert the OR problem into the required JSON IR."},
    {"role": "user", "content": "..."},
    {"role": "assistant", "content": "{...validated IR...}"}
  ],
  "task_type": "nl_to_ir",
  "verified": true
}
```

### 14.2 Solver-interactive Agent SFT

使用结构化工具调用，不要求模型生成任意 Python：

```text
user: problem
assistant: {"action":"formulate","ir":{...}}
tool: {"status":"INFEASIBLE","violations":[...]}
assistant: {"action":"revise","patch":[...]}
tool: {"status":"OPTIMAL","objective":...}
assistant: {"action":"answer","summary":...}
```

### 14.3 诊断/修复 SFT

输入包含题面、错误 IR 和结构化 solver feedback；输出包含错误标签、简短解释和 JSON Patch。训练目标中的 patch 必须已经被程序应用并通过复验。

## 15. 数据生成配置与 CLI 契约

### 15.1 最小配置结构

```yaml
run:
  mode: pilot
  seed: 42
  artifact_root: artifacts
  state_db: runs/generation/pilot_v1/state.sqlite

models:
  formal:
    base_url: http://127.0.0.1:8001/v1
    model: Qwen/Qwen3-32B
    revision: REQUIRED_FOR_PUBLICATION
    temperature: 0.2
  critic:
    base_url: http://127.0.0.1:8002/v1
    model: mistralai/Magistral-Small-2506
    revision: REQUIRED_FOR_PUBLICATION
    temperature: 0.1
  renderer:
    base_url: http://127.0.0.1:8003/v1
    model: Qwen/Qwen3-30B-A3B-Instruct-2507
    revision: REQUIRED_FOR_PUBLICATION
    temperature: 0.8

solvers:
  primary:
    backend: highs
    timeout_seconds: 30
    threads: 1
  secondary:
    backend: cbc
    timeout_seconds: 30
    threads: 1
  tolerances:
    absolute: 1.0e-6
    relative: 1.0e-6
    integrality: 1.0e-6

generation:
  families: [production, transportation, assignment, blending,
             facility_location, knapsack, network_flow, workforce]
  difficulty_quota: {easy: 0.3, medium: 0.5, hard: 0.2}
  views_per_instance: 2
  max_schema_repairs: 2
  max_semantic_repairs: 2
  require_dual_solver: true
  require_roundtrip: true

curation:
  require_complete_license: true
  require_explicit_lineage: true
  max_constraint_violation: 1.0e-6
  max_integrality_violation: 1.0e-6
```

配置加载器必须拒绝未知字段，解析环境变量时不得把 token/key 写回 resolved config。

### 15.2 CLI

实现完成后至少支持以下命令：

```bash
python scripts/ingest_seeds.py \
  --config configs/generation_pilot.yaml

python scripts/generate_dataset.py \
  --config configs/generation_pilot.yaml \
  --run-id pilot_v1

python scripts/resume_generation.py \
  --run-dir runs/generation/pilot_v1

python scripts/curate_dataset.py \
  --run-dir runs/generation/pilot_v1 \
  --output artifacts/datasets/openor_synth_pilot

python scripts/build_splits.py \
  --dataset artifacts/datasets/openor_synth_pilot/records.jsonl \
  --mode explicit_lineage \
  --seed 42

python scripts/audit_dataset.py \
  --dataset-dir artifacts/datasets/openor_synth_pilot \
  --require-dual-solver \
  --require-zero-lineage-overlap

python scripts/export_training_data.py \
  --dataset-dir artifacts/datasets/openor_synth_pilot \
  --format nl_to_ir \
  --output data/train/openor_synth_nl_to_ir.jsonl
```

每条命令支持 `--dry-run`，输出 resolved config 和预计任务量。publication 模式如果缺少模型 revision、solver version、Git revision 或完整 license 字段，必须 fail closed。

## 16. 生成规模建议

### 16.1 Pilot

- 8 个问题家族。
- 每类 5 个基础模板，共约 40 个模板。
- 每模板 5 个参数实例。
- 每实例 2 个语言视图。
- 约 400 条正样本，外加 100–200 条修复样本。
- 目标是跑通 schema、恢复、求解验证、round-trip 和审计，不用于论文结论。

### 16.2 Main v1

- 8 个问题家族。
- 150–300 个显式 template_id，包含结构子代。
- 每模板 8–12 个参数实例。
- 每实例 2–3 个语言/表格视图。
- 目标 10K–20K 条通过双求解器和 round-trip 的正样本。
- 目标 3K–5K 条错误—修复样本。

不要先追求十万级规模。6 × A100 的研究重点应是较小但强验证的数据是否具有更高 token efficiency。

## 17. 人工质量审计

在冻结 Main v1 前，随机抽取：

- 200 条 accepted positive。
- 100 条 accepted repair。
- 100 条 rejected/quarantined。

由至少一名 OR 人员检查；若资源允许，对 200 条使用双人独立标注并报告一致率。检查维度：

- 题面是否完整且无歧义。
- 变量、目标和约束是否对应题意。
- 单位是否一致。
- solver certificate 是否与题面一致。
- 错误标签和 repair patch 是否正确。
- 是否存在明显模板化或不自然文本。

人工审计只用于估计 precision 和修订生成规则，不能反复查看 frozen heldout 后再调整 pipeline。

## 18. 实现阶段和验收标准

### Phase 0：项目骨架与配置

交付：

- package、CLI、YAML 配置、logging、hashing、artifact storage。
- Pydantic schema 与 JSON schema 导出。
- SQLite WAL job store 和状态迁移。

验收：

- 同一配置两次 dry-run 产生相同 config hash。
- 重复提交相同 task 不重复调用 LLM/solver。
- 模拟进程中断后可以恢复。

### Phase 1：IR 和求解器层

交付：

- Instance IR、canonicalizer、diff、feasibility checker。
- HiGHS + CBC 或 SCIP adapters。
- dual-solver verifier 和 certificates。

验收：

- 至少 30 个手工 fixture，覆盖 optimal/infeasible/multiple-optima/invalid IR。
- 两个求解器目标一致性测试。
- 故意修改变量域、目标系数和约束方向时 verifier 必须失败。
- 测试不得执行生成 Python。

### Phase 2：模板和变异

交付：

- 8 个模板家族。
- 至少 8 个参数算子、6 个结构算子、10 个错误算子。
- mutation lineage 和 invariants。

验收：

- 每个算子固定 seed 结果可复现。
- 每个结构算子有 property-based 或参数化测试。
- repair patch 精确恢复 gold hash。

### Phase 3：LLM 角色和结构化输出

交付：

- OpenAI-compatible client、缓存、限流、token accounting。
- Renderer、Reconstructor、Critic/Repair prompts。
- JSON schema constrained parsing 和有限重试。

验收：

- 使用 mock server 的单元测试。
- 原始输出、解析输出和 prompt hash 完整保存。
- schema 错误达到重试上限后进入 quarantine。

### Phase 4：完整 workflow

交付：

- 状态机、worker、resume、stage metrics。
- 端到端生成、round-trip 和质量 gate。

验收：

- 100 条 smoke candidate 无人工干预跑完。
- 强制 kill 后恢复，最终无重复 record。
- 每条 accepted record 都能追溯到 seed/template、prompt、模型、solver 和 mutation。

### Phase 5：数据治理和导出

交付：

- license registry、dedup、lineage split、manifest、三种训练格式。

验收：

- train/validation/heldout 的显式 lineage/template overlap 为零。
- manifest hash 固定且可复算。
- accepted 数据全部 `verified=true` 且具备双求解器证书。

### Phase 6：训练与报告

交付：

- token-budget sampler、LoRA SFT、评估、统计和图表脚本。
- 可恢复的 experiment suite。

验收：

- 相同 method/seed/config 可恢复而不覆盖历史结果。
- 所有比较的实际 target tokens 差异小于 0.5%。
- heldout 默认锁定，必须显式解锁。

## 19. 训练目标与研究问题

数据效果的主要验证应先采用 SFT，而不是直接混入 RL。否则无法区分提升来自数据还是强化学习算法。

### RQ1：数据质量

在相同 target-token 预算下，完整 OpenOR-Synth 是否优于公开 seed-only 和普通 paraphrase？

### RQ2：形式化验证

solver filtering、dual-solver 和 NL↔IR round-trip 分别贡献多少？

### RQ3：结构泛化

结构变异是否主要提升 Template-OOD、Domain-OOD 和 Scale-OOD，而不仅是 Instance-OOD？

### RQ4：修复能力

程序化错误—修复数据是否提升 solver feedback 下的 repair gain？

### RQ5：后续 RL token efficiency

OpenOR-Synth SFT 初始化是否能减少 agentic GRPO 达到相同 strict pass rate 所需的 policy tokens 和 solver calls？

## 20. Student 模型和训练配方

### 20.1 模型

- 主实验：一个 Apache 2.0 的 7B/8B instruct 模型，例如 Qwen 8B 级模型。
- 跨家族验证：一个不同架构家族的 Apache 2.0 7B 级 instruct 模型，例如 Mistral 7B 级模型。
- 模型 revision 必须锁定到不可变 commit。
- 不使用数据生成教师作为唯一 student，以避免同家族风格迁移解释。

### 20.2 参数高效训练

默认使用 BF16 base + LoRA，不使用 QLoRA 作为主实验，以减少量化这一混杂变量。

建议初始配置：

```yaml
max_seq_length: 4096
packing: true
precision: bf16
lora:
  rank: 64
  alpha: 128
  dropout: 0.05
  target_modules: [q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj]
optimizer: adamw_torch
learning_rate: 1.0e-4
weight_decay: 0.01
warmup_ratio: 0.03
lr_scheduler: cosine
max_grad_norm: 1.0
gradient_checkpointing: true
seeds: [17, 42, 73]
```

具体 batch size 由显存压测决定，但比较必须控制 **实际参与 loss 的 assistant target tokens**，不能只控制 epoch、样本数或 optimizer steps。建议使用 packing 后的 token-batch sampler，使每次更新约包含 64K–128K target tokens。

### 20.3 多任务混合

完整数据默认混合：

- 60% `nl_to_ir` 正常建模。
- 15% `nl_table_to_ir` 表格输入。
- 20% `diagnose_and_repair`。
- 5% `solver_interaction` 短工具轨迹。

比例按 target tokens 而不是 record 数计算。普通 baseline 若没有某任务，应使用同样的总 token 预算，但不能伪造缺失任务；报告其任务覆盖差异。

### 20.4 Checkpoint 选择

- 每累计 1M–2M target tokens 在 validation 执行一次严格语义评估。
- 根据 validation strict semantic pass 选择 checkpoint，不能根据 heldout 选择。
- loss、最终数值答案正确率只能作为辅助指标。
- frozen heldout 只在模型、prompt、容差、checkpoint 选择规则和报告脚本全部冻结后运行一次。

## 21. 数据对比实验矩阵

所有训练方法使用相同 base model、LoRA、prompt、最大长度、优化器和 target-token 预算。

### 21.1 主比较

| ID | 训练数据 | 目的 |
|---|---|---|
| B0 | Base model，无训练 | 零样本参考 |
| B1 | 原始公开 train seeds | 原始数据基线 |
| B2 | Seeds + 普通 LLM paraphrase | 检验仅语言改写 |
| B3 | Seeds + 未经过 solver/round-trip 的 LLM 合成候选 | 检验数据量但低验证 |
| M1 | 完整 OpenOR-Synth | 主方法 |

主结论比较 M1 与 B1/B2/B3 中验证集最强者。B3 必须保留生成流水线过滤前的候选，不能在实验后重新合成不同分布的数据。

### 21.2 关键消融

| ID | 从 M1 移除 | 要回答的问题 |
|---|---|---|
| A1 | 结构变异，仅参数+语言增强 | 结构增强是否带来 OOD 泛化 |
| A2 | NL→IR round-trip critic | 双向一致性检查是否提升质量 |
| A3 | 错误—修复数据 | repair 能力是否来自显式负样本 |
| A4 | 第二求解器，仅单 solver | 双求解器带来多少质量收益 |
| A5 | 独立 critic，改为生成器自审 | 跨家族审查是否必要 |

消融数据也必须匹配 target-token 预算。对于 A1，结构多样性本身是被移除变量，因此不强行匹配 template 数；其余消融尽量匹配 template、domain、difficulty 和文本长度分布。

### 21.3 数据规模曲线

对 B1、B2、M1 使用相同 token 节点训练：

- 2M target tokens。
- 5M target tokens。
- 10M target tokens。
- 20M target tokens，若数据规模支持。

每个节点可以从同一长训练 run 保存 checkpoint，但数据顺序必须固定且不同方法的 curriculum 规则一致。

### 21.4 有限算力下的运行顺序

1. 单 seed、2M tokens 跑通 B1/B2/B3/M1，排除实现故障。
2. 冻结协议后，主模型执行 B1/B2/B3/M1 × 3 seeds。
3. 对最关键的 A1/A2/A3 执行 3 seeds；A4/A5 可以先做数据质量审计，再决定是否训练完整三 seed，但选择规则需提前写入 protocol。
4. 跨家族 student 只跑 B1 与 M1 × 3 seeds，验证结论不是同家族迁移。
5. 最后运行 frozen heldout。

## 22. 评估集设计

### 22.1 自建严格评估集

建议至少构建以下集合：

| Tier | 目标规模 | 定义 |
|---|---:|---|
| Instance-OOD | 500 | 已见模板，未见参数 |
| Template-OOD | 500 | template_id 未进入训练 |
| Domain-OOD | 300 | 完全留出的 1–2 个问题家族 |
| Scale-OOD | 300 | 实体/变量数量超过训练范围 |
| Language/Format-OOD | 300 | 中英文、表格、长文本、干扰事实 |
| RepairBench | 300 | 分层覆盖错误 taxonomy |

主论文指标使用 Template-OOD。所有评估 IR 应由程序模板或人工 OR 审核产生，并记录显式 template_id。

### 22.2 外部评估

NL4Opt、MAMO LP/MILP、NLP4LP、OptiBench 等只作为 secondary external benchmarks。任何被用于训练或数据生成的 source/template 不得同时计入外部测试结果。

基础模型可能已经预训练见过公开 benchmark，论文需明确说明无法完全排除 pretraining contamination，因此主要因果证据来自新建且严格谱系隔离的 heldout。

## 23. 评估指标

### 23.1 主要指标

**Strict semantic pass@1** 同时要求：

- 输出可解析为合法 IR。
- 变量类型、边界和索引结构正确。
- 目标方向和系数正确。
- 约束 multiset 正确，允许顺序和正比例缩放等价。
- candidate 和 reference 均求解到 optimal。
- candidate solution 在 reference 中可行。
- objective regret 在容差内为零。
- 最终自然语言答案与 verified solution 一致。

### 23.2 次要指标

- IR parse rate。
- solver reach rate 和 solver optimal rate。
- variable-domain accuracy。
- objective structure accuracy。
- constraint precision/recall/F1。
- reference feasibility rate。
- absolute/relative objective regret。
- first-attempt pass、final pass 和 repair gain。
- 每类 corruption 的定位/修复成功率。
- 每题生成 token、agent action、solver calls、延迟。

### 23.3 数据生成质量指标

- candidate acceptance rate。
- 每个 accepted record 的 LLM tokens、solver calls、GPU 秒和 CPU 秒。
- dual-solver disagreement rate。
- round-trip rejection rate 和 repair recovery rate。
- canonical IR 去重后的 unique template/structure 数。
- domain/difficulty/view 配额偏差。
- 人工审计 precision。

### 23.4 Token efficiency

必须报告：

- strict pass 随累计 target tokens 的学习曲线。
- `Δ strict pass / 1M target tokens`。
- 达到预注册性能阈值所需 tokens，记为 `Tokens@Target`。
- strict pass–log(tokens) 曲线下面积。
- 同时报告 wall-clock GPU hours，避免只优化 token 统计而增加大量计算。

## 24. 统计协议

- 主训练比较至少 3 个独立随机种子：17、42、73。
- 报告每个 seed、均值、样本标准差和 95% 置信区间。
- 对同一测试问题上的 pass/fail 使用 paired bootstrap 和 exact McNemar test。
- 报告 M1 相对每个 baseline 的配对差值，而不只报告独立均值。
- 预注册主比较和容差，不能看到 heldout 后改变。
- 多个 OOD tier 结果全部报告，不选择性只展示提升最大的集合。
- 若 M1 只提升最终数值答案、但 strict semantic pass 不提升，则不能声称建模能力提升。

## 25. 第二阶段：SFT 初始化对 Agentic RL 的影响

只有在 SFT 数据效果成立后再做 RL。比较三个初始化：

| ID | 初始化 | 后续训练 |
|---|---|---|
| R0 | Base model | 相同预算 agentic GRPO |
| R1 | Seed-only SFT | 相同预算 agentic GRPO |
| R2 | OpenOR-Synth SFT | 相同预算 agentic GRPO |

三组严格控制：

- 相同 rollout 数或 policy-generated tokens。
- 相同最大 action、solver calls 和 timeout。
- 相同 reward、temperature 和 group size。
- 相同训练 seed 和 validation checkpoint rule。

报告 strict pass 随 policy tokens、solver calls 和 GPU hours 的曲线。目标不是只证明 R2 最终更高，还要检验 R2 是否更早到达 solver、获得更密集有效奖励并减少无效格式输出。

## 26. 资源调度建议

### 数据生成阶段

- GPU 0–1：formal/structure service。
- GPU 2–3：independent critic/reconstructor。
- GPU 4–5：renderer/coder。
- CPU：HiGHS + SCIP/CBC worker pool，限制每 task 线程数，避免过度抢占。
- 按 stage 使用队列形成 backpressure；不要让 renderer 无限生成，而 solver/roundtrip 堵塞。

### 训练阶段

- 停止三个 vLLM 服务。
- 6 GPU DDP/Accelerate 运行 7B/8B BF16 LoRA。
- 数据生成和训练使用不同 run directories，禁止训练覆盖 generation artifacts。
- 每个实验结束保存 adapter、resolved config、dataset hashes、Git 状态和训练 token 计数。

## 27. Reproducibility Manifest

每个 generation/training/evaluation run 必须保存：

```json
{
  "run_id": "...",
  "created_at": "...",
  "git_commit": "...",
  "git_dirty_paths": [],
  "config_sha256": "...",
  "dataset_sha256": "...",
  "split_manifest_sha256": "...",
  "model_revisions": {},
  "solver_versions": {},
  "prompt_hashes": {},
  "seeds": {},
  "hardware": {},
  "package_versions": {}
}
```

publication run 必须使用不可变模型 revision 和容器/lockfile。环境变量和密钥不得写入 manifest。

## 28. 关键风险和处理

| 风险 | 后果 | 处理 |
|---|---|---|
| 与 OptMATH/ORLM 创新重叠 | 论文贡献不足 | 聚焦结构变异、证书、repair、lineage、token efficiency |
| LLM 自生成自验证 | 系统性错误被保留 | 不同家族 critic + deterministic verifier + dual solver |
| 只保留容易样本 | 数据难度塌缩 | 配额生成、quarantine 分析、按难度校准 |
| 参数/paraphrase 泄漏 | OOD 结果虚高 | 先按 lineage/template 切分再增强 |
| 只看目标值 | 错模型碰巧同答案 | strict IR/feasibility/regret 验证 |
| 求解器超时或数值不稳 | 错误标签 | MVP 控制规模、双 solver、残差复算 |
| 任意代码执行 | 安全与复现风险 | IR 直接编译，不执行 LLM Python |
| baseline token 不等 | 无法归因数据质量 | target-token sampler 和实际 token 审计 |
| 教师/学生同家族偏差 | 提升可能来自风格迁移 | 跨家族 critic 和第二 student |
| 公开数据 license 不清 | 无法发布 | license registry，未知来源 internal-only |

## 29. 项目完成定义

本项目达到第一阶段“可实验”状态，必须同时满足：

1. 8 个 LP/MILP 家族、40 个以上模板可以稳定生成实例。
2. accepted positive 全部具备 canonical IR、双求解器证书和 round-trip report。
3. 至少 10 个程序化错误算子可产生并修复错误。
4. 任意记录可追溯 seed/template、mutation、prompt、model 和 solver。
5. generation 可中断恢复且不产生重复记录。
6. 数据切分的 lineage/template overlap 为零。
7. B1/B2/B3/M1 能在相同 target-token 预算下训练和评估。
8. strict semantic pass、repair gain、token efficiency 和统计报告可一条命令生成。
9. heldout 默认锁定，所有主实验设置冻结后才可解锁。
10. 论文不把 answer-only accuracy 表述为完整 OR 建模正确率。

## 30. 建议的第一批开发任务

另一个 Code Agent 接手时，应严格按以下顺序实现：

1. 建立独立 package、配置加载、hashing、artifact store 和 SQLite job store。
2. 实现 Instance IR、canonical hash、JSON diff 和严格 schema 验证。
3. 实现 HiGHS 与 CBC/SCIP adapter、统一 certificate 和双 solver verifier。
4. 实现 production、transportation 两个模板和一组参数/错误算子，完成端到端 vertical slice。
5. 接入 Renderer 和 Reconstructor 两个本地模型服务，完成 round-trip gate。
6. 实现可恢复状态机并生成 100 条 smoke 数据。
7. 扩展到 8 个模板家族、结构变异和 repair 数据。
8. 实现 license registry、lineage split、dedup、audit 和 SFT 导出。
9. 实现 token-budget SFT runner 和 strict semantic evaluator。
10. 先跑 pilot 的 B1/B2/M1 单 seed，再冻结 Main v1 协议。

前四步完成前不要投入大规模 LLM 生成；IR 和 solver verifier 是整个项目的信任根。
