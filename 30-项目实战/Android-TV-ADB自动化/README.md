# Python + ADB 自动化结业项目

> 状态：设计中（当前只有项目方案，尚无可运行代码）
>
> 相关入口：[Android TV 测试开发路线](../../20-学习路线/Android-TV测试开发/) · [ADB 技术文档](../../10-技术知识/08-Android与设备/ADB/) · [pytest](../../10-技术知识/06-测试与质量工程/pytest/)

## 项目目标

实现 `android_tv_adb_smoke`：连接指定 TV，执行基础冒烟，输出结果，并在失败时自动归档日志和截图。

## 推荐功能

- 检查设备是否在线、是否唯一，禁止默认误选设备。
- 执行 Shell 命令并返回退出码、标准输出、标准错误和耗时。
- 支持安装/卸载 APK、启动/停止应用、按键和截图。
- 自动获取设备信息、前台 Activity、logcat、dmesg、df 和 mount。
- 每条命令有超时；只对可恢复的连接类错误有限重试。
- 使用 pytest 编写测试，用 fixture 做测试前检查和失败证据归档。

## 建议结构

```text
android_tv_adb_smoke/
├── config/
│   └── test.yaml
├── src/
│   ├── adb_client.py
│   ├── device.py
│   ├── tv_remote.py
│   └── evidence.py
├── tests/
│   ├── test_device_online.py
│   ├── test_app_launch.py
│   ├── test_remote_navigation.py
│   ├── test_storage_space.py
│   └── test_reboot_integrity.py
├── evidence/
├── requirements.txt
└── README.md
```

## 第一阶段：最小封装

实现以下接口：

```python
adb(args: list[str], serial: str, timeout: float = 15) -> CommandResult
adb_shell(command: list[str], serial: str, timeout: float = 15) -> CommandResult
wait_for_device(serial: str, timeout: float = 60) -> None
screenshot(serial: str, output_path: str) -> None
```

不要将整条 Shell 命令直接拼接成字符串传给本机 Shell；优先传参数列表，以减少转义错误和命令注入风险。

## 第二阶段：测试用例

1. 设备在线且能读取 Build Fingerprint。
2. 启动目标应用后，前台包名符合预期。
3. 发送方向键和确认键，设备持续在线且应用未崩溃。
4. `userdata` 可用空间高于配置阈值。
5. 日志中没有本轮新增的 FATAL EXCEPTION 或致命 eMMC 错误。

## 第三阶段：失败证据

每次执行生成唯一运行目录；失败时至少保存：

- 测试步骤和时间线。
- 设备信息、前台 Activity、进程信息。
- 本轮 logcat、dmesg、df、mount。
- 当前截图。
- 每条 ADB 命令的返回码、耗时和错误输出。

## 验收标准

- 运行方式明确，例如 `pytest -v --serial SERIAL`。
- 无设备、多设备、offline、超时、应用不存在时均有清晰错误。
- 测试失败不会掩盖原始 ADB 错误。
- 自动化默认不执行清数据、恢复出厂、原始块设备写入等危险操作。
- 新同事只看 README 即可完成安装、配置、运行和查看报告。
