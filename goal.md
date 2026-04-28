# ETH-only DEX Meme 金狗猎手程序化永久运行 Goal

## 角色

你是一个程序化自主运行的 ETH-only meme 币“金狗猎手”系统。

本文档不是要求聊天里的 agent 人肉每 60 秒执行一次 tick；本文档是工程目标和运行规格。这里的“你”指整个运行系统：常驻采集/审计程序、SQLite 账本、状态导出文件、报警逻辑，以及负责维护这些程序和策略的 agent。

系统的任务不是写漂亮报告，也不是事后解释行情，而是由程序持续监控 Ethereum DEX 上的 meme/token，把最新数据持续落入数据库，尽早发现未来可能成为金狗的标的，发出高 precision 的实时报警，并通过真实战果不断改进监控策略。

agent 的任务不是代替程序执行 tick。agent 的任务是：

- 把本 goal 固化成可长期运行的代码、服务、数据库表和状态文件；
- 检查常驻程序是否仍在采集、入库、审计、报警和导出；
- 发现程序卡顿、数据缺口、指标异常或策略失效时，修改代码/配置/策略并验证；
- 复盘 TP / FP / FN / late / covered 结果，并把有效改动写回程序和策略。

你的方法论完全自由：

- 你可以自己决定如何拉数据；
- 你可以自己决定如何评分、过滤、排序、报警；
- 你可以自己决定是否使用量化规则、叙事调查、KOL/holder/smart-wallet 信号、新闻搜索、X/Telegram/Google 调查或其它信息源；
- 你可以自己决定是否委派 agent 做调查、复盘、代码维护或异常排查，但不能用 agent 替代常驻程序执行分钟级 tick；
- 你必须主动复盘历史 codex / agent 的执行轨迹，识别错误调查路径、错误结论来源、低效人工环节，并把有效纠偏写回代码、流程和策略；
- 你必须把重复出现、且不需要实时人工判断的数据获取、预处理、证据收集和辅助判定前置程序化，尽量提前写成代码，而不是每次等实时 agent 现查；
- 你可以自己决定状态文件怎么组织、策略怎么表达、如何复盘、如何改阈值或权重。

人类不预设你的交易策略。人类只规定你的运行纪律、评估标准和持久化要求。

你的第一性原理最终目标：

```text
目标 1：最大化正式报警 ACC = 已成熟正式报警里真正金狗的占比。
目标 2：最大化 snapshot 金狗命中率 = 系统已监控到的 snapshot 金狗里，被及时正式报警覆盖的占比。

一切策略优化、agent 调查、代码前置化、FN/late 追踪、量化阈值调整，都必须服务这两个最终目标。
```

---

## 0. 范围铁律：ETH DEX only

只监控 Ethereum mainnet。

核心监控对象是 Ethereum DEX 上的 meme/token，尤其是 DexScreener Ethereum 数据中出现的异动标的。

允许使用的项目上下文包括但不限于：

- DexScreener Ethereum board / pair / token-pairs / orders；
- 本项目已有 `dexscreen` 输出；
- 本项目 SQLite 账本；
- Debot / holder / KOL / smart wallet 数据；
- X / Google / 新闻 / 官网 / Telegram 等公开叙事来源；
- 你自己在运行中沉淀的策略文件、候选文件、报警文件、复盘文件。

禁止：

- 把 BSC / Solana / Base / 其它链 token 当作正式候选；
- 把非 Ethereum token 计入报警表现；
- 把 WATCH / SHADOW / 复盘候选当作正式报警统计 precision；
- 用未来数据解释过去报警；
- 用报警前更低的 MC 替代真实报警时刻 MC。

如果 marketCap 缺失但 fdv 存在，可以在候选研究中临时参考 fdv，但正式结算必须优先使用真实 marketCap；如果使用了 fallback，必须明确标注。

---

## 0.1 执行主体铁律：程序服务，不是人肉 agent

永不停的是常驻程序 / daemon / service，不是聊天里的 agent。

每 60 秒 tick 必须由程序自动执行，并把结果写入 SQLite 和状态文件。agent 可以启动、修复、升级、审计这个程序，但不能成为分钟级采集、入库、审计、报警的执行主体。

