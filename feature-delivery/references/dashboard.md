# 本地看板操作

需要 Python 3.9+ 和 Git，运行脚本无第三方依赖。以下命令在 Skill 根目录执行。将示例仓库路径、任务名和标题替换为实际值。默认把任务保存在仓库外，若用户指定了其他位置则遵从。每个任务使用新目录，避免覆盖同名任务。

## 初始化一次

```sh
REPO="/absolute/path/to/repo"
TASK="$HOME/.feature-delivery/tasks/$(basename "$REPO")/cost-report"
python3 -B scripts/task.py init "$TASK" --repo "$REPO" --title "模型成本统计"
```

脚本记录当前分支和 HEAD。已有功能提交时用 --base 指定经核对的起始提交。基线不会排除初始化前已有的未提交改动。用 Git 状态核对并记录原有差异。脚本不切分支，不改目标仓库。无初始提交或分离 HEAD 时先说明限制。

## 按实际任务改写配置

- dashboard.json 中的 repo 是绝对路径。project、title 用作标题。branch、base 用于核对分支和比较版本。paths 是 Git pathspec 数组，默认扫描全仓库，可用 ["src","tests",":(exclude)src/generated/**"] 限定范围。排除与任务无关的敏感路径。
- modules 按数组顺序匹配仓库相对路径，首个命中者决定标签。id 唯一，other 为保留值。name 是短名，role 是用户能看懂的职责，match 是路径正则。flows 按依赖顺序排列模块 ID，可重复引用同一模块。未进入任何流程的模块自动列在下方。
- stages 按实施顺序配置，使用稳定的英文小写 id，首字符为字母，其余可含数字、下划线和短横线。name 为阶段名，accept 为可实测的验收条件，parts 将任务分组名映射到路径正则。匹配任意一条即归属本阶段，允许跨阶段。未命中任何阶段的文件在“其他文件”中。使用简单、兼容 Python 和 JavaScript 的正则，JSON 中反斜线需转义。先用实际样例路径核验。
- plan.md 的任务行必须顶格，格式如 `- [ ] core.1 接入接口`，完成后改为 `- [x] core.1 接入接口`。编号前缀对应阶段 id，编号全局唯一。每阶段至少一项。依赖、文件、测试结果等用普通 Markdown 写在相应任务附近。进度由这些勾选项统计。
- progress.json 和 file-notes.json 由主 Agent 按下述命令串行维护。不要保留示例任务。文件说明按仓库相对路径存储，每项为两句中文，分别说明职责和这次改动。根据实际差异重新核实，避免记录令牌或业务数据。

## 校验和启动

```sh
python3 -B scripts/task.py check "$TASK"
python3 -B scripts/dashboard.py "$TASK" --quiet
```

在可持续运行的终端启动。向用户提供输出的本机链接，省略 --quiet 可直接打开浏览器。默认端口由任务路径、仓库、分支和基线确定。已在运行时优先复用该任务的链接，端口冲突时用 --port 指定空闲端口并在计划中记录。不要停止其他服务。停止本任务可在对应终端按 Ctrl+C。

浏览器每 3 秒读取本地 Git、计划、状态和说明。核对 /state 没有 error、标题分支正确、阶段数与计划一致，并验证文件归类。切换分支时暂停追踪。dashboard.json 修改后重启本任务并刷新页面。验收记录按浏览器、端口、任务和阶段配置隔离，调整阶段定义或使用其他端口后原勾选不会自动沿用。内容发生变化时，曾验收过的对应阶段提示复核。未匹配阶段的文件需单独检查。

## 执行和更新

```sh
python3 -B scripts/task.py status "$TASK" core 开发中 "core.1 对齐请求和返回字段"
python3 -B scripts/task.py note "$TASK" src/pricing.py "管理各模型的单价" "将输入和输出费用分开计算"
python3 -B scripts/task.py status "$TASK" core 测试中 "验证输入和输出分别计费"
python3 -B scripts/task.py status "$TASK" core 待验收 "测试已通过，请核对账单样例"
```

这些是命令示例，按真实结果逐项执行。还可用“阻塞”和“未开始”。“待验收”要求本阶段所有计划项已勾选。“已复核”由用户在网页勾选。看板只展示状态，没有自动执行测试、生成说明或代替用户审批的能力。
