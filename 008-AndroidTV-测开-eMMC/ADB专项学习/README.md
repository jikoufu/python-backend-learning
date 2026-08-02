# Android TV 测试开发：ADB 专项学习

ADB（Android Debug Bridge）是 Android TV 测试开发的基本工具。本专项建议用 6 周完成，每周 8～12 小时，目标不是背命令，而是形成“操作设备、构造场景、采集证据、自动化执行”的完整能力。

## 学习目录

1. [01-六周学习计划.md](01-六周学习计划.md)：每周学习主题、练习和验收标准。
2. [02-ADB命令速查.md](02-ADB命令速查.md)：按真实测试任务分类的常用命令。
3. [03-实战实验清单.md](03-实战实验清单.md)：20 个由浅入深的上机实验。
4. [04-日志与问题定位.md](04-日志与问题定位.md)：logcat、bugreport、dmesg 的使用方法。
5. [05-Python自动化项目.md](05-Python自动化项目.md)：用 Python 封装 ADB 并完成 TV 冒烟测试。

## 学完后的能力标准

- 熟练连接 USB/网络设备，正确处理多设备和离线状态。
- 安装、启动、停止、清理和卸载应用，并能判断命令结果。
- 操作 Android TV 遥控器按键、焦点、截图、录屏、待机和重启。
- 使用 logcat、bugreport、dmesg、dumpsys 建立问题证据链。
- 使用 Python 安全地执行 ADB 命令，处理超时、返回码、重试和日志归档。
- 独立完成一套 Android TV ADB 自动化冒烟测试。

## 建议环境

- 一台 Android TV 测试设备或开发板。
- Windows/Linux/macOS 电脑均可，安装最新 Android SDK Platform Tools。
- 一根稳定的数据线；网络调试时保证电脑和 TV 位于可信测试网络。
- Python 3.10+、pytest；后期可选用 Allure。

> 只在自有或已授权的测试设备上开启调试。不要在生产设备上执行清数据、恢复出厂、刷机、写块设备等命令。
