# ADB 命令速查

示例中的包名、Activity、序列号和路径需要替换成实际值。多设备环境建议始终使用 `adb -s SERIAL ...`。

## 设备与连接

```sh
adb version                         # 查看本机安装的 ADB 版本和程序路径
adb devices -l                      # 列出已连接设备，并显示型号、连接方式等详细信息
adb -s SERIAL get-state             # 查询指定序列号设备的当前连接状态
adb -s SERIAL shell                 # 进入指定设备的交互式 Android Shell
adb connect IP:PORT                 # 通过指定 IP 和端口连接网络 ADB 设备
adb disconnect IP:PORT              # 断开指定 IP 和端口的网络 ADB 连接
adb kill-server                     # 停止电脑上的 ADB Server 进程
adb start-server                    # 启动电脑上的 ADB Server 进程
```

## 设备信息

```sh
adb shell getprop ro.product.model          # 查询设备的产品型号
adb shell getprop ro.build.version.release  # 查询设备的 Android 系统版本
adb shell getprop ro.build.fingerprint      # 查询唯一标识当前系统构建的 Build Fingerprint
adb shell uname -a                          # 查看设备内核版本和系统架构信息
adb shell id                                # 查看当前 ADB Shell 用户、用户组和权限身份
adb shell wm size                           # 查看设备显示分辨率及可能存在的覆盖值
adb shell wm density                        # 查看设备屏幕密度及可能存在的覆盖值
adb shell uptime                            # 查看设备已运行时长和系统平均负载
```

## 应用管理

```sh
adb install app.apk                                      # 将指定 APK 安装到设备
adb install -r app.apk                                   # 保留应用数据并覆盖安装指定 APK
adb uninstall com.example.app                            # 卸载指定包名的应用及其应用数据
adb shell pm list packages                               # 列出设备上已经安装的所有应用包名
adb shell pm path com.example.app                        # 查询指定应用 APK 在设备中的安装路径
adb shell dumpsys package com.example.app                # 查看指定应用的版本、权限、组件等详细信息
adb shell am start -n com.example.app/.MainActivity      # 通过包名和 Activity 名启动指定页面
adb shell am force-stop com.example.app                  # 强制停止指定应用及其后台进程
adb shell pm clear com.example.app                       # 清除指定应用的全部数据和缓存
```

`pm clear` 会删除应用数据，执行前必须确认测试目标和恢复方案。

## 文件操作

```sh
adb push local.txt /sdcard/Download/local.txt             # 将电脑上的文件上传到设备指定路径
adb pull /sdcard/Download/result.txt .                    # 将设备文件下载到电脑当前目录
adb shell ls -al /sdcard/Download                         # 查看设备下载目录中的文件、权限和隐藏项
adb shell mkdir -p /sdcard/Download/adb_lab               # 在设备上递归创建 ADB 实验目录
adb shell sha256sum /sdcard/Download/local.txt             # 计算设备文件的 SHA-256，用于校验文件完整性
```

## Android TV 按键

```sh
adb shell input keyevent KEYCODE_HOME         # 模拟遥控器 Home 键，返回系统主页
adb shell input keyevent KEYCODE_BACK         # 模拟遥控器返回键
adb shell input keyevent KEYCODE_DPAD_UP      # 模拟遥控器方向键向上
adb shell input keyevent KEYCODE_DPAD_DOWN    # 模拟遥控器方向键向下
adb shell input keyevent KEYCODE_DPAD_LEFT    # 模拟遥控器方向键向左
adb shell input keyevent KEYCODE_DPAD_RIGHT   # 模拟遥控器方向键向右
adb shell input keyevent KEYCODE_DPAD_CENTER  # 模拟遥控器中心确认键
adb shell input keyevent KEYCODE_VOLUME_UP    # 模拟音量增大键
adb shell input keyevent KEYCODE_VOLUME_DOWN  # 模拟音量减小键
adb shell input keyevent KEYCODE_POWER        # 模拟电源键，可能触发待机或唤醒
```

## 截图与录屏

```sh
adb exec-out screencap -p > screen.png                    # 截取设备画面并直接保存为电脑上的 PNG 文件
adb shell screenrecord /sdcard/Download/test.mp4          # 开始录制设备屏幕并将视频保存到设备
adb pull /sdcard/Download/test.mp4 .                      # 将设备上的录屏文件下载到电脑当前目录
```

PowerShell 使用重定向获取二进制截图时可能因版本或调用方式产生文件问题；遇到异常时先在设备上 `screencap -p /sdcard/Download/screen.png`，再用 `adb pull` 拉取。

## 进程和页面

```sh
adb shell pidof com.example.app                  # 查询指定应用当前运行进程的 PID
adb shell ps -A                                  # 列出设备上的全部进程
adb shell dumpsys activity activities            # 查看 Activity 任务栈和前台 Activity 信息
adb shell dumpsys window windows                 # 查看窗口、焦点窗口和焦点应用等信息
adb shell dumpsys meminfo com.example.app        # 查看指定应用的内存使用详情
adb shell dumpsys cpuinfo                        # 查看系统及各进程的 CPU 使用情况
```

## 日志

```sh
adb logcat -c                                            # 清空设备当前可访问的 logcat 日志缓冲区
adb logcat -v threadtime                                 # 按包含时间、PID 和 TID 的格式持续输出日志
adb logcat -b all -v threadtime                          # 按 threadtime 格式持续输出所有 logcat 缓冲区
adb logcat --pid=PID                                     # 只输出指定进程 PID 产生的日志
adb logcat AndroidRuntime:E ActivityManager:I '*:S'      # 只显示崩溃错误和 ActivityManager 信息，静默其他 Tag
adb bugreport bugreport.zip                              # 收集完整系统诊断信息并保存为压缩包
adb shell dmesg                                          # 读取当前权限允许访问的内核环形日志
```

## 存储与 eMMC 只读检查

```sh
adb shell df -h                                                            # 以易读单位查看各文件系统的容量和剩余空间
adb shell mount                                                            # 查看设备当前文件系统的挂载点、类型和挂载参数
adb shell cat /proc/partitions                                             # 查看内核识别到的块设备及分区大小
adb shell ls -l /dev/block/by-name                                         # 查看 Android 分区名到实际块设备节点的映射
adb shell cat /sys/block/mmcblk0/size                                      # 查看 mmcblk0 的逻辑扇区总数，通常每扇区为 512 字节
adb shell dmesg | grep -iE 'mmc|ext4|f2fs|I/O error|read-only|timeout'      # 从内核日志中过滤 eMMC、文件系统和 I/O 异常
```

不要对 `/dev/block/mmcblk*` 执行 `dd` 写入、格式化或擦除操作。
