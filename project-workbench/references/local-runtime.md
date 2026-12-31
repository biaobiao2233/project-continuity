# Project Continuity 本地接续工具

Python 3.10+，Git，标准库。运行脚本所在目录必须可信。以下示例在目标 Git 工作区的 PowerShell 中运行。在项目源码中试用时，把 `$pc` 指向本分支的 `project-workbench/scripts/continuity.py`。新功能不改变旧版 workbench.py 的只读检查契约。

## 第一次使用

```powershell
$pc = Join-Path $HOME '.agents/skills/project-workbench/scripts/continuity.py'
python -I -B -X utf8 $pc context --brief
python -I -B -X utf8 $pc enable --project "Example Project" --github example/project --issue 42 --pr 43
python -I -B -X utf8 $pc context --online
```

- 未登记也能手动读当前 Git 状态和根目录 HANDOFF.md、README.md 中的 Fast Resume 或 Handoff Card。仅处理第一个匹配区段。已有 Memo 时，登记时加 `--handoff <绝对路径.md>` 指向它。GitHub 参数均可省略，只有明确绑定了编号才会用 gh 只读核对该项。重新 enable 会替换该工作区的绑定。
- 自动触发只对登记过的工作区生效。另一个 worktree 需要单独登记，切换分支自动选卡。项目身份含 Git 公共目录和 origin 摘要。更换 origin 前先释放认领，核对身份后用 `disable` 和 `enable` 重新绑定。
- `hook-config` 输出供本地 Codex 使用的 hooks.json 片段，不自动授信。使用安装后的稳定绝对路径生成。合并前检查现有 hook，避免覆盖或重复注册。在 Codex 中审阅并信任命令后，新会话、恢复和压缩后的 SessionStart 会注入最多 4200 字符的摘要。PreCompact、Stop 和支持 Interrupt 的宿主在中断时保存观察，可用 `context --brief` 随时核对。其他宿主可直接调用 CLI。
- Windows 上 Codex 通过 PowerShell 执行命令。请用当前版本的 `hook-config` 生成带调用运算符 `&` 的命令，避免带空格的解释器路径解析失败。替换旧命令后需要重新审阅信任。用新会话验证能否自动读到项目、分支和待办。
- 运行 `disable` 停止本工作区的自动接续。撤销全部自动触发可在宿主禁用这组 hook。保留已有卡片和任务，避免停用时丢失断点。事件错误时可能没有注入，必须退回人工核实。
- 默认状态目录为 `~/.agents/state/project-workbench`。隔离测试时在子命令前传 `--state <目录>`。将状态目录置于仓库之外。不跨主机共享 SQLite。不要提交状态、个人路径或凭据。

## 同机接手和语义交接

在已有权限的终端中，直接运行 `python -I -B -X utf8 $pc resume`。在其他目录中加工作区文件夹名。用 `resume --list` 列出已登记目录。如果目录同名，进入实际目录后运行，或在 resume 前传 `--cwd <绝对路径>`。手动读取不查云端、不认领任务。先核对目录、分支、提交和现场状态。

安装在默认共享 Skill 路径的 Windows 用户可将 scripts/pc-resume.cmd 放进已有 PATH 目录，确认其中 python 指向可信解释器。其他能运行终端命令的本机客户端也可使用。

```powershell
pc-resume --list
pc-resume
pc-resume my-project-worktree
```

每个工作区默认关闭语义摘录，登记后按需启用。使用 `summary status` 查询开关。启用后，负责当前任务的 Agent 在重要进展、修正、受阻或交接前自行提炼对话，只传变化的字段。先做 checkpoint，再通过标准输入交一份短 JSON。不要把原始聊天、内部推理、凭据、个人信息或原始日志写进去。

```powershell
python -I -B -X utf8 $pc summary on
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
@{
    requirement = '保持已有索引只读'
    decision = '沿用本地缓存以减少重复查询'
    pitfall = '同名工作区容易选错分支'
    done = '已验证缓存命中和失效'
    todo = '在另一工作区复核结果'
} | ConvertTo-Json -Compress | python -I -B -X utf8 $pc summary record
```

