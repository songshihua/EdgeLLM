# Jetson 端侧推理进阶课 · 从模型候选到车间工单

接续 [04 进阶](../docs/04进阶-HTTP流式输出与TTFT.md) 和 [QwenEdge 基础实验](../QwenEdge/README.md)。假设你已能在板上启动 b6500、读懂 TTFT 和调用聊天接口。现在换个岗位。你负责给一个弱联网工厂交付一台 8 GB 边缘节点，白班验收速度，夜班验收断网恢复，维修主管只关心漏处理、误分派和可追溯性。学完要能拿出证据回答一个问题：**同一块板，为什么选择这个模型、这组参数和这条人工复核规则？**

## 先走一遍成品

在仓库根目录打开 PowerShell，使用 Python 3.10 或更高版本。演示模式只用标准库，无需模型。数据保存在 `09_fielddesk/var/`，默认不提交。

~~~powershell
Set-Location JetsonPro
python -m unittest discover -s 09_fielddesk -v
python 09_fielddesk/start.py
~~~

浏览器打开 [本机值班台](http://127.0.0.1:9181)，粘贴控制台的复核令牌。登记默认事件，等待手册出现，选择视觉班并写明依据。收到回执后填写完工记录。再用相同的 E11、不同的 BELT-02 观察引用变化。按 Ctrl+C 结束。下一步读[调研与需求](业务调研.md)和[真实对照实验](examples/README.md)。

## 学习路线

每个实验均包括操作、解释、失败定位和验收。建议 8 周，每周 6–8 小时。时间短可以先做各章第一组实验。

|周次|路径|交付物与验收问题|
|---|---|---|
|1|[05 模型量化](05_quant/README.md)|GGUF 张量账单和同源候选。为什么 Q4 只省约 27%？|
|2|[06 模型质量评估](06_quality/README.md)|分组 F1、成对退化清单和系统代价。格式全对仍会派错几单？|
|3|[07 推理参数优化](07_tuning/README.md)|内存预算、六组可重放实验和候选淘汰理由。|
|4|[08 推理服务优化](08_serving/README.md)|到达率、拒绝率和达标吞吐曲线。为什么平均速度看不出拥塞？|
|5–6|[09 企业端侧项目](09_fielddesk/README.md)|采集、取证、模型、人工复核、派单回执、交班六段流程。|
|7|[故障演练与运维](09_fielddesk/运维与演练.md)|重试耗尽、并发冲突、重启、恢复与回滚记录。|
|8|[验收表](交付验收.md)|演示和答辩，允许给出暂缓发布的结论。|

## 在 Jetson 上复现

Windows 与板端都让 `JetsonPro` 和既有 `QwenEdge` 成为同级目录。先按 [QwenEdge 说明](../QwenEdge/README.md)准备板端构建和权重。在仓库根目录新开 PowerShell，将 `Jetson-Orin-Nano` 换成已配置的 SSH 别名。打包时会跳过运行目录、数据库和模型，上传前请核对压缩包中没有私人数据。已有同名目录时，先改用新目录名，下文同步调整。请勿对正在运行的服务覆盖上传。

~~~powershell
Set-Location JetsonPro
python package_course.py
if ($LASTEXITCODE -ne 0) { throw '请先检查打包错误，避免上传旧版本' }
python -m zipfile -l JetsonPro-course.zip
scp JetsonPro-course.zip Jetson-Orin-Nano:~/
ssh Jetson-Orin-Nano
~~~

以下在 Jetson 的 Linux 终端执行。已存在目录时 mkdir 会失败，避免覆盖旧项目。若使用旧的 USB SSH 配置，可为 scp 和 ssh 同时增加 `-o HostName=192.168.55.1`。

~~~bash
cd ~
mkdir JetsonPro && python3 -m zipfile -e JetsonPro-course.zip JetsonPro
cd ~/QwenEdge
python3 --version
python3 lab.py verify q4
test -x vendor/build-cuda/bin/llama-server && echo ready
cd ~/JetsonPro
python3 -m unittest discover -s 09_fielddesk -v
python3 07_tuning/sweep.py runs/first --models q4 --policy --count 5
~~~

最后一条会自己启动、测量、停止模型，先停原服务。`runs/first` 必须是新目录。单独调用评测或压测脚本时则需自己先启动模型。板端如缺 Q8，在 QwenEdge 执行 `python3 lab.py fetch q8`。其他模型按需下载，先 `df -h .`。项目没有修改板端电源配置或远程安装服务。

**版本边界**　参照[旧设备档案](../docs/01-Jetson环境实测.md)的 L4T 36.4.3、Python 3.10 和 CUDA 12.6，当前设备状态以重新采样为准。只读入可信权重。这里的工单和手册全部虚构，接口绑定回环地址。示例只给信息分类建议，无设备控制接口。
