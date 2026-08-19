# 02 `rwx` 权限、所有权与 `umask`

## 学习目标

- 逐字段读懂 `ls -l` 权限信息。
- 理解文件和目录上 `r`、`w`、`x` 的不同含义。
- 掌握符号法和八进制 `chmod`。
- 使用 `chown`、`chgrp` 解决所有权问题。
- 理解 `umask` 如何影响新文件和目录默认权限。

## 传统 DAC 权限模型

DAC 是 *Discretionary Access Control*，自主访问控制。每个文件主要有三类主体：

```text
u = user/owner，所有者
g = group，所属组
o = others，其他用户
a = all，上述三类全部
```

每类有三个基本权限：

```text
r = read，读
w = write，写
x = execute，执行/访问
```

## 读懂 `ls -l`

```bash
cd ~/linux-lab/files                   # 进入实验区
printf '#!/usr/bin/env bash\nprintf "hello\\n"\n' > hello.sh  # 创建脚本内容
ls -l hello.sh                         # 查看类型、权限、所有者、组、大小和时间
stat -c '%A %a %U:%G %n' hello.sh      # -c=format；显示符号权限、八进制、owner:group、名称
```

示意：

```text
-rw-r----- 1 alice developers 42 Aug 12 10:00 hello.sh
││││││││││
│└┬┘└┬┘└┬┘
│ u  g  o
└ 类型：- 普通文件
```

权限判断不是把三组相加：

1. 如果进程有效 UID 等于文件 owner，只检查 owner 三位。
2. 否则如果进程的组集合匹配文件 group，只检查 group 三位。
3. 否则检查 others 三位。

匹配 owner 后不会因为 group 权限更宽而继续叠加。

## 文件和目录权限含义不同

| 权限 | 普通文件 | 目录 |
| --- | --- | --- |
| `r` | 读取文件内容 | 列出目录项名称 |
| `w` | 修改/截断文件内容 | 创建、删除、重命名目录项 |
| `x` | 作为程序执行（还需要有效格式/解释器） | 穿过目录并访问已知名称 |

删除文件主要受**父目录**的 `w+x` 控制，而不是文件自身 `w`。因此只读文件仍可能被有权写父目录的人删除。

## 八进制权限

每三位按 `r=4`、`w=2`、`x=1` 相加：

| 数字 | 权限 | 含义 |
| --- | --- | --- |
| `7` | `rwx` | 4+2+1 |
| `6` | `rw-` | 4+2 |
| `5` | `r-x` | 4+1 |
| `4` | `r--` | 只读 |
| `0` | `---` | 无权限 |

常见模式不是万能答案：

| 模式 | 常见用途 | 注意 |
| --- | --- | --- |
| `600` | 私钥、仅所有者读写的秘密文件 | 目录不能用 600，否则无法进入 |
| `640` | owner 可写、组可读的配置 | 需要正确组设计 |
| `644` | owner 可写、所有人可读的普通文件 | 不适合秘密 |
| `700` | 私有目录或私有脚本 | 只有 owner 可访问 |
| `750` | owner 全权、组读取和进入 | 常见服务目录 |
| `755` | 公共可读/可进入目录或可执行程序 | 不意味着内容应公开 |

## `chmod`：修改权限模式

`chmod` 是 *change mode*。

### 符号法

```bash
chmod u+x hello.sh         # u=user/owner；+=add；x=execute，只给所有者加执行权限
chmod g+r hello.sh         # g=group；给组增加读权限
chmod o-rwx hello.sh       # o=others；移除其他用户全部权限
chmod u=rw,g=r,o= data.txt # = 精确设置三类权限；data.txt 需替换为实验文件
```

### 八进制法

```bash
chmod 750 hello.sh         # owner=rwx，group=r-x，others=---
chmod 640 config.env       # owner=rw-，group=r--，others=---；先创建实验文件
```

创建缺失实验文件：

```bash
touch data.txt config.env  # touch：创建空实验文件
chmod 640 data.txt config.env  # 同时设置两个明确文件
```

### 递归权限的风险

```bash
chmod -R 755 project  # -R=recursive；会让所有普通文件也获得执行位，通常不是你想要的
```

更安全的是按类型分别处理并先预览：

```bash
find project -type d -print                 # 预览目录集合
find project -type f -print                 # 预览普通文件集合
# find project -type d -exec chmod 750 {} + # 确认后：目录 rwxr-x---
# find project -type f -exec chmod 640 {} + # 确认后：文件 rw-r-----
```

不要用 `chmod -R 777` 解决权限错误。它让所有人可写，常把所有权、服务身份或目录设计问题掩盖成安全漏洞。

## `chown` 与 `chgrp`

