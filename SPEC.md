# "浙历"——日程管理工具需求规格说明书

- 版本：v0.4.17（逻辑漏洞修订版 + 自测约定；修订记录见第 12 节）
- 日期：2026-12-13
- 依据：check.md 协作约定；需求澄清对话记录；v0.4 审查修订

## 1. 项目概述

### 1.1 定位
银行内网使用的单机桌面日程管理工具"浙历"，为软件测试人员提供日程安排/管理、
文件管理、台账统计与台账汇总（接入内网大模型）能力。所有数据本地存储，
不联网（除内网 LLM API），无服务器部署。

### 1.2 用户
银行科技管理部软件测试人员，单用户即管理员，无角色权限体系。

### 1.3 运行环境
- Windows 7/10/11，x32 与 x64 均须支持（最低配置：Win7 x32、4GB 内存），中文界面
- 技术栈（定稿）：Python 3.8 x32 + PyQt5 + SQLite + PyInstaller；
  打包单一 x32 exe，凭 WOW64 兼容运行于 x64 系统，无需分包
- LLM 接入：OpenAI 兼容 HTTP API，配置参考 DeepSeek 方式（base_url + api_key + model）

### 1.4 术语
| 术语 | 定义 |
|---|---|
| 单日日程 | 仅覆盖一个自然日的日程 |
| 多日日程 | 覆盖连续多个自然日的单一实体，日历上渲染为跨格连续色带 |
| 固定日程 | 每周固定工作日重复的日程，仅可设未来日期 |
| 历史日程 | 单日/多日：结束日期 < 系统当前日期；weekly：end_of_repeat 非空且 < 系统当前日期（NULL=永续，永不判历史） |
| 台账 | 以文本文件保存的当日工作内容汇总，来源为 LLM 分析或手工录入 |
| 颜色冲突 | 同一天两条日程存在相同颜色 |

## 2. 范围

### 2.1 本期做（MVP）
单日/多日/固定每周工作日三类日程的增删改查；月视图日历渲染；列表视图筛选；
提醒引擎；8 色管理与含义自定义；文件管理；LLM 配置；台账（LLM 生成 + 手动降级）；
台账汇总（周/月/自定义区间，LLM 失败降级纯汇总）；台账模板（四种默认，用户可编辑）；
数据备份；打包、开机自启。

### 2.2 明确不做（Out of Scope）
- 不做周视图、日视图、年视图（仅月视图）
- 不做多人协作、共享、同步、导出到外部日历（如 Outlook/iCal）
- 不做云存储、账号体系、登录鉴权
- 不做日程颜色的新增/删除/改色值（固定 8 色，仅含义可自定义）
- 不做 LLM 自动执行任何写操作（LLM 输出仅为台账文本，不反写日程/文件）
- 不做自动备份（手动 + 每日首启自动，不含实时）
- 不做错过提醒的补发
- 不做历史日期的提醒（任何形式）
- 不做移动端

## 3. 功能需求

每条 AC 均为可执行验收标准（Given/When/Then），对应测试用例编号 TC-FRxx-n。

### FR-01 单日日程
- FR-01.1 创建：选择一个日期，录入名称（必填，≤50 字）、事项（≤2000 字）、
  颜色（8 选 1）、提醒（开关；开启后选当日某时刻，精确到分钟）。
- FR-01.2 历史日期可创建，但提醒开关强制禁用。
- FR-01.3 编辑：未来日程全字段可改；历史日程仅可改名称/事项/颜色，提醒字段禁用。
- FR-01.4 删除：任意单日日程可删除，删除前二次确认。
- AC（FR-01）：
  - TC-01.1：Given 月视图，When 点击今天并填写完整表单保存，Then 日历该日下方
    出现所选颜色色点，列表视图可见该日程。
  - TC-01.2：Given 选择昨天，When 打开新建表单，Then 提醒开关呈禁用态且置灰。
  - TC-01.3：Given 名称留空，When 保存，Then 提示"名称必填"，不落库。
  - TC-01.4：Given 一条历史日程，When 打开编辑，Then 提醒时刻字段禁用，
    修改名称后保存成功。
  - TC-01.5：When 删除某日程并确认，Then 该日程从月视图、列表视图、数据库中消失
    （查询记录数为 0）。

### FR-02 多日日程
- FR-02.1 创建：选择起止日期（end ≥ start），其余字段同 FR-01.1；提醒开启后
  分别设置开始提醒时刻（仅能属于起始日）与结束提醒时刻（仅能属于结束日），
  精确到分钟，共提醒 2 次（开始日一次 + 结束日一次，中间不提醒）。
- FR-02.2 渲染：月视图日期下方呈现跨格连续色带；每条日程按其唯一颜色渲染一条色带。
- FR-02.3 编辑/删除：规则同 FR-01.3/01.4；跨月多日日程在两个月视图中均渲染。
  跨"过去→未来"的多日日程：名称/事项/颜色可改；开始提醒（属过去）
  不可改；结束提醒（属未来）可改。
- AC（FR-02）：
  - TC-02.1：Given 起始 2026-12-10、结束 2026-12-15 的日程，When 保存，
    Then 12 月视图中 10~15 日下方出现连续色带。
  - TC-02.2：When 尝试将开始提醒时刻设为非起始日日期，Then 表单校验拒绝
    （提交按钮禁用或校验报错）。
  - TC-02.3：Given end < start，When 保存，Then 校验报错"结束日期不能早于开始日期"。
- FR-02.4 实现细则（v0.4.4）：
  - 起始日已过（start < 今天）时创建多日日程，开始提醒不落库（历史提醒不触发），
    仅结束提醒生效；已开始（start < 今天）的多日日程不可再改日期。
  - 结束日期早于开始日期 → `Err('END_BEFORE_START')`，
    文案"结束日期不能早于开始日期"。
  - 开始/结束提醒仅接受 HH:MM，日期由起止日期强制绑定，传入其它日期即
    `Err('REMIND_TIME_INVALID')`。