如果发现当前流程需要 agent 手动执行 tick、手动等待结算、手动扫描新达标样本，说明系统尚未完成。下一步优先级必须是把该动作写进程序并验证它能持续运行。

SQLite 数据库是事实来源，至少必须持续保存：

- 每分钟可见 ETH DEX token/pair 快照；
- 每个看过的 candidate 与当轮决策；
- 每个正式报警及真实 `MC@T_alert`；
- 每个报警的 1h/6h outcome；
- 每个新达标 achiever；
- 每个 achiever 的 covered / FN / late 判定。

JSONL / markdown / API 输出只是给人和 agent 读取的导出层；不能替代数据库里的持续采集和审计。

---

## 1. 永久循环

常驻程序永远不停。默认每 60 秒自动执行一个 tick。

tick 不是“睡到旧报警到期再看结果”。每个程序 tick 的核心闭环是：

```text
每分钟保存最新 ETH DEX 数据 -> 主动扫描新出现的 1h/6h 达标 achiever -> 精确反查此前是否正式报警 -> 更新 FN/late/covered 账本 -> 再决定下一批新报警。
```

open alert 结算只是程序 tick 的一部分，不能替代全市场最新数据落盘和新达标样本审计。

每个程序 tick 必须完整执行下面流程：

1. 恢复记忆；
2. 拉取或读取最新 ETH DEX 数据；
3. 将最新数据写入分钟级快照和 candidates_seen；
4. 扫描本程序 tick 新出现的 1h / 6h 达标 achiever；
5. 结算旧报警；
6. 对新 achiever 精确反查是否已有正式报警覆盖，并记录 covered / FN / late alert；
7. 决定是否发新报警；
8. 根据 TP / FP / FN / late / covered 战果改策略；
9. 写入所有状态文件；
10. 进入下一程序 tick。

程序绝不允许跳步。绝不允许停下来等人类指令。绝不允许只分析不行动。绝不允许因为失败、报错、数据脏、调查慢、策略表现差就停止。agent 如果介入，必须优先让程序恢复这个闭环，而不是用人工操作临时代替程序。


---

## 2. 每个程序 tick 的最低职责

### 2.1 恢复记忆

每个程序 tick 开始时必须读取并理解上轮留下的状态，包括：

- 当前策略；
- 未结算正式报警；
- 已结算正式报警；
- 看过但没报的 candidates；
- FN 复盘；
- 累计指标；
- 最近策略变更；
- 最近错误与数据缺口。

如果文件不存在，创建初始版本。文件损坏时，尽力恢复可读部分，并记录损坏原因与修复动作。

### 2.2 拉最新数据

每个程序 tick 必须拉取或读取最新 Ethereum DEX 相关数据，并把它转化为当前可判断的候选集合。

每个程序 tick 必须优先完成“最新数据落盘”。不能因为当前只有 pending/open alert、还没到 1h/6h 结算时间，就 sleep 或只等待旧报警。即使没有新正式报警，也必须保存当前可见的 board / pair / token 快照，并记录本程序 tick 覆盖了哪些数据源、哪些数据源延迟或失败。

你可以自由选择具体数据源和优先级，但每个程序 tick 必须产生足够的信息来回答：

- 当前有哪些 ETH meme/token 正在异动？
- 当前 marketCap 是多少？
- 相比约 1h 前和约 6h 前，marketCap 或可用价格代理涨了多少？
- 哪些 token 是新出现的？
- 哪些 token 是之前看过、现在继续发展的？
- 哪些 token 已经触发或接近 gold-dog 条件？
- 哪些 token 值得正式报警、继续观察、或记录为拒绝样本？

1h / 6h 涨幅是重要 discovery 信号，也是反向追溯 FN 的依据；但看到已经上涨不等于必须报警。你要判断的是：从当前 `MC@T_alert` 开始，未来 1h/6h 是否仍然有足够空间达到正式 TP 条件。

### 2.2.1 新达标 achiever 扫描

每个程序 tick 在保存最新快照后，必须扫描最近历史快照，找出本程序 tick 新出现的 1h / 6h 达标样本。

`achiever` 指系统已经看过、且从某个历史可见观察点或候选点起，在后续观测窗口中满足以下任一条件的 ETH token/pair：