`chown` 是 *change owner*；`chgrp` 是 *change group*。

```bash
sudo chown myapp:myapp config.env   # 改为 owner=myapp、group=myapp；系统变更前确认账号存在
sudo chown deploy:myapp release.tar.gz  # 同时设置发布 owner 和服务 group
sudo chgrp myapp config.env         # 只修改所属组
sudo chown -R myapp:myapp /var/lib/myapp  # -R=recursive；只对已确认的专用数据目录使用
```

权限问题先判断“谁应该拥有”，再判断“谁需要读/写/执行”。只改 mode 不改错误 owner，问题容易反复出现。

在练习目录没有对应账号时，可以用自己的用户和主组：

```bash
chown "$USER:$(id -gn)" data.txt  # id -gn=当前主组名称；修改自己拥有的实验文件
```

## `umask`：新对象的权限过滤器

`umask` 来自 *user file-creation mode mask* 的常见解释，用于屏蔽新建对象的默认权限位。

```bash
umask               # 显示当前 mask，常见如 0022 或 0002
umask -S            # -S=symbolic，显示符号形式
```

常规最大初始模式：

- 普通文件从 `666` 开始，因为新文件不默认可执行。
- 目录从 `777` 开始，因为目录需要 `x` 才能进入。

例如 `umask 027`：

```text
文件：666 屏蔽 027 → 通常得到 640
目录：777 屏蔽 027 → 通常得到 750
```

在子 Shell 中安全实验，避免改变当前长期会话：

```bash
bash --noprofile --norc                 # 启动不读取用户配置的临时 Bash；exit 退出
umask 027                               # 设置当前子 Shell 的创建 mask
touch umask-file                        # 创建实验文件
mkdir umask-dir                         # 创建实验目录
stat -c '%a %n' umask-file umask-dir    # 验证通常为 640 和 750
exit                                    # 退出子 Shell，恢复父 Shell 原 umask
```

应用也可以显式指定权限，因此最终结果不一定只由 umask 决定。

## 特殊权限

### Sticky bit

共享可写目录中，sticky bit 限制删除：通常只有文件所有者、目录所有者或 root 能删除条目。

```bash
ls -ld /tmp       # 末尾常见 t，例如 drwxrwxrwt
stat -c '%a %A %n' /tmp  # 常见八进制 1777；实际以系统输出为准
```

### SGID

目录设置 SGID 后，新建内容通常继承目录所属组，适合团队共享：

```bash
mkdir -p ~/linux-lab/shared            # 创建实验共享目录
chgrp "$(id -gn)" ~/linux-lab/shared   # 设置为当前主组
chmod 2770 ~/linux-lab/shared           # 2=SGID；owner/group=rwx；others=---
stat -c '%A %a %U:%G' ~/linux-lab/shared # 验证组执行位显示 s
```

### SUID

可执行文件上的 SUID 可能使进程获得文件所有者的有效身份。它有较高安全风险，不能随意给脚本或自定义程序设置。本教程只要求识别：

```bash
find /usr/bin -xdev -perm -4000 -type f -print  # 只读列出该文件系统中的 SUID 普通文件
```

发现陌生 SUID 文件时先核对所属软件包和变更记录，不要直接删除或改权限。

## 常见权限错误排查

```bash
id                                  # 当前进程属于哪些组
namei -l /path/to/target            # 逐级查看路径权限；替换为真实路径
stat -c '%A %a %U:%G %n' /path/to/target  # 查看目标 mode 和 owner；替换路径
getfacl /path/to/target             # 查看 ACL；命令可能需安装 acl 包
```

排查顺序：当前身份 → 每一级目录 `x` → 文件/目录 owner 和 group → 基本权限 → ACL → AppArmor/SELinux → 文件系统只读或应用限制。

## 动手练习

1. 创建 `640` 文件和 `750` 目录，逐位解释权限。
2. 用符号法只给 owner 增加执行权限，再恢复。
3. 在子 Shell 中设置 `umask 027`，验证新文件和目录模式。
4. 创建 SGID 实验目录，观察新文件所属组。
5. 解释为什么删除文件主要取决于父目录权限。

## 自测

1. owner、group、others 权限会叠加吗？
2. 目录的 `r`、`w`、`x` 分别意味着什么？
3. 为什么普通文件默认不从 `777` 开始计算？
4. `chmod -R 755` 对普通文件有什么副作用？
5. sticky bit 与 SGID 目录分别解决什么问题？

## 本节重点

- 文件权限控制内容，目录权限控制名称和路径访问，二者必须一起判断。
- 权限判断先匹配 owner，再 group，最后 others，不做三组叠加。
- 正确方案通常是“身份 + 所有权 + 组 + 最小 mode”，不是 `777`。