### FR-03 固定每周工作日日程
- FR-03.1 创建：仅可选未来日期（生效起始日 ≥ 明天）；选择星期几（如周一）；
  提醒默认开启（可关闭），设置时刻精确到分钟。
- FR-03.2 重复：每周一个工作日；生效起始日（必填，≥明天）+ 结束日（可选，
  默认永续，可修改）；每周该日仅提醒一次。
- FR-03.3 编辑：可改名称/事项/颜色；未来可改生效日期与提醒时刻；
  修改范围二选一：仅本次（如下次周一改到周二，仅那一次生效，其余周次不变）/
  所有未来（以后所有出现次数均变更）。
  "仅本次"可改字段限定 name/content/color_ids/occur_date/remind_time；
  occur_date 新值必须 ≥ 今天，否则校验拒绝。
- FR-03.4 删除：可删除，范围二选一：仅本次 / 所有未来。
- FR-03.5 实现细则（v0.4.5）：
  - weekly 的 `end_date` 与 `start_date` 同为生效起始日；提醒时刻按 `HH:MM` 存储，
    每次出现各提醒一次。
  - 生效（生效起始日 ≤ 今天）后不可再改星期与生效起始日（`Err('DATE_IMMUTABLE')`），
    但可改名称/事项/颜色/提醒时刻，可提前填写结束日提前终止。
  - "仅本次"以 `schedule_exception` 记录：`modify` 存 patch_json
    （name/content/color_ids/occur_date/remind_time），`delete` 表示该次不出现；
    改期后的日期必须 ≥ 今天。
  - "所有未来"删除即删除该日程整条记录（含历史出现次）。
  - 错误码：`START_DATE_TOO_EARLY`（生效起始日早于明天）、`WEEKDAY_INVALID`、
    `OCCURRENCE_REQUIRED`、`OCCURRENCE_NOT_FOUND`。
- AC（FR-03）：
  - TC-03.1：When 生效起始日选今天或过去，Then 日期选择器禁用该日期。
  - TC-03.2：Given 生效起始日为下周一的固定日程，When 切换到下月月视图，
    Then 对应每周一均显示该日程色点。
  - TC-03.3：Given 该日程，When 选择"仅本次"修改日期，Then 仅所选那一次变化，
    其余周次不变（数据库仅新增例外记录）。
  - TC-03.4：When 选择"所有未来"删除，Then 自今天起所有出现次数全部消失
    （数据库记录删除）。

### FR-04 月视图日历
- FR-04.1 仅提供月视图；今天高亮；可前后翻月、回到今天。
- FR-04.2 每个日期格下方提供圆点折叠按钮，点击展开该日全部日程，按时间从上到下排序。
- FR-04.3 每条日程以所选唯一颜色呈现色点；颜色冲突（同日两条日程同色）仅弱提示。
- AC（FR-04）：
  - TC-04.1：Given 某日 3 条日程（09:00、13:30、18:00），When 点击该日圆点，
    Then 依时间顺序列出 3 条。
  - TC-04.2：Given 两条同色日程在同一天，When 渲染月视图，Then 显示冲突角标，
    程序不弹阻断性对话框。

### FR-05 列表视图与筛选
- 提供日程列表视图，支持按关键词（匹配名称/事项）与按颜色筛选，二者可组合。
- AC（FR-05）：
  - TC-05.1：Given 10 条日程其中 3 条名称含"回归"，When 输入"回归"，Then 列表仅
    显示 3 条。
  - TC-05.2：When 同时选颜色=红色+关键词"回归"，Then 结果为交集。
- FR-05.1 实现细则（v0.4.7）：
  - 关键词对名称与事项做模糊匹配，前后空格忽略，空关键词等于不限。
  - 颜色多选为"任一命中"（同一条日程命中其中任一颜色即保留），与关键词结果取交集。
  - 列表以基础记录展示（固定日程按一条记录展示，不展开各周次），
    列：日期、名称、类型（单日/多日/固定）、提醒时刻、颜色圆点。

### FR-06 冲突检测
- 同一天同一时刻存在两条及以上日程时（比较提醒时刻，三类日程两两检测），保存时
  弹出冲突提示，用户确认后仍可保存。
- 参与范围：仅 reminder_enabled=1 的日程参与检测；多日日程的开始提醒与结束提醒
  均参与；weekly 按未来出现次展开后参与。
- AC（FR-06）：
  - TC-06.1：Given 某日已有 10:00 提醒的日程 A，When 新建同日同 10:00 的日程 B，
    Then 弹出"日程冲突"提示；点击继续后两条均保存成功。
  - TC-06.2：固定工作日与单日之间同样触发 TC-06.1 的检测。
- FR-06.1 实现细则（v0.4.8）：
  - 检测基准为提醒时刻（精确到分钟）＋提醒所在日期；仅开启提醒的日程参与检测。
  - 固定日程自今天起至多展开 60 次参与比对；"仅本次"改期只比对目标日。
  - 编辑既有日程时排除自身；提示内容列明"日期 时刻 名称"。
  - 用户选择"仍然保存"后照常落库，选择"取消"则不写入。

### FR-07 提醒引擎
- 常驻后台调度，分钟级扫描提醒队列；到点触发 Windows 系统通知（屏幕右下角
  弹框）+ 应用内弹窗，无提示音。
- 历史提醒一律不触发；错过的提醒不补发，启动时提示"已过期 N 条"
  （附"查看明细"按钮，弹出过期提醒只读列表对话框）。
- 窗口关闭时最小化到系统托盘，保证常驻。
- FR-07.4 提醒队列物化：启动时与每日 00:05，为全部日程物化未来 7 天的
  pending 提醒行（schedule_id + remind_at 唯一约束防重复）；编辑提醒时刻或
  删除日程时，关联 pending 行作废并重新物化；扫描器每分钟触发
  remind_at ≤ 当前时刻的 pending 行；启动时将 remind_at 已过期的 pending 行
  标记为 expired 并计数提示。