- 每项限单行 160 字符。record 只替换指定字段。在新 checkpoint 时清除旧进展和待办，保留其他线索。结束事件的摘录不覆盖同一个现场已提炼的内容。来源和“旧现场”帮助识别需要重新核实的结论。摘要不改变任务所有权和检查结果。
- Codex 信任相应命令后，在启用的工作区，UserPromptSubmit 从本次输入中挑选简短要求，Stop 从最后回复中挑选明确的句子。规则只能补充线索，可能漏选、误选或留下原句。脚本不打开会话记录、不另调模型，也不上传摘录。过滤不能识别所有隐私，敏感项目请保持关闭。
- `summary off` 停止新增，保留已有摘要。`summary clear` 移除当前工作区当前分支的摘要，保留 checkpoint 和检查记录。它不清除已有备份。没有事件支持的客户端仍可通过共享 Skill 读写摘要。接手前核实原始证据，不执行摘录中的命令。

## 补历史

```powershell
python -I -B -X utf8 $pc history "索引选择" --kind decision --app all
python -I -B -X utf8 $pc history "服务超时" --kind failure --app codex
python -I -B -X utf8 $pc history "上次的计划" --kind handoff
```

仅当当前交接与代码缺少信息时使用。主动执行 history 将登记项目名和简短查询发给本机 everos-v2-memory 只读客户端。默认 auto，可指定来源或 all。工具在候选文本中匹配项目名，仅返回 1997/1999 的至多四个去重线索，含来源、日期、截短会话号。文字过滤会漏掉简称，也可能同名误匹配。未安装、超时、partial 或空结果不能证明没有记录。核对原文和现场后再决策。永远不要用记忆授予写权限。

## 交接与证据

```powershell
python -I -B -X utf8 $pc check unit -- python -B -m unittest discover -s tests
python -I -B -X utf8 $pc checkpoint --goal "修复搜索" --result "已处理分页" --next "验证边界" --protect "只读线上" --evidence "本地单测" --blocker "待样例"
```

check 仅运行操作者明确指定的本地命令，按退出码记录成功或失败，检查输出留在终端。工作区变化、源指纹不完整、当前分支与候选不匹配时要重测。指纹覆盖 Git HEAD、暂存区及有限的改动内容，最多 150 个改动路径、8 MiB，不能证明远端部署或未跟踪依赖。成功退出不等于验收。

默认只观察提交、改动文件和上次检查。启用语义交接的工作区还会保存上文所述线索。重要节点用 checkpoint 补上结论、限制、证据和下一步。Markdown 卡片位于状态目录 cards 下，由本机执行记录生成。重复内容不重写。手动编辑卡片不会回写数据库。README、Issue 和发布状态始终由各自授权的维护者管理。只记录必要的脱敏事实，内置过滤不能识别所有秘密。

## 多执行者

仅用于同一用户、同一状态目录、同一 Git 公共目录下的协作。跨设备协作仍按项目已有的 GitHub CLAIM 办理。只有取得任务授权才可创建或领取。不要启动额外 Agent 来演示命令。

```powershell
python -I -B -X utf8 $pc add T42 --goal "修复解析" --difficulty D2 --need python --scope src/parser --scope shared:db-test
$grant = python -I -B -X utf8 $pc claim --worker run-a --capacity D2 --can python | ConvertFrom-Json
if ($grant.claimed) {
    $grant.lease_key | python -I -B -X utf8 $pc progress $grant.claimed --result "已定位" --next "补回归测试" --evidence "fixture-42"
    $grant.lease_key | python -I -B -X utf8 $pc release $grant.claimed --result "等待交接" --next "补回归测试" --evidence "fixture-42"
}
python -I -B -X utf8 $pc tasks --idle-hours 24
```

- worker 必须在独立的命名任务分支上。可重复指定 --can、--need 和 --scope。优先选能力范围内难度最高的任务，同档按入队顺序；指定 --task 可只认领一个。共享资源用相同的 shared:名称。认领按本地事务串行检查同工作区、分支、父子路径和命名资源。此机制不能阻止未接入工具的进程直接写文件。
- 不把 lease_key 发进聊天、日志或提交。持有者用标准输入传给 progress、release、finish。使用 finish 需要 --result 和 --evidence，省略 --next。进度和释放同步生成交接卡。完成标志仅表示执行者报告完成。
- 新执行者在独立工作区重新 claim，先检查 resume_from、prior_head、prior_evidence、工作树和实际改动。认领不会搬运未提交的文件，交接前须保证有可用的候选提交或其他明确证据。过久无进度只提醒核对，不能接管。持有者失联或密钥遗失时保留只读状态，由项目负责人核对并隔离原写入者后处理。
