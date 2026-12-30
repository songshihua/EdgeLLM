# 实测复盘　合法输出掩盖了什么

实测环境为 Windows x86-64 CPU，llama.cpp b6500 a7a98e0f，官方 Qwen2.5-0.5B-Instruct GGUF。线程 4、上下文 2048、单槽、batch 512、ubatch 128、KV f16、GPU 卸载 0。每批目录保留启动参数、版本、权重摘要及逐样本结果。为方便分享，`build.json` 中的本地路径统一用 `<EDGE_BIN>` 和 `<EDGE_MODELS>` 代替，端口是临时端口。以下数据不能推算板端时延。

|提示协议|Q4 正确|Q8 正确|Q4 / Q8 非法输出|Q4 / Q8 应转人工却给班组|
|---|---:|---:|---:|---:|
|系统说明与英文代号|[10/40](english/q4/quality.json)|[13/40](english/q8/quality.json)|0 / 0|14 / 11|
|单条中文说明与中文标签|[21/40](chinese/q4/quality.json)|[24/40](chinese/q8/quality.json)|0 / 0|12 / 10|

第一版有明显机械班偏好。第二版同时改变了标签、措辞和消息角色，**不能把提升全归因于中文**。英文结果为历史快照，当前 router.py 对应第二版。若要定位原因，用相同消息角色先换标签，再固定标签换角色，每个组合保存自己的提示文本与语法。Q8 第二版常规题 11/12，否定题 2/8，指令干扰 1/4。现场如果经常说“已经排除……”，应单列这种样本。

|16 条系统回放|可用正确建议|错误建议|额外转人工|教学损失|
|---|---:|---:|---:|---:|
|直接查手册|6|8|0|80|
|[Q4 一致性检查](policy/q4/policy.json)|5|3|1|31|
|[Q8 一致性检查](policy/q8/policy.json)|5|4|1|41|
|全转人工，按金标计数|0|0|6|6|

看 T13。CAM-11 的 E11 指向视觉，描述同时提到卡滞和图像问题。Q4 预测机械，冲突使策略转人工；Q8 预测视觉，恰与手册一致，反而遗漏多故障。T10、T12、T15 在两种模型下都给错建议，T04 都多转一次人工。应用最后有审批，因此这几条是**建议风险**。课堂决定为保留人工、暂停自动分派。

[Q4 延迟](chinese/q4/latency.json)和 [Q8 延迟](chinese/q8/latency.json)各 5 次，均有 4 次满足课堂目标。最后一条是长输入，样本过少，P95 等于最大值。只用于验证计时流程。

## 复测当前中文协议

在 Windows 上准备可信的 llama.cpp b6500 CPU 构建，将下方示例路径替换为包含 `llama-server.exe` 和所需 DLL 的目录。按 [QwenEdge 说明](../../QwenEdge/README.md)准备 Q4、Q8 权重。以下命令从仓库根目录执行，每次复测使用新的输出目录。

~~~powershell
Set-Location JetsonPro
$env:EDGE_BIN=(Resolve-Path -LiteralPath (Read-Host '请输入 llama-server.exe 所在目录') -ErrorAction Stop).Path
$env:EDGE_BACKEND='cpu'
python ../QwenEdge/lab.py verify q4 q8
python 07_tuning/sweep.py runs/recheck --models q4 q8 --count 5 --policy
python 07_tuning/summary.py runs/recheck
~~~

只想查看现成结果时，在 `JetsonPro` 下执行 `python 07_tuning/summary.py examples/chinese`，无需安装 llama.cpp。速度受其他负载、线程调度与热状态影响。复现质量变化先核对 examples/chinese 下 build.json 和 quality.json 的哈希。`contract` 和 `dataset` 分别按路由源码和语料的原始字节计算，编辑器调整换行符也会改变摘要。中文样例使用 CRLF 的 `router.py` 和 LF 的 `cases.tsv`。