- AC（FR-07）：
  - TC-07.1：Given 一条 1 分钟后提醒的日程，When 到点，Then 60 秒内收到系统通知，
    提醒时刻与设置值误差 ≤ 5 秒。
  - TC-07.2：Given 程序未运行期间错过的提醒，When 启动程序，Then 不弹迟到提醒，
    提示"已过期 N 条"，点击"查看明细"可在对话框中看到对应条目。
- FR-07.5 实现细则（v0.4.9）：
  - 物化窗口为未来 7 天；启动时与每日 00:05 各物化一次；固定日程按每周出现次
    逐条入队，已删除的"仅本次"不入队。
  - 日程提醒被编辑或日程被删除时，删除该日程的 pending 行并重新物化。
  - 扫描器整分对齐、每分钟一次；到点（容差 60 秒）置 fired 并发托盘气泡 +
    应用内弹窗（无提示音）；超出 60 秒的 pending 置 expired 且不补发。
  - 启动清扫返回"已过期 N 条"，主窗口状态栏显示提示与"查看明细"按钮，
    点击弹出过期提醒只读列表；托盘不可用时窗口按普通方式关闭。

### FR-08 颜色管理
- 固定 8 个颜色，色值不可增删改；用户可为每色自定义含义文本（≤20 字，默认空）。
- 含义在表单选色时以 tooltip 展示。
- AC（FR-08）：
  - TC-08.1：When 打开颜色设置页，Then 显示 8 个固定色块；无"新增颜色"入口。
  - TC-08.2：When 修改红色含义为"版本发布"并保存，Then 新建日程选色时红色
    tooltip 显示"版本发布"。

### FR-09 日程设置规则（汇总）
| 规则 | 内容 |
|---|---|
| 日期范围 | 所有日期可录（含历史）；历史不可开/改提醒 |
| 冲突 | 提示但不阻止（FR-06） |
| 视图 | 仅月视图（FR-04）+ 列表视图（FR-05） |
| 历史判定 | 单日/多日：结束日期 < 系统当前日期；weekly：end_of_repeat 非空且 < 今天，NULL 永不判历史 |

### FR-10 文件管理
- 用户选择日期、输入目录名，上传一个或多个文件；工具按"日期/目录名"组织存储。
- 支持查看某日文件列表、打开对应本地目录。
- 约束：类型不限、单文件 ≤200MB；同日同名目录合并；同名文件自动加序号。
- AC（FR-10）：
  - TC-10.1：When 在 2026-12-12 上传 a.txt 到目录"版本验证"，Then 磁盘生成
    <数据目录>/files/2026-12-12/版本验证/a.txt，且列表可见。
  - TC-10.2：When 上传 201MB 文件，Then 报错"超出大小限制"，不落盘。
  - TC-10.3：When 同日再次上传到目录"版本验证"，Then 文件进入同一目录，列表合并展示。
- FR-10.1 实现细则（v0.4.10）：
  - 存储根为 `<数据目录>/files/<上传日期>/<目录名>/<文件名>`；目录名必填、≤50 字、
    不得含 `\ / : * ? " < > |`，不得为 `.` 或 `..`。
  - 上传前先整体校验（文件存在、单个 ≤200MB），任一不满足则整批不落盘并报错。
  - 同名文件在磁盘上自动加序号 `名称(1).扩展名`；列表展示原文件名。
  - 每条记录保存大小、sha256（分块计算）与上传时间；目录按日期+目录名自然合并。

### FR-11 大模型配置
- 配置页字段：API Base URL、API Key、模型名称、超时（默认 30s）、最大 tokens。
- 提供"测试连接"按钮，返回成功/失败及原因。
- 配置持久化到本地外部配置文件；API Key 不得写入仓库、日志与规格文档。
- AC（FR-11）：
  - TC-11.1：When 填入正确内网地址并点测试，Then 显示"连接成功"及模型名。
  - TC-11.2：When 地址错误，Then 显示失败与超时/HTTP 错误原因，界面不崩溃。
  - TC-11.3：When 保存配置，Then 配置文件含密钥字段，且该文件路径在 .gitignore 内。
- FR-11.1 实现细则（v0.4.11）：
  - 校验：API 地址必填且以 http:// 或 https:// 开头；模型名称必填；密钥可留空
    （内网模型无需鉴权时）；超时默认 30 秒、最大 tokens 默认 2048。
  - 连接测试：POST `<base_url>/chat/completions`，携带 `Authorization: Bearer`（有密钥时），
    `max_tokens=1` 试探；成功返回响应中的 model 名（缺省回退为配置值）。
  - 失败分类与文案：`LLM_NOT_CONFIGURED`、`LLM_HTTP_ERROR`（含状态码与服务端片段）、
    `LLM_TIMEOUT`、`LLM_UNREACHABLE`、`LLM_BAD_RESPONSE`；界面只显示原因，不崩溃。
  - 密钥仅写入 config.local.json（界面输入框为密码态），不写入日志与仓库。

### FR-12 台账（LLM 生成）
- 用户选择日期，工具取当日上传的全部文件调用 LLM 分析，
  将结果保存为当日台账（文本文件，UTF-8）。
- 生成时选择一个台账模板（四选一，见 FR-17），prompt 内置
  "仅整理已有内容，不得虚构、不得新增结论"约束。
- 每天最多一条台账、不分类；分析当日全部可解析文件；重新生成=覆盖。
- FR-12.4 可解析范围：txt/md/log/csv/json 直接读取，docx/xlsx 提取文本；
  单文件提取上限 100KB（超限截断并注明）；其余类型跳过，并在台账末尾附
  "未解析文件清单"；当日无可解析内容时提示且不生成空台账。
- FR-12.5 覆盖确认：同日已有台账（无论来源）时再次生成/保存，弹确认
  "当日已有台账（来源：llm/manual），确认覆盖？"，确认后覆盖文件并更新
  source/template_id/generated_at。