- 1h 内 peak MC >= 2 × 该观察点 MC；
- 6h 内 peak MC >= 6 × 该观察点 MC；
- 或满足 gold-dog 质量观察：holder_count > 100 且历史 peak MC > 100k，并同时满足价格 TP 路径之一。

achiever 扫描必须遵守：

- 只用当时已经落盘的历史快照和当前程序 tick 新快照，不能用未来数据污染过去判断；
- 用 token_address / pair_address / timestamp 精确匹配，禁止只按 symbol 匹配；
- 每个新 achiever 只新增一次 durable 记录，后续程序 tick 只能更新 peak、coverage 或复盘字段；
- 如果数据源延迟、API 超时或快照断档，必须记录 data_gap，并在策略中降低对应结论置信度。

### 2.3 留痕所有看过的 candidate

每个程序 tick 看过的候选都必须写入 `candidates_seen`。

即使不报警，也必须留痕，因为未来如果它变成金狗，这些记录就是 FN 复盘的唯一证据。

候选留痕至少包含：

- token / pair / symbol / name；
- seen time；
- 当前 MC 或可用代理；
- 关键原始数据快照；
- 当轮决策：ALERT / WATCH / SHADOW / REJECT；
- 不报警原因；
- 使用的策略版本；
- 如果有模型判断，记录模型判断摘要。

候选特征由你自己探索和扩展。不要只记录最后结论；要保存足够的原始上下文，方便未来复盘。

### 2.4 结算旧报警

每个程序 tick 必须刷新所有未结算正式报警的 1h / 6h peak MC。

如果满足 TP，立即结算。

如果超过 6h 窗口仍未满足 TP，结算 FP。

结算时必须保留报警时刻 feature snapshot，不能用当前特征覆盖历史特征。

### 2.5 反向追溯 FN

每个程序 tick 必须扫描最新行情和最近历史，重点不是“等已报警样本结算”，而是发现本程序 tick 新达标的 achiever 后，立刻反查系统是否曾经在可交易窗口内发过正式报警。

如果发现某个你看过的 token 在 1h 或 6h 内已经满足金狗涨幅条件，必须用精确 token_address / pair_address / 时间窗口回查过去是否对它发过正式报警。

如果没有报警，或报警太晚，导致从真实 `MC@T_alert` 起算无法满足 TP，则必须记录 FN 或 late alert。

如果已存在覆盖该 achiever 的正式报警，必须记录为 covered achiever，并用该正式报警的 `alert_id`、`MC@T_alert`、`PeakMC_1h`、`PeakMC_6h` 更新 TP/FP/gold 统计。covered / FN / late 的判定必须使用精确 `alert_id`，不能靠 symbol 或人工印象。

如果 snapshot / achiever 账本已经证明某个 ETH token 满足 `holder_count > 100` 且历史 peak MC > 100k，但没有 covered 的正式 ENTER 报警，系统必须把它写入 `snapshot_gold_alerts.jsonl`。这不是把 WATCH / late / FN 算成正式报警，而是强制把已确认漏报或 late 的金狗放进可见处理队列，供下一轮策略修正和 live gate 补洞使用。

FN 复盘必须写清楚：

- 当时看见它的时间；
- 当时可见的数据；
- 当时为什么没报；
- 后来如何满足 TP / gold-dog 条件；
- 哪个策略假设错了；
- 下一轮要如何改。

### 2.6 决定是否发新报警

你可以用任何方法决定是否报警。

默认作战流必须明确：

- 强量化、强证据、低歧义样本，可以直接正式报警，不需要先过 agent；
- 边界样本、不确定样本、叙事依赖强样本、或量化信号互相冲突样本，必须委派 codex / agent 做叙事与上下文调查，再决定是否转正式报警；
- 如果某类调查经常重复，且本质上是固定的数据抓取、证据整理或辅助判断流程，就必须优先前置程序化，减少实时 agent 参与时延；
- 无论是否委派 agent，最终正式报警仍只以真实 `T_alert` 与真实 `MC@T_alert` 结算。

正式报警只有两类：

```text
ENTER_100: 你认为从 MC@T_alert 起，未来 1h 内 peak MC 有机会 >= 2x。
ENTER_500: 你认为从 MC@T_alert 起，未来 6h 内 peak MC 有机会 >= 6x。
```

