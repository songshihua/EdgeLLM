# 05–09　Jetson 端侧推理与企业应用进阶

接续 04 的 HTTP 流式推理。先读[企业需求调研](../JetsonPro/业务调研.md)和[八周学习路线](../JetsonPro/README.md)。仓库中提供的两份 Qwen 权重的[实测对比与失败案例](../JetsonPro/examples/README.md)可以直接复盘。

|章节|从这里开始|
|---|---|
|05|[模型量化与领域校准](../JetsonPro/05_quant/README.md)|
|06|[模型质量评估与回归](../JetsonPro/06_quality/README.md)|
|07|[推理参数、显存和功耗优化](../JetsonPro/07_tuning/README.md)|
|08|[推理服务容量与尾延迟](../JetsonPro/08_serving/README.md)|
|09|[企业项目 · 车间异常分诊与工单值班台](../JetsonPro/09_fielddesk/README.md)|

在本机 PowerShell 中可先启动演示。

~~~powershell
cd JetsonPro
python 09_fielddesk/start.py
~~~

打开[本地值班台](http://127.0.0.1:9181)并输入本次复核令牌。演示用虚构手册与模拟中心。切换到 Jetson 真实模型见[项目第 2 节](../JetsonPro/09_fielddesk/README.md)。最后按[交付验收清单](../JetsonPro/交付验收.md)复盘。
