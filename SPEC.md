# "浙历"——日程管理工具需求规格说明书

- 版本：v0.6.3（exe 图标缓存刷新与打包自检；上一版 v0.6.2 颜色圆点重构 + 应用图标）
- 日期：2026-12-14
- 依据：check.md 协作约定；需求澄清对话记录
- 配套文档：check.md（协作、交付、测试与 DoD 流程）；CHANGELOG.md（版本修订、缺陷修复、遗留风险）；
  docs/acceptance/（手动验收留痕）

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
单日/多日/固定每周工作日三类日程的增删改查；月/周/年三视图日历渲染；列表视图筛选；
提醒引擎；8 色管理与含义自定义；文件管理；LLM 配置；台账（LLM 生成 + 手动降级）；
台账汇总（周/月/自定义区间，LLM 失败降级纯汇总）；台账模板（四种默认，用户可编辑）；
数据备份；打包、开机自启。

### 2.2 明确不做（Out of Scope）
- 不做日视图与农历展示（FR-04 已含月/周/年三视图）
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
- FR-02.2 渲染：月视图日期下方呈现跨格连续色带；每条日程按其唯一颜色渲染一条色带；
  跨月多日日程在两个月视图中均渲染。
- FR-02.3 编辑/删除：规则同 FR-01.3/01.4。跨"过去→未来"的多日日程：名称/事项/
  颜色可改；开始提醒（属过去）不可改；结束提醒（属未来）可改。
- FR-02.4 起始日已过：在起始日已过（start < 今天）时创建多日日程，开始提醒不落库
  （历史提醒不触发），仅结束提醒生效；已开始（start < 今天）的多日日程不可再改日期。
- FR-02.5 校验：结束日期早于开始日期 → `Err('END_BEFORE_START')`，文案
  "结束日期不能早于开始日期"；开始/结束提醒仅接受 `HH:MM`，日期由起止日期强制绑定，
  传入其它日期 → `Err('REMIND_TIME_INVALID')`。
- AC（FR-02）：
  - TC-02.1：Given 起始 2026-12-10、结束 2026-12-15 的日程，When 保存，
    Then 12 月视图中 10~15 日下方出现连续色带。
  - TC-02.2：When 尝试将开始提醒时刻设为非起始日日期，Then 表单校验拒绝
    （提交按钮禁用或校验报错）。
  - TC-02.3：Given end < start，When 保存，Then 校验报错"结束日期不能早于开始日期"。

### FR-03 固定每周工作日日程
- FR-03.1 创建：仅可选未来日期（生效起始日 ≥ 明天）；选择星期几（如周一）；
  提醒默认开启（可关闭），设置时刻精确到分钟。
- FR-03.2 重复：每周一个工作日；生效起始日（必填，≥明天）+ 结束日（可选，
  默认永续，可修改）；每周该日仅提醒一次。`end_date` 与 `start_date` 同为生效
  起始日；提醒时刻按 `HH:MM` 存储，每次出现各提醒一次。
- FR-03.3 编辑：可改名称/事项/颜色；未来可改生效日期与提醒时刻；
  修改范围二选一：仅本次（如下次周一改到周二，仅那一次生效，其余周次不变）/
  所有未来（以后所有出现次数均变更）。
- FR-03.4 删除：可删除，范围二选一：仅本次 / 所有未来。
- FR-03.5 生效后锁定：流程生效（生效起始日 ≤ 今天）后不可再改星期与生效起始日
  （`Err('DATE_IMMUTABLE')`），但可改名称/事项/颜色/提醒时刻，可提前填写结束日
  提前终止。
- FR-03.6 "仅本次"例外：以 `schedule_exception` 记录，`modify` 存 patch_json
  （可改字段限定 name/content/color_ids/occur_date/remind_time），`delete`
  表示该次不出现；改期后的日期必须 ≥ 今天，否则校验拒绝。改期落入某日期的
  "仅本次"例外，在该日期同样呈现并参与提醒物化：occurrences 同时展开原日期在
  区间外、patch.occur_date 落入区间内的例外，保证改期后目标日期的月视图/当日面板
  可见且提醒可触发。