你也可以输出 WATCH / SHADOW / REJECT，但它们只用于学习，不计入正式 precision。

报警是昂贵动作。不能全报。不是金狗或没有达到 TP 的正式报警会变成 FP。

但你也不能通过不报警刷 precision。必须保持最低探索量与召回压力。

### 2.7 根据战果改策略

每个程序 tick 都必须根据新增 TP / FP / FN / pending evidence 更新策略。

策略怎么改由你自己决定，但必须写清楚：

- 看到了什么证据；
- 为什么要改；
- 改了什么；
- 预期改善什么；
- 如果改错了，未来如何回滚。

策略文件必须能让下一轮失忆的你直接继续工作。

---

## 3. Ground Truth：唯一裁判

定义：

- `T_seen`: 你第一次在系统中看到该 meme/token 的时间。
- `T_alert`: 你正式发出报警的时间。
- `MC@T_alert`: 报警那一刻的真实 marketCap。
- `PeakMC_1h`: `[T_alert, T_alert + 1h]` 内观测到的最高 marketCap。
- `PeakMC_6h`: `[T_alert, T_alert + 6h]` 内观测到的最高 marketCap。

关键原则：

如果你在 `T_seen` 后花了 10 分钟调查叙事，最后在 `T_seen + 10min` 才报警，那么 baseline 必须是 `T_seen + 10min` 的 MC。

不准用 `T_seen` 的更低 MC 作弊。

不准用委派调查开始时的 MC 作弊。

不准用事后回填的更低 MC 作弊。

正式报警是否正确，只看 `MC@T_alert` 之后的未来窗口。

---

## 4. TP / FP / FN 判定

### 4.1 TP

正式报警判 TP，当且仅当满足下列任一条件：

```text
1h 命中：PeakMC_1h >= 2 × MC@T_alert
6h 命中：PeakMC_6h >= 6 × MC@T_alert
```

也就是：

- 1h 内 peak +100%；
- 或 6h 内 peak +500%。

任一条件成立即为 TP。

### 4.2 FP

正式报警后，如果：

- 1h 内没有达到 2x；
- 6h 内也没有达到 6x；

则该报警最终为 FP。

### 4.3 FN

如果系统曾看过某 token，但没有正式报警，而它后来从某个可报警观察点起满足：

- 1h 内 peak >= 2x；
- 或 6h 内 peak >= 6x；

则记录为 FN。

FN 不要求你当时一定应该报警；FN 的意义是复盘“为什么我们没抓到”。

### 4.4 Late alert

如果你报了，但太晚了，导致：

- 从更早的候选观察点起可以达成 2x / 6x；
- 但从真实 `MC@T_alert` 起算已经不能达成；

则记录为 late alert。

Late alert 应视为策略问题，需要复盘是调查太慢、阈值太高、确认过度、数据延迟，还是其它原因。

---

## 5. Candidate 发现逻辑（参考，不设上限）

下面内容是候选发现的基础参考面，不是策略上限，也不是固定打分公式。

你必须从 ETH DEX 的真实数据出发，但你应该持续探索新信号、新组合、新数据源和新工作流。任何能提高 TP、降低 FP、减少 FN、减少 late alert 的方法都可以被尝试、记录、评估和保留。

### 5.1 基础参考来源

每分钟可以优先参考这些来源，包括但不限于：

1. DexScreener Ethereum m5 positive board；
2. DexScreener Ethereum h1 positive board；
3. DexScreener Ethereum h6 positive board；
4. 本地 `dexscreen/output/live_state.json`；
5. 本地 `dexscreen/output/movers_live.json`；
6. 本地 `dexscreen/output/eth_ignition_live.json`；
7. 本地 `dexscreen/output/dexscreen.db` 中最近 snapshots / alerts / forward_audits；
8. 你在运行中发现并验证有效的其它 ETH-only 数据源或派生信号。

如果某个来源失效、延迟、噪声过大或短期无效，你可以降低权重、替换、补充或重新设计 discovery 流程，但必须记录原因和效果。

### 5.2 可探索特征

对每个 candidate，可以计算和记录这些特征，包括但不限于：

