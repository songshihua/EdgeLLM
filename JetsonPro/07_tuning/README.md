# 07　推理参数优化 · 让每次改动都有对照

假设一个交班窗口同时出现短报修、长交接记录。第一目标是质量不退化，第二目标是满足服务时限，再比较内存、能耗和吞吐。把每个旋钮和它可能影响的资源连起来。

## 1　先算一遍内存

在 b6500 启动日志中搜索 n_layer、n_head_kv、n_embd_head_k、n_embd_head_v、n_ctx_slot 以及 KV buffer。当前 0.5B 的本机日志给出 24 层、2 个 KV 头、K/V 头维度均为 64。

~~~text
每 token 的 KV 字节 ≈ 层数 × KV 头数 × (K 维度 + V 维度) × 元素字节数
f16 = 24 × 2 × (64 + 64) × 2 = 12288 字节
2048 token 总容量 ≈ 24 MiB，4096 ≈ 48 MiB
~~~

本机单槽确实报告 24 MiB。注意用 KV 头数，不能代入 query 头数。GQA 共享了部分键值。若 K、V 精度不同，分项计算。量化缓存还有尺度和块填充开销。即使把 24 MiB 近似减半也只节约约 12 MiB，当前短上下文场景不一定值得承担兼容和精度风险。更大模型、长上下文和多槽要重新代数。

Jetson 的权重、KV、计算缓冲、桌面、页缓存都占共享内存。启动前、预热后、长请求峰值分别看 `free -m` 和 tegrastats。若 SWAP 持续上升，先缩小并发和上下文，重测后才分析线程数。禁止拿文件压缩比等同于可增加的并发倍数。

## 2　先把瓶颈分段

~~~bash
cd ~/QwenEdge
python3 lab.py bench q4 --layers 0,99 --prompt 512 --tokens 64 --repeat 5
python3 lab.py report
~~~

关闭服务再做上面实验。PP 代表处理输入，TG 代表逐步生成。若只有长输入 TTFT 恶化，先看 PP、实际输入 token 和排队。若 TTFT 相近但结束慢，查输出 token、TG、热状态。若单请求很快、并发后尾部很慢，先查槽位和调度。HTTP 到首段的时间还包括排队，不能直接由 PP 倒数推算。

## 3　自动扫描六组配置

终端 A 用 `nvpmodel -q` 记录当前功耗模式。以下采样手动 Ctrl+C 结束，文件放在实验子目录外。

~~~bash
cd ~/JetsonPro
mkdir -p runs
tegrastats --interval 1000 | tee runs/grid01-power.log
~~~

终端 B 先停其他模型和业务请求。自动脚本顺序启动各候选，绑定临时回环端口，先预热，跑质量和压力，结束时释放自己启动的进程。先做 10 次联调，再为短名单配置复验。

~~~bash
cd ~/JetsonPro
python3 07_tuning/sweep.py runs/grid01 --grid --models q4 --count 10 --rate 1
python3 07_tuning/summary.py runs/grid01 | tee runs/grid01.csv
grep -Ei 'offload|n_ctx_slot|buffer size|flash_attn' runs/grid01/*/server.log
~~~

|组|t / ub / 槽 / FA / KV|与谁比|预期与可能反例|
|---|---|---|---|
|A|4 / 128 / 1 / 关 / f16|基准|单用户、总上下文 2048|
|B|2 / 128 / 1 / 关 / f16|A|减少 CPU 竞争，也可能拖慢 CPU 参与部分|
|C|4 / 256 / 1 / 关 / f16|A|微批扩大可能改善长 PP，也会增加临时缓冲|
|D|4 / 128 / 2 / 关 / f16|A|每槽保持 2048，总量 4096。并发改善须同时计入内存代价|
|E|4 / 128 / 1 / 开 / f16|A|先单测 Flash Attention，核实实际启用|
|F|4 / 128 / 1 / 开 / q8_0|E|隔离 KV 类型变化；如果后端拒绝，记录不支持|

`-b 512` 限制逻辑批次，`-ub` 控制物理微批。它们与客户端连接数和服务器槽数是三件事。F 不能直接对 A 归因。若 E/F 启动失败，脚本会中止，保留已完成结果。查 server.log 的构建选项、KV 约束与 GPU 支持，不强行回退后仍沿用原标签。

## 4　把运行时参数与生成参数分开

应用的短分类设置为贪心、最多 12 个新 token。新建对照副本，依次只把上限改为 1、4、12，检查 finish_reason、非法格式、准确率和总延迟。短上限可能恰好在词末截断，输出字符串看起来完整仍不可靠。实验时把提示和 grammar 固定。temperature 为 0 时不要试图通过 top-p 扫描证明改善。若业务需要生成交接摘要，另建事实覆盖率和错误实体指标，测试多个 seed，不与单词分类成绩混用。

**复验步骤**　给短名单两个候选先后运行 A/B，再反向 B/A，至少三轮，保持输入、到达率和启动前热状态一致。单轮 100–300 请求，候选另做持续负载。利用[08 的单独压测](../08_serving/README.md)测一组，不必每轮都跑全网格。长输入出现比例为 20%，100 条中只有 20 条长输入，切片 P99 很容易等于最大值。

## 5　决策与能耗

summary.py 只做初筛。少于 100 次、达标率低于 95%、Macro-F1 低于 0.85、有错误放行或格式无效都显示 hold。missing 表示缺少一类数据。还需要复核逐题退化、应用策略、内存余量和业务吞吐。不要在没有合格候选时强行挑第一名。

用单独、与测量窗口对齐的 tegrastats 日志。若板上有 VDD_IN，斜杠前当前值以 mW 计。整板焦耳近似为 Σ(当前毫瓦 × 采样秒数)/1000。除以达标请求数得到 J/达标请求，零达标时无此指标。只报告输入电源总轨一次，不重复叠加子轨。30 秒、平均 8 W、达标 20 个的算例为 12 J/个。不要拿含编译、启动和空闲的整份 grid 日志直接除以某个候选的请求量。记录采样丢失、温度和频率变化。

**交作业**　挑一组速度更好但不应发布的配置，指出被哪条证据否决。若全部失败，提出一项缩短输入或降低到达率的可证伪改动。参考 [NVIDIA r36.4.3 采样字段](https://docs.nvidia.com/jetson/archives/r36.4.3/DeveloperGuide/AT/JetsonLinuxDevelopmentTools/TegrastatsUtility.html) 和 [llama-bench](https://github.com/ggml-org/llama.cpp/tree/b6500/tools/llama-bench)。