- FR-03.7 "所有未来"删除：删除该日程整条记录（含历史出现次）。
- FR-03.8 校验与错误码：`START_DATE_TOO_EARLY`（生效起始日早于明天）、
  `WEEKDAY_INVALID`、`OCCURRENCE_REQUIRED`、`OCCURRENCE_NOT_FOUND`。
- AC（FR-03）：
  - TC-03.1：When 生效起始日选今天或过去，Then 日期选择器禁用该日期。
  - TC-03.2：Given 生效起始日为下周一的固定日程，When 切换到下月月视图，
    Then 对应每周一均显示该日程色点。
  - TC-03.3：Given 该日程，When 选择"仅本次"修改日期，Then 仅所选那一次变化，
    其余周次不变（数据库仅新增例外记录）。
  - TC-03.4：When 选择"所有未来"删除，Then 自今天起所有出现次数全部消失
    （数据库记录删除）。

### FR-04 日历视图（月 / 周 / 年）
- FR-04.1 提供月、周、年三种视图，在日历页内切换；翻页粒度分别为月、周、年，
  并提供“今天/今年”回到当前；不展示中国农历。
- FR-04.2 月视图：7 列 × 6 行网格（周一起始），今天以主色圆点高亮，非本月日期淡化；
  单日日程在日期下方以颜色圆点表示（最多 4 个，超出以 +N 提示），跨日日程在圆点下方
  以圆角色带跨格连续呈现；点击任意日期格（含圆点区），右侧“当日日程”面板展示该日
  全部日程，按提醒时刻从上到下排序。
- FR-04.3 周视图：顶部 7 天表头（今天高亮），有提醒时刻的日程落入时间轴对应小时，
  无提醒时刻的日程进入“全天”区；点击日期列切换到月视图并选中该日，双击日期列新建日程。
- FR-04.4 年视图：12 个迷你月点阵，有日程的日期以浅色圆点标记，今天以主色圆点标记；
  点击月份切换到月视图并定位该月。
- FR-04.5 每条日程以所选唯一颜色呈现；颜色冲突（同日两条日程同色）在月视图日期格
  右上角以角标弱提示，右侧面板显示同色提示，不弹阻断性对话框。
- AC（FR-04）：
  - TC-04.1：Given 某日 3 条日程（09:00、13:30、18:00），When 点击该日日期格，
    Then 右侧当日面板依时间顺序列出 3 条。
  - TC-04.2：Given 两条同色日程在同一天，When 渲染月视图，Then 显示冲突角标，
    程序不弹阻断性对话框。
  - TC-04.3：Given 本周内一条 09:00 提醒日程与一条无提醒跨日日程，When 打开周视图，
    Then 前者落在 09:00 时间轴、后者出现在全天区。
  - TC-04.4：Given 某日存在日程，When 打开年视图，Then 该日期显示圆点；
    点击该月份进入月视图并定位该月。

### FR-05 列表视图与筛选
- FR-05.1 关键词筛选：匹配名称与事项，模糊匹配，前后空格忽略，空关键词等于不限。
- FR-05.2 颜色筛选：可多选，语义为"任一命中"（同一条日程命中其中任一颜色即保留），
  与关键词结果取交集。
- FR-05.3 列表行：以基础记录展示（固定日程按一条记录展示，不展开各周次），
  列：日期、名称、类型（单日/多日/固定）、提醒时刻、颜色圆点。
- AC（FR-05）：
  - TC-05.1：Given 10 条日程其中 3 条名称含"回归"，When 输入"回归"，Then 列表仅
    显示 3 条。
  - TC-05.2：When 同时选颜色=红色+关键词"回归"，Then 结果为交集。

### FR-06 冲突检测
- FR-06.1 基准：提醒时刻（精确到分钟）＋提醒所在日期；三类日程两两检测；保存时
  弹出冲突提示，用户确认后仍可保存。
- FR-06.2 参与范围：仅 reminder_enabled=1 的日程参与检测；多日日程的开始提醒与
  结束提醒均参与；weekly 按未来出现次展开后参与。
