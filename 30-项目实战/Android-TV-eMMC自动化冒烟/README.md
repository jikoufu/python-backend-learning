# 结业项目：Android TV eMMC 自动化冒烟

> 状态：设计中（当前只有项目方案，尚无可运行代码）
>
> 相关入口：[Android TV 测试开发路线](../../20-学习路线/Android-TV测试开发/) · [eMMC 知识地图](../../10-技术知识/08-Android与设备/存储/eMMC/) · [ADB 技术文档](../../10-技术知识/08-Android与设备/ADB/)

## 项目目标

编写一个 Python + pytest 工具，对连接的 Android TV 进行非破坏性存储健康冒烟检查，并在失败时自动保存定位证据。

## 推荐结构

```text
android_tv_emmc_check/
├── config/                 # 设备序列号、阈值、测试目录
├── src/
│   ├── adb_client.py        # ADB 命令封装
│   ├── collectors.py        # getprop/df/mount/dmesg 采集
│   ├── storage_checks.py    # 容量、节点、日志规则检查
│   └── evidence.py          # 原始日志归档
├── tests/
│   ├── test_device_info.py
│   ├── test_storage_space.py
│   ├── test_emmc_kernel_log.py
│   └── test_reboot_integrity.py
└── reports/
```

## 最小用例集

1. 设备在线且系统版本可读取。
2. `userdata` 可用空间高于配置阈值。
3. 分区映射存在且关键挂载点符合预期。
4. 最近内核日志中没有新增的 eMMC / 文件系统致命错误关键字。
5. 测试目录中的文件写入、读取和哈希校验一致。
6. 正常重启后测试文件仍可读取且哈希一致。

## 工程要求

- 所有命令设置超时；测试失败不应阻塞后续证据采集。
- 不要把序列号、账号、Wi-Fi 密码写入仓库。
- 原始日志按「时间戳/设备序列号/测试名」归档。
- 区分 `skip`（权限/设备不支持）与 `fail`（功能不符合预期）。
- 默认只读或操作专用测试目录；破坏性压测必须用显式开关隔离。

## 加分项

- 解析 EXT_CSD 寿命字段，并把原始值和解释一起写入报告。
- 将报告输出为 HTML 或 Allure。
- 支持多台设备并行执行。
- 在 CI 中定时运行并保留失败日志。