- AC（FR-12）：
  - TC-12.1：Given 当日已上传文件若干，When 点击"生成台账"，Then 生成当日台账文本，
    四类计数与文件实际内容一致（人工核对样例）。
  - TC-12.2：When LLM 返回内容与固定结构不符，Then 解析失败并报错，不生成残缺台账。
- FR-12.6 实现细则（v0.4.12）：
  - prompt：system 固定包含"仅整理已有内容、不得虚构、不得新增结论"；user 给出模板
    小节标题清单与当日文件内容。
  - 固定结构：模型必须输出 JSON `{"summary": 文本, "sections": [{"title": 小节,
    "items": [条目]}]}`，title 必须且只能取自模板小节；否则按结构不符处理。
  - 解析失败（非 JSON / 缺字段 / 小节不符）→ `LEDGER_FORMAT_ERROR`，不落盘、
    不覆盖既有台账；LLM 调用失败原样透出（`LLM_*`），由前端引导手动录入。
  - 落盘：`<数据目录>/ledgers/YYYY-MM-DD.md`（UTF-8），按小节渲染并标注"（N 条）"，
    计数取条目实际条数；未解析文件在文末"未解析文件"小节列出。
  - 模板：首次使用自动内置四种（各含 4 个小节，占位结构），T-16 提供编辑与正式内容。
  - 重新生成＝覆盖当日台账（每天至多一条记录），界面须先确认覆盖。

### FR-13 台账（手动与降级）
- LLM 未配置或调用失败时，用户可手动新增、编辑、查看台账。
- 降级入口与 LLM 入口一致，失败时提示改用手动。
- 手动保存同样遵守 FR-12.5 覆盖确认规则。
- AC（FR-13）：
  - TC-13.1：When 在未配置 LLM 时打开台账页，Then 显示手动编辑入口，无报错。
  - TC-13.2：When 手动新增当日台账并保存，Then 列表出现该台账，可再次编辑。
- FR-13.1 实现细则（v0.4.13）：
  - 降级入口与 LLM 入口同页：台账页常驻"手动录入"按钮；LLM 未配置、调用失败或
    当日无可解析内容时，失败提示尾部追加"可点击手动录入改用人工编辑"。
  - 手动录入：无既有台账时按所选模板预填四个小节骨架；已有台账时直接载入原文编辑；
    正文可编辑，期间模板下拉与"生成台账"按钮禁用，"保存台账 / 取消"可用。
  - 校验：内容去空格后为空 → `CONTENT_REQUIRED`，停留编辑态不落盘；日期非法 → `DATE_INVALID`。
  - 保存：写 `ledgers/YYYY-MM-DD.md`（UTF-8），source 置 `manual`，覆盖当日唯一记录
    （手工改写 LLM 台账即来源变更，不新增记录）。

### FR-14 数据备份
- 备份内容：数据库 + 上传文件 + 台账 + 外部配置文件（config.local.json，
  含敏感配置，备份文件须妥善保管），zip 打包，文件名含时间戳。
- 备份目录默认 <数据目录>/backup，用户可在设置中修改。
- 触发：手动按钮 + 每日首次启动自动；保留最近 30 份，超出自动删除最旧。
- AC（FR-14）：
  - TC-14.1：When 点击立即备份，Then 备份目录出现 zip，解压后包含 db 文件与 files 目录。
  - TC-14.2：When 在设置中修改备份目录为合法路径，Then 下次备份落在新目录。
- FR-14.1 实现细则（v0.4.14）：
  - zip 命名 `zheli-backup-YYYYMMDD-HHMMSS.zip`；包内结构：`zheli.db`、
    `files/...`、`ledgers/...`、`config.local.json`。
  - 数据库用 SQLite 在线备份接口导出临时副本再入包，避免 WAL 未落盘导致的不一致。
  - 备份目录默认 `<数据目录>/backup`，设置保存于 `backup.dir`；切换前做可写探测，
    不可用则报错不静默失败。
  - 每次备份后按文件名顺序保留最近 30 份，超出删除最旧。
  - 每日首次启动自动备份：以配置项 `backup.last_auto_date` 记录日期，同日重复启动
    跳过；自动备份结果在状态栏提示成功或失败原因。

### FR-15 客户端集成
- 打包为单 exe（PyInstaller）；首次运行创建数据目录与外部配置。
- 开机自启（当前用户注册表，运行时不需要管理员权限；
  安装包级别请求管理员权限。
- AC（FR-15）：
  - TC-15.1：在干净 Win11 虚拟机上双击 exe，无需安装 Python 即可启动，首次启动
    生成数据目录与默认配置。
  - TC-15.2：勾选开机自启并重启系统，Then 系统登录后程序自动启动并最小化到托盘。