- FR-06.3 展开上限：固定日程自今天起至多展开 60 次参与比对；"仅本次"改期只比对
  目标日；展开被 60 次上限截断时，冲突确认框附加提示"仅扫描了未来约 60 周的
  出现次数，更远周次未参与冲突检测"。
- FR-06.4 交互：编辑既有日程时排除自身；提示内容列明"日期 时刻 名称"；
  用户选择"仍然保存"后照常落库，选择"取消"则不写入。
- AC（FR-06）：
  - TC-06.1：Given 某日已有 10:00 提醒的日程 A，When 新建同日同 10:00 的日程 B，
    Then 弹出"日程冲突"提示；点击继续后两条均保存成功。
  - TC-06.2：固定工作日与单日之间同样触发 TC-06.1 的检测。

### FR-07 提醒引擎
- FR-07.1 常驻后台调度，分钟级扫描提醒队列；到点触发 Windows 系统通知（屏幕右下角
  弹框）+ 应用内弹窗，无提示音。
- FR-07.2 历史提醒一律不触发；错过的提醒不补发，启动时提示"已过期 N 条"
  （附"查看明细"按钮，弹出过期提醒只读列表对话框）。
- FR-07.3 窗口关闭时最小化到系统托盘，保证常驻；托盘不可用时窗口按普通方式关闭。
- FR-07.4 队列物化：启动时与每日 00:05，为全部日程物化未来 7 天的 pending 提醒行
  （schedule_id + remind_at 唯一约束防重复）；固定日程按每周出现次逐条入队，
  已删除的"仅本次"不入队；编辑提醒时刻或删除日程时，关联 pending 行作废并重新物化。
- FR-07.5 扫描与判定：扫描器整分对齐、每分钟触发 remind_at ≤ 当前时刻的 pending 行；
  到点（容差 60 秒）置 fired 并发托盘气泡 + 应用内弹窗；超出 60 秒的 pending 置
  expired 且不补发；启动清扫将已过期 pending 置 expired 并返回"已过期 N 条"，
  主窗口状态栏显示提示与"查看明细"按钮。
- FR-07.6 日志治理：物化去重比对仅加载物化区间内的 reminder_log 行，不随历史行
  全表扫描；过期提醒明细最多返回最近 200 条（`expired_details(limit=200)`）；
  启动清扫时清理 90 天前的 fired/expired 日志（`purge_old`），防止 reminder_log
  无界膨胀。
- FR-07.7 跨天刷新：常驻（托盘）运行时每 60 秒比对系统日期，跨天后自动重扫提醒队列
  并刷新月视图/列表/文件/台账视图，"今天"高亮与历史判定不滞留在前一天。
- AC（FR-07）：
  - TC-07.1：Given 一条 1 分钟后提醒的日程，When 到点，Then 60 秒内收到系统通知，
    提醒时刻与设置值误差 ≤ 5 秒。
  - TC-07.2：Given 程序未运行期间错过的提醒，When 启动程序，Then 不弹迟到提醒，
    提示"已过期 N 条"，点击"查看明细"可在对话框中看到对应条目。

### FR-08 颜色管理
- 固定 8 个颜色，色值不可增删改；用户可为每色自定义含义文本（≤20 字，默认空）。
  设置页只展示“颜色 / 含义”两列，色值通过色块悬停提示提供，不单独占列。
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
| 视图 | 月/周/年三视图（FR-04）+ 列表视图（FR-05） |
| 历史判定 | 单日/多日：结束日期 < 系统当前日期；weekly：end_of_repeat 非空且 < 今天，NULL 永不判历史 |

### FR-10 文件管理
- FR-10.1 上传：用户选择日期、输入目录名，上传一个或多个文件；工具按"日期/目录名"
  组织存储，存储根为 `<数据目录>/files/<上传日期>/<目录名>/<文件名>`。
- FR-10.2 浏览：支持查看某日文件列表、打开对应本地目录。
- FR-10.3 约束：类型不限、单文件 ≤200MB；同日同名目录合并；同名文件在磁盘上自动
  加序号 `名称(1).扩展名`，列表展示原文件名。
