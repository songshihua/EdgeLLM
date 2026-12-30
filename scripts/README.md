# Windows 辅助工具

使用 Python 3.10+ 和 Windows OpenSSH。在用户目录的 `.ssh/config` 中填写开发板的实际地址和用户名。例如

```sshconfig
Host Jetson-Orin-Nano
    HostName jetson.local
    User jetson
```

先运行 `ssh Jetson-Orin-Nano` 核实设备指纹。USB 网络默认地址为 `192.168.55.1`，按需设置 PowerShell 变量 `$env:JETSON_USB_HOST` 并用 `ssh -o HostName=192.168.55.1 Jetson-Orin-Nano` 单独核实该地址的指纹。

- `01-Jetson-WiFi.cmd` 会列出网卡。输入当前无线网卡名，再输入显示的 SSID 确认后，脚本用 sudo 将该连接设为开机自动连接，优先级 999。需使用已保存密码、对所有用户可用的连接。
- `02-Jetson-Desktop.cmd` 打开 Windows 远程桌面，要求板端已启用 RDP。

## 可选的 USB 课堂脚本

也可以按 [QwenEdge 手册](../QwenEdge/README.md) 直接在板上操作。以下命令从仓库根目录运行。脚本假定板端项目位于 `~/QwenEdge`，本地日志和压缩包放在忽略的 `work/`。如果板端已有项目，跳过上传，先确认代码版本和 Q4 权重。

```powershell
python QwenEdge/lab.py fetch q4
python scripts/lessons/upload01.py --usb
curl.exe -fL https://github.com/ggml-org/llama.cpp/archive/refs/tags/b6500.tar.gz -o work/b6500-source.tar.gz
python scripts/lessons/lesson02.py
python scripts/lessons/lesson03_download.py
python scripts/lessons/lesson03_board.py
python scripts/lessons/lesson04.py
python scripts/lessons/lesson04_http.py
```

编译脚本先核对源码包 SHA-256。若上游压缩包发生变化，请改用板端 `bash 02_build/build.sh cuda`。两个对话示例均输入 `/exit` 退出。