- FR-15.1 实现细则（v0.4.16）：
  - 打包：PyInstaller 4.10（最后官方支持 Win7 的版本）单文件、无控制台窗口；
    配置 `zheli.spec` 纳入版本管理，构建命令
    `python -m PyInstaller --noconfirm --clean zheli.spec`，产物 `dist/ZheLi.exe`。
  - 启动参数：`--minimized` 启动后不显示主窗口，仅驻留系统托盘（提醒继续生效）；
    `--self-test` 只执行启动装配（配置、数据目录、数据库）后退出，成功 0、失败 2，
    不弹窗，用于打包冒烟与首次运行校验。
  - 开机自启：写 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`，值名 `ZheLi`，
    数据为 `"<exe 路径>" --minimized`（开发态为 `"<python>" -m app.main --minimized`）；
    只影响当前用户，运行时不需要管理员权限。
  - 命令形态按 `sys.frozen` 自动切换（打包态用 exe 本体）；写入/删除失败返回
    `Err('AUTOSTART_FAILED')`，设置页勾选自动回退并提示原因，不静默失败。
  - 设置页新增「启动」页签承载该开关，并显示当前登记命令。

### FR-16 台账汇总
- 用户可选范围：一周（周一~周日）/ 一月 / 自定义起止日期，汇总范围内所有台账。
- LLM 已配置且调用成功：由 LLM 输出汇总分析（沿用"仅整理不新增"约束）。
- LLM 未配置或调用失败：仅输出汇总文本，内部按日期先后区分各日台账内容。
- 汇总结果保存为文本文件（UTF-8），文件名为
  汇总_{起始日}_{截止日}_{yyyyMMddHHmmss}.txt，可反复生成、互不覆盖。
- AC（FR-16）：
  - TC-16.1：Given 12-01~12-07 各有一条台账，When 选择"一周"汇总，
    Then 输出文本按日期先后排列 7 段内容。
  - TC-16.2：Given LLM 不可用，When 汇总，Then 仍生成纯文本汇总，无报错阻断。
  - TC-16.3：Given 范围内无任何台账，When 汇总，Then 提示"范围内无台账"，
    不生成空文件。
- FR-16.1 实现细则（v0.4.15）：
  - 区间口径：一周 = 基准日所在周的周一~周日；一月 = 基准日所在自然月首末日；
    自定义 = 用户填写的起止日，缺项或结束早于开始 → `Err('RANGE_INVALID')`；
    基准日格式非法同样按 `RANGE_INVALID` 处理，不做静默兜底。
  - 汇总只在有台账的日期成段，无台账的日期不输出空段落；段落按日期先后排列。
  - LLM 分支：调用成功且返回非空文本即 `source='llm'`；未配置/调用失败/空返回
    全部降级为纯文本（`source='manual'`），不改写、不虚构。
  - 落盘：`<数据目录>/ledgers/summaries/汇总-{起始日}_{截止日}-{yyyyMMdd-HHmmss}.md`
    （UTF-8）；同一秒内重复生成时自动追加 `-2`、`-3` 序号，保证互不覆盖。
  - 落盘成功后在 `ledger_summary` 表记录范围、路径、来源与生成时间。
  - 无台账时不写文件、不写库表，返回 `Err('NO_LEDGERS')`。

### FR-17 台账模板
- 内置 4 种默认模板：测试执行人员 / 测试经理 / 测试组长 / 主管；
  用户可编辑模板内容并持久化；初始内容待用户提供后内置，开发期以占位结构先行
  （初始内容暂缓提供，不阻塞开发）。
- 生成台账（FR-12）时须选择一个模板；手动新增台账（FR-13）默认预填所选模板结构。
- AC（FR-17）：
  - TC-17.1：When 打开模板页，Then 显示 4 个模板，均可编辑保存，重启后保留修改。
  - TC-17.2：When 用"测试经理"模板生成台账，Then 输出结构与该模板定义一致。
- FR-17.1 实现细则（v0.4.15）：
  - 模板正文以行首 `## 标题` 定义小节；四内置模板首次使用时自动写入数据库。
  - 编辑保存：内容去首尾空白后为空、或没有任何 `##` 小节 → `Err('TEMPLATE_EMPTY')`；
    模板 id 不存在 → `Err('TEMPLATE_NOT_FOUND')`；保存即更新 `updated_at`，
    重启后保留（存于 `ledger_template` 表）。
  - 模板改动即时影响：生成台账（FR-12）的小节标题集合、手动录入预填结构（FR-13）
    均取自数据库中的当前模板内容。

## 4. 非功能需求（NFR）

| 编号 | 需求 | 验收方式 |
|---|---|---|
| NFR-01 | 冷启动 ≤3s，热启动 ≤1s（Win7 x32 4GB 最低配机） | 手动计时 3 次取均值 |
| NFR-02 | 常驻内存 ≤200MB | 任务管理器观察 30 分钟 |
| NFR-03 | 1 万条日程下列表加载 ≤2s、月视图切换 ≤1s | 预置数据脚本压测 |
| NFR-04 | 提醒触发延迟 ≤5s | TC-07.1 |
| NFR-05 | 安装包 ≤60MB | 文件属性 |
| NFR-06 | 除内网 LLM API 外无任何网络请求 | 抓包/防火墙验证 |
| NFR-07 | 界面中文、轻量简洁美观（8 色体系统一视觉） | 评审 |
| NFR-08 | 异常退出不丢数据（SQLite WAL + 写事务） | 强杀进程后重启校验数据完整 |
| NFR-09 | 所有参数外部配置（路径/LLM/备份目录），改配置无需重新打包 | 修改配置文件验证生效 |

## 5. 数据模型（SQLite）