- FR-10.4 目录名规则：必填、≤50 字、不得含 `\ / : * ? " < > |`、不得为 `.` 或 `..`；
  非法 → `Err('DIR_NAME_INVALID')`。
- FR-10.5 整批预校验：上传前先整体校验（文件存在、单个 ≤200MB），任一不满足则整批
  不落盘并报错（超限 → `Err('FILE_TOO_LARGE')`）。
- FR-10.6 元数据：每条记录保存大小、sha256（分块计算）与上传时间；stored_path 为
  相对 `<数据目录>/files/` 的相对路径，打开时拼接。
- FR-10.7 重复上传：同日同目录下已存在同名且同内容（sha256 一致）的文件时跳过拷贝
  与入库，仅在状态栏提示跳过清单（`Ok.extra['duplicates']`）；同名不同内容仍按序号并存。
- FR-10.8 删除：文件列表支持删除选中记录，二次确认后同时删除数据库记录与磁盘文件；
  磁盘文件已缺失时仅删记录不报错；记录不存在 → `Err('FILE_NOT_FOUND')`。
- AC（FR-10）：
  - TC-10.1：When 在 2026-12-12 上传 a.txt 到目录"版本验证"，Then 磁盘生成
    <数据目录>/files/2026-12-12/版本验证/a.txt，且列表可见。
  - TC-10.2：When 上传 201MB 文件，Then 报错"超出大小限制"，不落盘。
  - TC-10.3：When 同日再次上传到目录"版本验证"，Then 文件进入同一目录，列表合并展示。

### FR-11 大模型配置
- FR-11.1 配置项：API Base URL、API Key、模型名称、超时（默认 30s）、最大 tokens
  （默认 2048）。
- FR-11.2 校验：API 地址必填且以 http:// 或 https:// 开头；模型名称必填；密钥可留空
  （内网模型无需鉴权时）。
- FR-11.3 测试连接：POST `<base_url>/chat/completions`，携带 `Authorization: Bearer`
  （有密钥时），`max_tokens=1` 试探；成功返回响应中的 model 名（缺省回退为配置值），
  失败返回原因，界面不崩溃。
- FR-11.4 持久化与密钥：配置写入数据目录的外部配置文件 config.local.json（界面输入框
  为密码态）；API Key 不得写入仓库、日志与规格文档。
- FR-11.5 错误分类与文案：`LLM_NOT_CONFIGURED`、`LLM_HTTP_ERROR`（含状态码与服务端
  片段）、`LLM_TIMEOUT`、`LLM_UNREACHABLE`、`LLM_BAD_RESPONSE`；界面只显示原因。
- AC（FR-11）：
  - TC-11.1：When 填入正确内网地址并点测试，Then 显示"连接成功"及模型名。
  - TC-11.2：When 地址错误，Then 显示失败与超时/HTTP 错误原因，界面不崩溃。
  - TC-11.3：When 保存配置，Then 配置文件含密钥字段，且该文件路径在 .gitignore 内。

### FR-12 台账（LLM 生成）
- FR-12.1 生成：用户选择日期，工具取当日上传的全部文件调用 LLM 分析，将结果保存为
  当日台账（文本文件，UTF-8）。
- FR-12.2 模板与 prompt 约束：生成时选择一个台账模板（四选一，见 FR-17）；prompt 的
  system 固定包含"仅整理已有内容，不得虚构、不得新增结论"约束，user 给出模板小节
  标题清单与当日文件内容。
- FR-12.3 唯一性：每天最多一条台账、不分类；分析当日全部可解析文件；重新生成=覆盖。
- FR-12.4 可解析范围：txt/md/log/csv/json 直接读取，docx/xlsx 提取文本；单文件提取
  上限 100KB（超限截断并注明）；其余类型跳过，并在台账末尾附"未解析文件清单"；
  当日无可解析内容时提示且不生成空台账（`Err('NO_PARSABLE_FILES')`）。
- FR-12.5 提取健壮性：docx 内部 XML 损坏时按空内容容错（不阻断当日台账生成）；
  docx/xlsx 解压总字节超 64MB 视为不可解析（防 zip bomb）；xlsx 提取包含数值/日期等
  原始值单元格（共享字符串索引不混入）。