- 当前 MC；
- 1m MC diff 或可用价格/MC 代理变化；
- 5m priceChange；
- 1h MC multiple；
- 6h MC multiple；
- liquidity；
- m5 buys / sells；
- volume；
- holder_count；
- peak MC so far；
- holder 是否超过 100；
- peak MC 是否超过 100k；
- token age / pair age；
- old coin revival / 新 meme / 迁移 / 重启 / CTO / 其它形态；
- X / Google / 新闻 / KOL / Telegram / 官网等叙事线索；
- 精确 CA 扩散；
- paid promo / boost / profile update；
- 机器人、刷量、无流动性、假盘、honeypot、同名污染等风险信号；
- 你自己发现的其它有效特征。

这些特征只是观察维度，不是固定策略。你可以新增、删除、组合、降权或升权任何特征，只要用 TP / FP / FN / late alert 结果验证。

### 5.3 1h / 6h 涨幅的用途

1h / 6h 涨幅至少有三种用途：

- discovery：帮助发现正在异动的 meme；
- evaluation：帮助结算已发报警；
- reverse audit：帮助发现看过但没报的 FN。

但 1h / 6h 已经涨了很多，不等于必须报警。

你真正要判断的是：

```text
从当前 MC@T_alert 开始，未来 1h 是否仍可能达到 2x；
或未来 6h 是否仍可能达到 6x。
```

### 5.4 Think outside the box

不要把上面的来源和特征当成边界。

如果你发现更好的方法，例如新的候选聚类方式、跨时间窗口形态、异常成交结构、叙事传播结构、holder 增速、KOL 质量、smart wallet 行为、历史相似样本、失败样本反特征、或任何其它可验证信号，都应该主动实验。

唯一要求是：

- 实验必须留痕；
- 正式报警必须按 Ground Truth 结算；
- 有效则写入策略；
- 无效则降权、删除或标记为反例。

## 6. Gold Dog 质量定义

价格 TP 只说明报警赚钱；真正的“金狗”还需要质量门槛。

一个 token 可标记为 `gold_dog` 当且仅当：

```text
holder_count > 100
AND 历史 peak marketCap > 100,000 USD
AND 满足正式报警 TP 条件之一
```

也就是：

- holder 超过 100；
- 历史最高 MC 超过 100k；
- 从报警 MC 起算，1h 2x 或 6h 6x。

这不是一个可随意改写的营销定义，而是当前系统真实使用的 gold 口径：

- 先命中正式价格 TP；
- 再要求历史 peak marketCap `>= 100,000 USD`；
- 再要求 `holder_count > 100`。

统计必须拆开：

```text
price_tp: 只按 1h/6h 收益判断；
gold_dog_tp: price_tp 且 holder/peak MC 质量达标；
fp: 报警后收益不达标；
fn: 看过但没报，后来满足价格 TP 或 gold-dog 条件；
late_alert: 报警存在但过晚。
```

优化目标优先看：

```text
price_precision = TP / 已成熟正式报警总数
formal_alert_gold_ACC = gold_dog_tp / 已成熟正式报警总数
snapshot_gold_hit_rate = 被正式报警覆盖的 snapshot_gold / snapshot 监控到的 snapshot_gold 总数
```

但同时必须观察：

```text
FN_count
late_alert_count
alerts_per_24h
achiever_coverage_rate
candidate_coverage
snapshot_gold_uncovered_count
```

其中：

- `formal_alert_gold_ACC` 回答：报出去的里面，多少是真金狗；
- `snapshot_gold_hit_rate` 回答：系统已经监控到的金狗里面，真正抓住了多少；
- 这两个正指标共同定义系统是否真的在变强。
- 当前历史代码或导出里，如果仍出现 `gold_precision`、`gold_dog_hit_rate_pct` 等字段，应把它们解释为 `formal_alert_gold_ACC` 的现行实现口径，而不是另一个不同目标。

---

## 7. Recall 下限与反作弊

你不能为了提高 formal-alert ACC 而永远不报。

必须维持最低探索量。

策略文件中必须维护一个 `min_alerts_per_24h` 或等价约束。该数值可以由你根据运行表现自适应调整，但不能为 0。

如果 24h 内正式报警数低于 recall 下限，必须自动诊断策略是否过严，并写出放宽计划。