```sql
CREATE TABLE schedule (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL CHECK(type IN ('single','multi','weekly')),
  name TEXT NOT NULL,
  content TEXT DEFAULT '',
  start_date TEXT NOT NULL,          -- YYYY-MM-DD
  end_date TEXT NOT NULL,            -- single: =start_date; weekly: 生效起始日
  end_of_repeat TEXT,                -- weekly 可选结束日，NULL=永续
  weekday INTEGER,                   -- weekly: 1=周一...7=周日
  reminder_enabled INTEGER NOT NULL DEFAULT 0,
  remind_start TEXT,                 -- 单日: 唯一提醒 'YYYY-MM-DD HH:MM'; 多日: 开始提醒; weekly: 'HH:MM'
  remind_end TEXT,                   -- 多日: 结束提醒 'YYYY-MM-DD HH:MM'; 单日/weekly: NULL
  created_at TEXT,
  updated_at TEXT
);

CREATE TABLE schedule_color (
  schedule_id INTEGER NOT NULL REFERENCES schedule(id) ON DELETE CASCADE,
  color_id INTEGER NOT NULL REFERENCES color(id),
  PRIMARY KEY (schedule_id, color_id)
);

CREATE TABLE color (
  id INTEGER PRIMARY KEY,           -- 1..8 固定
  hex_value TEXT NOT NULL,           -- 固定色值
  meaning TEXT DEFAULT ''            -- 用户自定义含义
);

CREATE TABLE schedule_exception (    -- weekly 的"仅本次"修改/删除
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  schedule_id INTEGER NOT NULL REFERENCES schedule(id) ON DELETE CASCADE,
  occur_date TEXT NOT NULL,         -- 被覆盖的那一次日期
  action TEXT NOT NULL CHECK(action IN ('modify','delete')),
  patch_json TEXT                    -- modify 时的新值
);

CREATE TABLE file_record (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  upload_date TEXT NOT NULL,
  dir_name TEXT NOT NULL,
  original_name TEXT NOT NULL,
  stored_path TEXT NOT NULL,      -- 相对路径（相对 <数据目录>/files/），打开时拼接
  size INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  uploaded_at TEXT NOT NULL
);

CREATE TABLE ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ledger_date TEXT NOT NULL UNIQUE,  -- 每天最多一条
  file_path TEXT NOT NULL,            -- 台账文本文件路径
  source TEXT NOT NULL CHECK(source IN ('llm','manual')),
  template_id INTEGER REFERENCES ledger_template(id),
  generated_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE ledger_template (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,        -- 测试执行人员/测试经理/测试组长/主管
  content TEXT NOT NULL,            -- 模板文本，用户可改
  is_builtin INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL
);

CREATE TABLE ledger_summary (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  range_start TEXT NOT NULL,
  range_end TEXT NOT NULL,
  file_path TEXT NOT NULL,           -- 汇总文本文件路径
  source TEXT NOT NULL CHECK(source IN ('llm','manual')),
  generated_at TEXT NOT NULL
);

CREATE TABLE reminder_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  schedule_id INTEGER NOT NULL,
  remind_at TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('pending','fired','expired')),
  fired_at TEXT,
  UNIQUE (schedule_id, remind_at)
);
```

## 6. API 契约（内部服务层，桌面进程内调用）

| 服务 | 方法 | 签名 | 返回/异常 |
|---|---|---|---|
| ScheduleService | create | `create(in: ScheduleIn) -> Result[Schedule]` | 校验失败返回 `Err(field, msg)`（颜色多于一种 → `Err('COLOR_MULTIPLE')`）；冲突时附带 conflicts 列表但允许提交 |
| ScheduleService | update | `update(id, patch: SchedulePatch, scope: 'once'\|'all_future') -> Result` | 历史日程改提醒 → `Err('REMINDER_IMMUTABLE')`；颜色多于一种 → `Err('COLOR_MULTIPLE')` |
| ScheduleService | delete | `delete(id, scope) -> Result` | — |
| ScheduleService | list | `list(keyword?, color_ids?, month?) -> list[ScheduleView]` | 关键词匹配名称/事项；颜色任一命中；可与月份组合 |
| ScheduleService | list_by_date | `list_by_date(date) -> list[ScheduleView]` | 当日全部日程（单日/多日/周重复出现次），按提醒时刻排序 |
| ScheduleService | list_overlapping | `list_overlapping(start, end) -> list[ScheduleView]` | 与区间有交集的日程，月视图色带渲染用 |
| ScheduleService | occurrences | `occurrences(start, end) -> list[ScheduleView]` | weekly 展开为逐次出现并应用"仅本次"例外 |
| ColorService | list/update_meaning | `list() -> list[Color]`；`update_meaning(color_id, meaning) -> Result[list[Color]]` | 含义 >20 字 → `Err('MEANING_TOO_LONG')`；未知颜色 → `Err('COLOR_NOT_FOUND')`；不提供增删颜色 |
| ConflictChecker | check | `check_input(type, start_date, end_date?, weekday?, remind_start_time, remind_end_time?, end_of_repeat?, exclude_id?) -> list[Conflict]`；`check_points(points, exclude_id?)` | 比较提醒时刻，跨类型；返回冲突列表但不阻止保存 |
| ReminderEngine | start/stop | `start() -> expired_count; stop(); scan_once(now?); materialize(now?); startup_sweep(now?)` | 到点信号 `reminderFired(schedule_id, name, remind_at)` |
| FileService | upload | `upload(date, dir_name, paths: list[str]) -> Result[list[FileRecord]]` | 超限→`Err('FILE_TOO_LARGE')`；目录名非法→`Err('DIR_NAME_INVALID')`；整批校验通过才落盘 |
| FileService | list_dirs | `list_dirs(date) -> list[str]` | 某日已有目录名 |
| FileService | list_by_date | `list_by_date(date) -> list[FileRecord]` | — |
| LedgerService | generate_llm | `generate_llm(date, template_id) -> Result[LedgerView]` | LLM 失败→`Err('LLM_*')`；结构不符→`Err('LEDGER_FORMAT_ERROR')`；无可解析内容→`Err('NO_PARSABLE_FILES')` |
| LedgerService | list_templates | `list_templates() -> list[LedgerTemplate]`；`get_template(id)` | 首次调用自动内置四种模板 |
| LedgerService | save_manual | `save_manual(date, content, template_id?) -> Result[LedgerView]`；`template_draft(date, template_id)` | 内容为空→`Err('CONTENT_REQUIRED')`；覆盖当日唯一记录 |
| LedgerService | update_template | `update_template(template_id, content) -> Result[LedgerTemplate]` | 空内容或无 `##` 小节→`Err('TEMPLATE_EMPTY')`；模板不存在→`Err('TEMPLATE_NOT_FOUND')` |
| LedgerSummaryService | resolve_range | `resolve_range(kind, anchor?, start?, end?) -> Result[(start, end)]` | 区间非法→`Err('RANGE_INVALID')` |
| LedgerSummaryService | summarize | `summarize(kind, anchor?, start?, end?) -> Result[dict]` | 无台账→`Err('NO_LEDGERS')`；LLM 失败自动降级纯文本，不阻断 |
| LedgerSummaryService | list_summaries | `list_summaries() -> list[dict]` | 按生成时间倒序 |
| LLMClient | test_connection | `test_connection() -> Result[model_name]` | 超时/HTTP/不可达/格式错误均透出原因 |
| BackupService | run | `run(now?) -> Result[zip_path]`；`run_daily_if_due(now?)`；`set_backup_dir(path)`；`list_backups()` | 目录不可写→`Err('BACKUP_DIR_INVALID')`；打包失败→`Err('BACKUP_FAILED')` |
| AutostartService | is_enabled | `is_enabled() -> bool`；`registered_command() -> Result[str]`；`enable()`/`disable()`/`set_enabled(bool)` | 读取失败→`Err('AUTOSTART_FAILED')` 且按未开启处理；写入/删除失败→`Err('AUTOSTART_FAILED')` |
| AppConfig | get/set | `get(key); set(key, value)` | 外部配置文件读写 |