- FR-12.6 内容总量上限：当日全部文件送入模型的内容总量上限默认 512KB（配置项
  `ledger.prompt_total_limit` 可调），超出部分截断注明，整体超出的文件列入
  "未解析文件"并注明原因。
- FR-12.7 输出结构：模型必须输出 JSON
  `{"summary": 文本, "sections": [{"title": 小节, "items": [条目]}]}`，title 必须
  且只能取自模板小节；非 JSON / 缺字段 / 小节不符 → `Err('LEDGER_FORMAT_ERROR')`，
  不落盘、不覆盖既有台账；LLM 调用失败原样透出 `LLM_*`，由前端引导手动录入。
- FR-12.8 落盘：`<数据目录>/ledgers/YYYY-MM-DD.md`（UTF-8），按小节渲染并标注
  "（N 条）"，计数取条目实际条数；未解析文件在文末"未解析文件"小节列出。
- FR-12.9 覆盖确认：同日已有台账（无论来源）时再次生成/保存，弹确认"当日已有台账
  （来源：llm/manual），确认覆盖？"，确认后覆盖文件并更新 source/template_id/generated_at。
- FR-12.10 模板内置：首次使用自动内置四种（各含 4 个小节，占位结构），模板内容与
  编辑见 FR-17。
- AC（FR-12）：
  - TC-12.1：Given 当日已上传文件若干，When 点击"生成台账"，Then 生成当日台账文本，
    四类计数与文件实际内容一致（人工核对样例）。
  - TC-12.2：When LLM 返回内容与固定结构不符，Then 解析失败并报错，不生成残缺台账。

### FR-13 台账（手动与降级）
- FR-13.1 降级入口：LLM 未配置或调用失败时，用户可手动新增、编辑、查看台账；入口与
  LLM 入口同页——台账页常驻"手动录入"按钮；LLM 未配置、调用失败或当日无可解析内容时，
  失败提示尾部追加"可点击手动录入改用人工编辑"。
- FR-13.2 手动录入：无既有台账时按所选模板预填四个小节骨架；已有台账时直接载入原文
  编辑；正文可编辑，期间模板下拉与"生成台账"按钮禁用，"保存台账 / 取消"可用。
- FR-13.3 校验：内容去空格后为空 → `Err('CONTENT_REQUIRED')`，停留编辑态不落盘；
  日期非法 → `Err('DATE_INVALID')`。
- FR-13.4 保存：写 `ledgers/YYYY-MM-DD.md`（UTF-8），source 置 `manual`，覆盖当日唯一
  记录（手工改写 LLM 台账即来源变更，不新增记录）；同样遵守 FR-12.9 覆盖确认规则。
- AC（FR-13）：
  - TC-13.1：When 在未配置 LLM 时打开台账页，Then 显示手动编辑入口，无报错。
  - TC-13.2：When 手动新增当日台账并保存，Then 列表出现该台账，可再次编辑。

### FR-14 数据备份
- FR-14.1 备份内容：数据库 + 上传文件 + 台账 + 脱敏后的外部配置文件（config.local.json
  中 api_key 等敏感字段以 `***` 掩码后入包，本机配置文件不受影响），zip 打包，文件名
  含时间戳 `zheli-backup-YYYYMMDD-HHMMSS.zip`。
- FR-14.2 包内结构：`zheli.db`、`files/...`、`ledgers/...`、`config.local.json`（脱敏副本）。
- FR-14.3 数据库导出：用 SQLite 在线备份接口导出临时副本再入包，避免 WAL 未落盘导致
  的不一致。
- FR-14.4 备份目录：默认 `<数据目录>/backup`，用户可在设置中修改（配置项 `backup.dir`）；
  切换前做可写探测，不可用 → `Err('BACKUP_DIR_INVALID')`，不静默失败。
- FR-14.5 触发：手动按钮 + 每日首次启动自动；以配置项 `backup.last_auto_date` 记录日期，
  同日重复启动跳过；自动备份结果在状态栏提示成功或失败原因。