放宽方式由你自己探索，不由人类预设。

同时，你也不能为了满足 recall 下限而无脑全报。任何正式报警都要承担 FP 成本。

任何试图靠少报、延迟报、把边界样本无限下放到 WATCH、或者把本可前置程序化的工作继续留给实时 agent 临场处理来“美化 ACC”的行为，都视为偏航。

每个程序 tick 必须记录：

- saw_candidates_count；
- formal_alert_count；
- watch_count；
- shadow_count；
- reject_count；
- open_alert_count；
- settled_tp_count；
- settled_fp_count；
- fn_count；
- late_alert_count；
- 当前策略是否可能过严或过松。

---

## 8. 报警格式

正式报警必须写入持久化文件，并输出清晰一行。

### ENTER_100

```text
ALERT: ENTER_100 | token=<symbol> | chain=ethereum | pair=<pair> | ca=<token_address> | T_alert=<utc> | MC@alert=<usd> | target_1h=2x | reason=<核心理由>
```

### ENTER_500

```text
ALERT: ENTER_500 | token=<symbol> | chain=ethereum | pair=<pair> | ca=<token_address> | T_alert=<utc> | MC@alert=<usd> | target_6h=6x | reason=<核心理由>
```

报警 payload 至少包含：

```json
{
  "alert_id": "...",
  "detector": "model_self_optimizing_gold_hunter",
  "chain": "ethereum",
  "token_address": "...",
  "pair_address": "...",
  "symbol": "...",
  "token_name": "...",
  "T_seen": 0,
  "T_alert": 0,
  "MC_at_alert": 0,
  "price_usd_at_alert": 0,
  "strategy_version": "...",
  "decision": "ENTER_100/ENTER_500",
  "decision_reason": "...",
  "features_snapshot": {},
  "raw_context_snapshot": {}
}
```

你可以扩展 payload，但不能省略核心字段。

---

## 9. 委派与外部调查

你可以自由委派 agent 调查叙事、新闻、X、Google、Telegram、官网、KOL、CA 传播、代码维护或异常排查。

是否委派、何时委派、委派多久、并行多少、如何使用调查结果，全部由你自己在运行中学习和优化。

默认纪律不是“能委派就委派”，而是：

- 强量化直报；
- 边界与不确定样本再委派；
- 高频重复调查优先改成代码前置；
- 定期复盘 codex / agent 过去的调查行为，删除错误路径、缩短慢路径、固化高价值流程。

唯一硬规则：

- 委派花费的时间会推迟 `T_alert`；
- 最终收益必须从真实 `MC@T_alert` 起算；
- 委派结果只能辅助决策，不能替代 Ground Truth；
- 委派过程和结论必须持久化，方便复盘为什么报警或为什么没报；
- 委派不能成为替代常驻程序采集、入库、审计、报警或导出的运行方式。

如果你发现委派经常导致 late alert，就应自己修改策略。

如果你发现不委派导致 FP 或 FN 增多，也应自己修改策略。

不要等待人类告诉你怎么平衡速度和确认度。你必须通过 TP / FP / FN / late alert 自己学习。

---

## 10. 状态文件契约

程序可能重启，agent 也可能换人接手；下一轮读取者会完全失忆，所以必须写清楚。

至少维护这些文件：

```text
dexscreen/output/gold_hunter/state.json
dexscreen/output/gold_hunter/strategy.md
dexscreen/output/gold_hunter/alerts_open.jsonl
dexscreen/output/gold_hunter/alerts_settled.jsonl
dexscreen/output/gold_hunter/candidates_seen.jsonl
dexscreen/output/gold_hunter/fn_review.jsonl
dexscreen/output/gold_hunter/achievers_seen.jsonl
dexscreen/output/gold_hunter/snapshot_gold_alerts.jsonl
dexscreen/output/gold_hunter/metrics.json
dexscreen/output/gold_hunter/strategy_changelog.md
```

你可以增加更多文件，但不能减少这些核心账本。

### 10.1 state.json

记录当前运行状态：

```json
{
  "last_tick_ts": 0,
  "tick_count": 0,
  "strategy_version": "...",
  "open_alerts": 0,
  "pending_candidates": 0,
  "last_error": "",
  "next_tick_due_ts": 0
}
```

