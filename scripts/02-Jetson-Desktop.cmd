@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "board="
for /f "tokens=1,2" %%A in ('ssh.exe -G Jetson-Orin-Nano') do if /i "%%A"=="hostname" set "board=%%B"
if not defined board goto missing
if /i "%board%"=="Jetson-Orin-Nano" goto missing
echo 使用 SSH 配置中的地址 %board% 打开 Windows 远程桌面。请确认开发板已启用 RDP。
mstsc.exe /v:%board%:3389 /f
exit /b
:missing
echo 未读到 Jetson-Orin-Nano 的 HostName。请检查用户目录下的 .ssh\config。
pause
exit /b 1