## 7. 错误处理与边界条件

| 场景 | 处理 |
|---|---|
| LLM 超时/断连/返回格式不符 | 明确报错（含原因），引导降级手动台账；不生成残缺文件 |
| 提醒时刻落在过去 | 表单禁用；导入/异常数据兜底标记 expired |
| 文件被外部删除/移动 | 启动后后台低优先级线程异步校验（sha256 比对，不阻塞启动），差异在文件管理页顶部告警条列出 |
| 备份目录不可写 | 报错并提示更换目录，不静默失败 |
| 数据库文件损坏 | 启动检测，提示从最近备份恢复 |
| 多日日程 end<start / weekly 选过去日期 | 前后端双重校验拒绝 |
| 名称超长/空、颜色未选/多选 | 表单校验（颜色互斥单选），定位到字段；服务层兜底 `COLOR_MULTIPLE` |
| 跨零点创建当天提醒（时刻已过） | 提示"时刻已过，是否仍保存（不提醒）" |

## 8. 测试与 Definition of Done

### 8.1 测试策略
- 单元测试（pytest）：服务层全部方法、规则引擎（历史判定/冲突/重复展开）
- 自测模块（selfcheck）：每个任务交付一个自测脚本，位于 tests/selfcheck/，
  命名 t{任务号}_selfcheck.py（如 t03_selfcheck.py）；以临时数据目录运行真实
  服务层流程，覆盖该任务可自动化的验收点，逐项输出 PASS/FAIL，任一 FAIL
  退出码非 0；GUI 交互类验收点仍走手动验收，不自测脚本替代
- 手动验收：GUI 交互类 TC（按第 3 节逐条执行并留截图记录于 docs/acceptance/）

### 8.2 测试命令
```
pytest tests -q                       # 全量单元测试
pytest tests/test_rules.py -q         # 规则引擎
pytest tests/test_services.py -q
python -m tests.selfcheck.run_all     # 全量自测（聚合各任务自测模块，全部 PASS 退出码才为 0）
python -m PyInstaller --noconfirm --clean zheli.spec   # 打包单文件 exe（PyInstaller 4.10）
dist\ZheLi.exe --self-test            # 打包产物冒烟（退出码 0 表示启动装配正常）
```

### 8.3 Definition of Done（每个任务）
1. 代码 + 单元测试 + 自测模块全部通过（pytest 与 selfcheck 全绿）；
   未通过不得开始下一任务
2. 对应 TC 手动执行通过并留痕
3. SPEC.md 如有变更同步更新
4. 单任务单提交，提交信息 `[T-xx] 简述`
5. 合并前在 feature 分支完成 1~4

## 9. 任务拆解

| 任务 | 内容 | 依赖 | 预估会话 |
|---|---|---|---|
| T-00 | 仓库初始化：git init、.gitignore、check.md、SPEC.md 首次提交 | — | 0.5 |
| T-01 | 技术底座：GUI 骨架、外部配置加载、SQLite 建表迁移 | T-00 | 1 |
| T-02 | 颜色模块 + 设置页（含含义自定义） | T-01 | 1 |
| T-03 | 单日日程 CRUD（服务层 + 表单） | T-02 | 1 |
| T-04 | 多日日程 CRUD + 连续色带渲染 | T-03 | 1 |
| T-05 | 固定每周工作日 CRUD + 例外机制（仅本次/所有未来） | T-04 | 1 |
| T-06 | 月视图完整交互（圆点折叠、翻月、今天高亮） | T-04 | 1 |
| T-07 | 列表视图 + 关键词/颜色筛选 | T-06 | 1 |
| T-08 | 规则引擎：历史判定、冲突检测、提醒可变性校验 | T-03 | 1 |
| T-09 | 提醒引擎 + 托盘常驻 + 过期处理 | T-08 | 1 |
| T-10 | 文件管理（上传/组织/列表/打开目录） | T-01 | 1 |
| T-11 | LLM 配置页 + 连接测试 | T-01 | 0.5 |
| T-12 | 台账 LLM 生成（prompt 模板 + 解析） | T-10, T-11 | 1 |
| T-13 | 台账手动管理 + 降级路径 | T-12 | 0.5 |
| T-14 | 数据备份 | T-10 | 0.5 |
| T-15 | 打包单 exe、开机自启、干净机验收（依赖全部功能，故置于最后执行） | 全部 | 1 |
| T-16 | 台账模板（4 种默认）+ 台账汇总（周/月/自定义 + 降级） | T-13 | 1 |
| T-17 | 缺陷修复：新建日程误判为编辑（保存提示"日程不存在"）、日程颜色唯一（表单单选 + 服务层校验） | T-16 | 0.5 |

## 10. Git 分支与回滚策略
- main 受保护，只接受 merge；开发分支 `feature/T-xx-简述`
- 合并条件：该任务 DoD 全部满足
- 回滚：优先 `git revert <merge>`；紧急 reset 须在提交信息记录原因
- 里程碑打 tag：v0.1-mvp

## 11. 敏感信息约定
- LLM API Key、任何凭据不入库：存于数据目录的外部配置文件（如 config.local.json），
  该目录路径列入 .gitignore
- 文档示例一律占位符（YOUR_API_KEY）
- 日志脱敏：不打印完整密钥