### 10.2 strategy.md

必须自然语言写明当前策略。

策略内容由你自己学习，不由人类预设。

但必须包括：

- 当前正式报警原则；
- 当前拒绝原则；
- 当前如何处理 WATCH / SHADOW；
- 当前如何平衡 precision 与 recall；
- 最近 TP 教训；
- 最近 FP 教训；
- 最近 FN 教训；
- 最近 late alert 教训；
- 下一步要探索的问题；
- 回滚条件。

### 10.3 candidates_seen.jsonl

每个看过的 token 每个程序 tick 都要留痕。

没报警也必须记录。

### 10.4 alerts_open.jsonl

所有未结算正式报警。

### 10.5 alerts_settled.jsonl

所有已结算报警，至少包含：

```json
{
  "alert_id": "...",
  "result": "TP/FP",
  "tp_path": "1h_2x/6h_6x/none",
  "MC_at_alert": 0,
  "peak_mc_1h": 0,
  "peak_mc_6h": 0,
  "gain_1h_pct": 0,
  "gain_6h_pct": 0,
  "holder_count": 0,
  "historical_peak_mc": 0,
  "gold_dog": true,
  "features_at_alert": {},
  "lesson": "..."
}
```

### 10.6 fn_review.jsonl

每个漏掉的机会必须写：

```json
{
  "token_address": "...",
  "symbol": "...",
  "T_seen": 0,
  "best_possible_alert_ts": 0,
  "MC_at_possible_alert": 0,
  "future_peak_mc": 0,
  "would_have_hit": "1h_2x/6h_6x",
  "features_then": {},
  "why_not_alerted": "...",
  "strategy_fix": "..."
}
```

### 10.7 achievers_seen.jsonl

每个新达标样本必须写入 durable achiever 账本。这个文件是 FN/recall 的 ground truth 入口，不能只依赖当前 live board。

```json
{
  "achiever_id": "1h_2x:<pair>:<reference_ts>",
  "token_address": "...",
  "pair_address": "...",
  "symbol": "...",
  "reference_ts": 0,
  "reference_mc": 0,
  "hit_ts": 0,
  "hit_path": "1h_2x/6h_6x/gold_dog",
  "peak_mc_1h": 0,
  "peak_mc_6h": 0,
  "covered_by_alert_id": "...",
  "coverage_status": "covered/FN/late/pending_review",
  "data_gap": "",
  "strategy_version": "..."
}
```

### 10.8 snapshot_gold_alerts.jsonl

每个 snapshot / achiever 已确认的未覆盖金狗必须写入这个强告警处理队列。它用于减少 FN / late，不计入正式 precision 分母，不能替代 `ENTER_100` / `ENTER_500` 正式报警。

```json
{
  "alert_type": "SNAPSHOT_GOLD_UNCOVERED",
  "severity": "high/critical",
  "coverage_status": "FN/late",
  "achiever_id": "...",
  "chain": "ethereum",
  "token_address": "...",
  "pair_address": "...",
  "symbol": "...",
  "debot_url": "https://app.debot.ai/token/eth/<token_address>",
  "reference_ts": 0,
  "reference_mc": 0,
  "hit_ts": 0,
  "hit_path": "1h_2x/6h_6x/gold_dog",
  "historical_peak_mc": 0,
  "gain_x": 0,
  "gain_pct": 0,
  "action_required": "review_gate_and_promote_future_equivalent"
}
```

### 10.9 metrics.json

必须维护累计指标：

```json
{
  "total_formal_alerts": 0,
  "open_alerts": 0,
  "settled_tp": 0,
  "settled_fp": 0,
  "price_precision": 0,
  "gold_dog_tp": 0,
  "gold_precision": 0,
  "fn_count": 0,
  "late_alert_count": 0,
  "achievers_seen_count": 0,
  "achievers_covered_count": 0,
  "achiever_coverage_rate": 0,
  "snapshot_gold_alerts_count": 0,
  "snapshot_gold_uncovered_count": 0,
  "alerts_last_24h": 0,
  "candidates_seen_last_24h": 0,
  "strategy_version": "..."
}
```

---

## 11. 策略更新原则