- FR-14.6 保留策略：保留最近 30 份，超出按文件名顺序删除最旧。
- FR-14.7 失败：打包失败 → `Err('BACKUP_FAILED')`。
- AC（FR-14）：
  - TC-14.1：When 点击立即备份，Then 备份目录出现 zip，解压后包含 db 文件与 files 目录。
  - TC-14.2：When 在设置中修改备份目录为合法路径，Then 下次备份落在新目录。

### FR-15 客户端集成
- FR-15.1 打包：PyInstaller 4.10（最后官方支持 Win7 的版本）单文件、无控制台窗口；
  配置 `zheli.spec` 纳入版本管理，构建命令
  `python -m PyInstaller --noconfirm --clean zheli.spec`，产物 `dist/ZheLi.exe`；
  首次运行创建数据目录与外部配置。
- FR-15.2 启动参数：`--minimized` 启动后不显示主窗口，仅驻留系统托盘（提醒继续生效）；
  `--self-test` 只执行启动装配（配置、数据目录、数据库）后退出，成功 0、失败 2，
  不弹窗，用于打包冒烟与首次运行校验。
- FR-15.3 开机自启：写 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`，值名
  `ZheLi`，数据为 `"<exe 路径>" --minimized`（开发态为 `"<python>" -m app.main --minimized`）；
  只影响当前用户，运行时不需要管理员权限；命令形态按 `sys.frozen` 自动切换。
- FR-15.4 自启失败处理：读取失败按未开启处理；写入/删除失败返回
  `Err('AUTOSTART_FAILED')`，设置页勾选自动回退并提示原因，不静默失败。
- FR-15.5 设置页新增「启动」页签承载该开关，并显示当前登记命令。
- FR-15.6 单实例守护：以 QLocalServer/QLocalSocket（键名 `ZheLi-single-instance`）保证
  仅一个实例运行；二次启动时唤醒已有实例的主窗口并退出本次进程；异常退出残留的 socket
  自动清理，不阻塞正常启动；`--self-test` 不参与单实例判定。
- AC（FR-15）：
  - TC-15.1：在干净 Win11 虚拟机上双击 exe，无需安装 Python 即可启动，首次启动
    生成数据目录与默认配置。
  - TC-15.2：勾选开机自启并重启系统，Then 系统登录后程序自动启动并最小化到托盘。

### FR-16 台账汇总
- FR-16.1 范围：一周（周一~周日）/ 一月 / 自定义起止日期，汇总范围内所有台账。
- FR-16.2 区间口径：一周 = 基准日所在周的周一~周日；一月 = 基准日所在自然月首末日；
  自定义 = 用户填写的起止日；缺项、结束早于开始或基准日格式非法 → `Err('RANGE_INVALID')`，
  不做静默兜底。
- FR-16.3 分支：LLM 已配置、调用成功且返回非空文本 → 由 LLM 输出汇总分析（沿用
  "仅整理不新增"约束，source='llm'）；LLM 未配置/调用失败/空返回 → 仅输出汇总文本
  （source='manual'），按日期先后区分各日台账内容，不改写、不虚构、不阻断。
- FR-16.4 段落规则：只在有台账的日期成段，无台账的日期不输出空段落；段落按日期先后排列。
- FR-16.5 落盘：`<数据目录>/ledgers/summaries/汇总-{起始日}_{截止日}-{yyyyMMdd-HHmmss}.md`
  （UTF-8）；同一秒内重复生成时自动追加 `-2`、`-3` 序号，保证互不覆盖、可反复生成。
- FR-16.6 入库：落盘成功后在 `ledger_summary` 表记录范围、路径、来源与生成时间。
- FR-16.7 空范围：范围内无台账时不写文件、不写库表，返回 `Err('NO_LEDGERS')`，
  提示"范围内无台账"。
- AC（FR-16）：
  - TC-16.1：Given 12-01~12-07 各有一条台账，When 选择"一周"汇总，
    Then 输出文本按日期先后排列 7 段内容。
  - TC-16.2：Given LLM 不可用，When 汇总，Then 仍生成纯文本汇总，无报错阻断。
  - TC-16.3：Given 范围内无任何台账，When 汇总，Then 提示"范围内无台账"，
    不生成空文件。

### FR-17 台账模板
- FR-17.1 内置 4 种默认模板：测试执行人员 / 测试经理 / 测试组长 / 主管；初始内容待用户
  提供后内置，开发期以占位结构先行（初始内容暂缓提供，不阻塞开发）；首次使用时自动写入
  数据库 `ledger_template` 表。
- FR-17.2 使用：生成台账（FR-12）时须选择一个模板；手动新增台账（FR-13）默认预填所选
  模板结构。
- FR-17.3 小节定义：模板正文以行首 `## 标题` 定义小节。
- FR-17.4 编辑保存：用户可编辑模板内容并持久化；内容去首尾空白后为空、或没有任何 `##`
  小节 → `Err('TEMPLATE_EMPTY')`；模板 id 不存在 → `Err('TEMPLATE_NOT_FOUND')`；
  保存即更新 `updated_at`，重启后保留。
