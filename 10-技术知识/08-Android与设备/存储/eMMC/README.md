# eMMC 专项知识地图

## 必须掌握

| 主题 | 需要理解 | 测试关注点 |
| --- | --- | --- |
| eMMC 架构 | NAND Flash、控制器、固件、主机控制器 | 容量、型号、固件、链路错误 |
| 硬件分区 | User Data Area、Boot0、Boot1、RPMB | 启动、权限、不可随意写入 |
| EXT_CSD | 扩展寄存器、设备特性、寿命字段 | 版本、寿命、预估寿命、特性开关 |
| Linux 块设备 | `/dev/mmcblk*`、分区节点、sysfs | 节点映射、容量、I/O 错误 |
| Android 分区 | boot、system、vendor、userdata 等 | OTA、挂载、空间、数据完整性 |
| 性能与寿命 | 顺序/随机 I/O、写放大、磨损均衡、TRIM | 基线、长期退化、稳定性 |
| 可靠性 | 超时、CRC、I/O error、只读降级、文件系统损坏 | 日志、复现、恢复能力 |

## 推荐命令（以设备权限和平台实现为准）

```sh
adb shell getprop                                           # 查看设备的全部 Android 系统属性
adb shell df -h                                             # 以易读单位查看各文件系统容量和剩余空间
adb shell mount                                             # 查看设备当前文件系统的挂载情况
adb shell cat /proc/partitions                              # 查看内核识别到的块设备及分区大小
adb shell dmesg | grep -iE "mmc|ext4|f2fs|I/O error"       # 从内核日志中过滤 eMMC 和文件系统错误
adb shell ls -l /dev/block/by-name                          # 查看分区名称到实际块设备节点的映射
adb shell cat /sys/block/mmcblk0/size                       # 查看 mmcblk0 的逻辑扇区总数
```

若工程镜像提供 `mmc-utils`，可在明确设备节点后读取 EXT_CSD；例如：

```sh
mmc extcsd read /dev/block/mmcblk0
```

不要把该工具的写配置、分区配置、擦除等命令用于学习机以外的任何设备。

## 重点指标

- 容量与可用空间：`df`、分区大小、`userdata` 使用率。
- 内核异常：`timeout`、`CRC`、`I/O error`、`reset`、`read-only`。
- 文件系统：ext4/f2fs 的错误、只读重新挂载、fsck 恢复记录。
- 寿命：EXT_CSD 中厂商按标准提供的寿命/预 EOL 字段；它们通常是分档估计值，不能当作精确百分比。
- 性能：在固定温度、负载、空间占用与测试文件大小下采集 P50/P95 耗时，避免只看单次结果。

## Android TV 特有场景

- OTA 下载、解包、写入与重启安装时的空间和 I/O 压力。
- 大型流媒体缓存、离线下载、日志爆量导致的 `userdata` 占满。
- 待机唤醒、断电恢复、频繁重启后的数据一致性。
- 多媒体扫描、数据库和 DRM/密钥相关数据异常（RPMB 通常需平台支持才能测试）。