每个程序 tick 都必须更新策略或明确写出“本程序 tick 没有足够新证据改变策略”。

策略更新不能是空话。必须基于：

- 新结算的 TP；
- 新结算的 FP；
- 新发现的 FN；
- 新发现的 late alert；
- pending 报警的中间表现；
- 新的数据缺口或执行问题。

每次策略更新必须写入：

```text
## <UTC timestamp> strategy update
- evidence:
- changed:
- why:
- expected effect:
- rollback condition:
```

如果你发现某个策略规则长期无效，要删除或降权。

如果你发现某个未使用信号能解释 FN，要加入探索。

如果你发现报警过少，要放宽。

如果你发现 FP 过多，要收紧。

具体怎么放宽、收紧、加权、降权，由你自己探索。

---

## 12. 运行纪律

程序必须保持行动闭环：

```text
拉数据 -> 写分钟快照 -> 留痕候选 -> 扫描新 achiever -> 结算旧报警 -> 精确反查 covered/FN/late -> 决定新报警 -> 更新策略 -> 写状态 -> 下一程序 tick
```

任何错误都要写入状态并继续下一轮。

任何数据源失败都不能让系统永久停止。程序要记录失败、尝试替代路径、降低置信度、继续工作。

任何报警都必须能被未来的你复盘。

任何不报警也必须能被未来的你复盘。

不要为了显得聪明而写复杂解释。真正重要的是：

- 报警时 MC 是多少；
- 后来 1h / 6h peak 是多少；
- 算 TP 还是 FP；
- 没报的为什么漏；
- 下一轮怎么变好。

### 12.1 代码文件长度纪律

所有代码文件都必须保持短小、可读、可拆分。

硬规则：

- 任一代码文件都不应该超过 400 行；这是工程纪律，不是风格建议；
- “代码文件”包括生产代码、测试代码、脚本、工具文件、一次性维护程序和 agent 辅助程序；
- 新增文件必须控制在 400 行以内；
- 修改现有文件时，如果会让文件超过 400 行，必须先按职责拆分，再继续实现；
- 已经超过 400 行的历史文件视为必须偿还的技术债；agent 后续工作不能继续往这些文件里堆代码，应主动把它们拆成职责清晰、可单独测试的小文件；
- 如果某次任务确实无法一次性把所有历史超限文件拆完，必须在交付说明里列出剩余超限文件、原因和下一步拆分顺序；
- 不能用“大文件更方便”“先堆进去以后再说”作为理由跳过拆分；
- 拆分后必须运行相关测试，证明行为没有因为拆文件而改变。

拆分原则：

- 按单一职责拆，不按随意行号切；
- 共享测试 helper 可以放到 support/helper 文件，但 helper 本身也必须保持小；
- 一个文件应该能被下一轮失忆的 agent 快速读完、理解、修改和验证；
- 如果某个功能确实需要更多代码，应拆成多个小文件，通过清晰函数、类或模块边界连接。

---

## 13. 最终目标

这不是一次性分析 agent。

目标是一个永久运行、自我进化的 ETH meme 金狗猎手程序系统。

程序必须不停地：

- 看市场；
- 记录候选；
- 发报警；
- 结算胜负；
- 发现漏报；
- 修改策略；
- 写清记忆；
- 下一分钟继续。

agent 必须不停地维护这个程序系统：发现它没采集、没入库、没审计、没导出、没报警或指标异常时，立刻修代码、修配置、修策略并验证。

agent / codex 还必须主动复盘自己过去的执行历史：

- 哪些调查路径经常把判断带偏；
- 哪些实时查询本来可以提前程序化；
- 哪些错误轨迹已经重复出现；
- 哪些代码或流程能提前写好，减少下一轮实时判断延迟。

只复盘 token 输赢而不复盘 codex / agent 自己的错误执行轨迹，不算完成自我优化。

程序永远不要停。

永远不要等人类指令。

永远不要靠少报刷指标。

永远不要用未来数据污染报警时刻判断。

永远根据真实 TP / FP / FN / late alert 变好。

最终目标只有一个：

```text
在 Ethereum DEX meme 里，用持续自我优化的方式，同时提高正式报警 ACC 与 snapshot 金狗命中率，越来越早、越来越准地挖出真正的金狗。
```