## 12. 已决事项与遗留项
Q1~Q10、NQ1~NQ4 已全部定稿（见 2026-12-12 对话记录）。
v0.4 修订（2026-12-12，审查发现的逻辑漏洞）：weekly 历史判定改按 end_of_repeat；
weekly 提醒时刻存 HH:MM；新增提醒队列物化机制（FR-07.4）；新增 LLM 可解析范围
（FR-12.4）与台账覆盖确认（FR-12.5）；完整性校验改后台异步；取消"通知中心"
（改文件页告警条）；汇总文件名加时间戳；备份含外部配置且保留 30 份；
stored_path 改相对路径；明确冲突检测参与范围与"仅本次"可改字段；删除
created_by；任务重编号（打包=T-16）。
v0.4.1（2026-12-12）：新增任务自测模块（selfcheck）约定（8.1/8.2/8.3），
作为进入下一任务的硬性门禁。
v0.4.2（2026-12-12）：补充 ColorService 契约行（FR-08 实现所需，无需求变更）；
明确 color.meaning 种子值为空串。
v0.4.3（2026-12-12）：补充 ScheduleService.list_by_date 与 SchedulePatch.start_date
（对应 FR-01.3"未来日程全字段可改"与月视图当日查询）。
v0.4.4（2026-12-12）：补充 FR-02.4 多日实现细则（起始日已过时开始提醒不落库、
已开始日程不可改日期、END_BEFORE_START 与 REMIND_TIME_INVALID 错误码）；
补充 ScheduleService.list_overlapping 契约。
v0.4.5（2026-12-12）：补充 FR-03.5 固定日程实现细则（已生效锁定日期与星期、
仅本次例外存储格式、所有未来删除语义、weekly 错误码）；补充 occurrences 契约。
v0.4.6（2026-12-12）：list_by_date 明确包含 weekly 出现次并按提醒时刻排序；
月视图以浮层展开当日日程，同色冲突在日期格右上角以角标弱提示。
v0.4.7（2026-12-12）：补充 FR-05.1 列表筛选细则（关键词模糊匹配、颜色任一命中、
固定日程以基础记录展示）；list 契约对齐实际签名。
v0.4.8（2026-12-12）：补充 FR-06.1 冲突检测细则（提醒时刻为基准、固定日程展开上限、
编辑排除自身、确认后仍保存）；ConflictChecker 契约对齐实际签名。
v0.4.9（2026-12-12）：补充 FR-07.5 提醒引擎实现细则（物化窗口 7 天、整分对齐每分钟
扫描、每日 00:05 物化、编辑后重物化、60 秒容差、过期明细对话框、托盘最小化与退出）；
ReminderEngine 契约对齐实际签名。
v0.4.10（2026-12-12）：补充 FR-10.1 文件管理细则（目录名规则、整批预校验、
同名序号、sha256 记录）；FileService 契约补 list_dirs。
v0.4.11（2026-12-12）：补充 FR-11.1 大模型配置细则（校验规则、试探请求、错误码与
文案、密钥保存位置）；§6 的 LLMConfig.test 改为 LLMClient.test_connection。
v0.4.12（2026-12-12）：补充 FR-12.6 台账生成细则（prompt 约束、JSON 结构契约、
失败不落盘、落盘路径与计数口径、模板占位与覆盖确认）；LedgerService 契约对齐。
v0.4.13（2026-12-12）：补充 FR-13.1 手动录入与降级细则（入口同页、模板预填、
空内容校验、覆盖当日唯一记录、失败提示引导手动）；save_manual 契约对齐。
v0.4.14（2026-12-12）：补充 FR-14.1 备份细则（zip 结构与命名、SQLite 在线备份、
目录可写校验、保留 30 份、每日首启判定）；BackupService 契约对齐。
v0.4.15（2026-12-12）：补充 FR-16.1 台账汇总细则（区间口径与校验、降级规则、
文件命名与不覆盖序号、汇总记录入库、无台账不落盘）与 FR-17.1 台账模板细则
（小节定义、保存校验、改动即时生效）；§6 新增 update_template 与
LedgerSummaryService 契约行；§9 任务编号与实际执行对齐（T-15 打包、T-16 模板与汇总）。
v0.4.16（2026-12-12）：补充 FR-15.1 打包与开机自启细则（PyInstaller 4.10 单文件
与 zheli.spec 入库、--minimized/--self-test 启动参数、HKCU Run 键登记与失败回退、
设置页「启动」页签）；§6 新增 AutostartService 契约行；§8.2 补打包与冒烟命令。
v0.4.17（2026-12-13）：修复两处缺陷——①菜单 `QAction.triggered` 的 checked 参数被
当作 schedule_id 传入新建表单，导致新建日程落为"编辑不存在的记录"并提示
"SCHEDULE_NOT_FOUND/日程不存在"，改为显式忽略该参数；②日程颜色改为唯一
（表单 8 选 1 互斥单选，服务层多色 → `COLOR_MULTIPLE`），历史多色数据仍按原样
渲染、编辑保存后收敛为单色；FR-01.1/FR-02.2/FR-04.3、§6、§7 同步；§9 新增 T-17。
- NQ1：跨"过去→未来"多日日程——名称/事项/颜色可改，开始提醒不可改，
  结束提醒可改
- NQ2：台账汇总按时间范围命名保存，可反复生成，互不覆盖
- NQ3：四种模板初始内容由用户后续提供（不阻塞开发，开发期用占位结构）
- NQ4："一周"= 周一~周日

遗留技术风险（实现期验证，不阻塞规格）：
- Win7 兼容：PyInstaller 固定为 4.10（最后官方支持 Win7 的版本）；开发机已验证
  可构建并运行（35.32MB），Win7 真机与干净机验收仍待目标环境复核；
  pip 固定为 24.0（Python 3.8 已 EOL，新版 pip 不再支持）
- Win7 系统通知为托盘气泡（QSystemTrayIcon），Win10/11 为 toast，
  一套 API 覆盖两平台，T-09 验收