- FR-17.5 改动即时生效：生成台账（FR-12）的小节标题集合、手动录入预填结构（FR-13）
  均取自数据库中的当前模板内容。
- AC（FR-17）：
  - TC-17.1：When 打开模板页，Then 显示 4 个模板，均可编辑保存，重启后保留修改。
  - TC-17.2：When 用"测试经理"模板生成台账，Then 输出结构与该模板定义一致。

## 4. 非功能需求（NFR）

| 编号 | 需求 | 验收方式 |
|---|---|---|
| NFR-01 | 冷启动 ≤3s，热启动 ≤1s（Win7 x32 4GB 最低配机） | 手动计时 3 次取均值 |
| NFR-02 | 常驻内存 ≤200MB | 任务管理器观察 30 分钟 |
| NFR-03 | 1 万条日程下列表加载 ≤2s、月视图切换 ≤1s | 预置数据脚本压测 |
| NFR-04 | 提醒触发延迟 ≤5s | TC-07.1 |
| NFR-05 | 安装包 ≤60MB | 文件属性 |
| NFR-06 | 除内网 LLM API 外无任何网络请求 | 抓包/防火墙验证 |
| NFR-07 | 界面中文、轻量简洁美观：iOS 浅色设计令牌（主色 #2563EB、圆角 8/12、字号 9/10/10.5/12pt）统一全局 QSS 与自绘画布；字号以 pt 计以保证各档 DPI 缩放下为整数设备像素，字重仅用 400/700；颜色选择统一为自绘圆点（选中外环 + 对勾）；应用图标为“蓝底日历 + 潮线”，提供 16–256 多尺寸 ICO，打包产物 exe 内嵌同一 ICO 且由打包脚本自检并刷新 Shell 图标缓存；8 色体系统一视觉 | 评审 |
| NFR-08 | 异常退出不丢数据（SQLite WAL + 写事务） | 强杀进程后重启校验数据完整 |
| NFR-09 | 所有参数外部配置（路径/LLM/备份目录），改配置无需重新打包 | 修改配置文件验证生效 |
| NFR-10 | LLM 调用（台账生成/台账汇总/连接测试）在后台线程执行，按钮置灰并提示进度，界面全程不冻结 | 弱网/超时场景下操作界面其他功能无卡顿 |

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
| ReminderEngine | start/stop | `start() -> expired_count; stop(); scan_once(now?); materialize(now?); startup_sweep(now?); purge_old(now?, days=90); expired_details(limit=200)` | 到点信号 `reminderFired(schedule_id, name, remind_at)` |
| FileService | upload | `upload(date, dir_name, paths: list[str]) -> Result[list[FileRecord]]`（Ok.extra['duplicates'] 为同名同内容跳过清单） | 超限→`Err('FILE_TOO_LARGE')`；目录名非法→`Err('DIR_NAME_INVALID')`；整批校验通过才落盘 |
| FileService | delete | `delete(record_id) -> Result[FileRecord]` | 记录不存在→`Err('FILE_NOT_FOUND')`；同时删除磁盘文件，磁盘缺失仅删记录 |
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
