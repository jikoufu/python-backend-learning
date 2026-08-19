# 04 ACL、共享目录与额外安全控制

## 学习目标

- 理解基本 `rwx` 权限解决不了的多用户授权场景。
- 使用 `getfacl`、`setfacl` 查看和设置 ACL。
- 理解 ACL mask 和默认 ACL。
- 设计带 SGID 的团队共享目录。
- 识别 AppArmor、SELinux 和文件属性造成的额外限制。

## ACL 解决什么问题

传统权限只能给一个 owner、一个 group 和 others 设置权限。如果同一文件需要：

```text
owner 可读写
developers 组可读写
auditor 用户只读
其他人无权限
```

只靠一个所属组无法完整表达。ACL 是 *Access Control List*，访问控制列表，可以为额外用户和组定义条目。

## 安装和确认 ACL 工具

Ubuntu/Debian：

```bash
sudo apt update         # apt=Advanced Package Tool；update=更新索引
sudo apt install acl    # 安装 getfacl/setfacl 工具包
```

RHEL 系：

```bash
sudo dnf install acl    # dnf 包管理器；安装 acl 工具
```

现代常见文件系统通常支持 ACL，但挂载选项和文件系统类型仍可能影响实际能力。

## `getfacl`：查看 ACL

`getfacl` 是 *get file access control list*。

```bash
mkdir -p ~/linux-lab/shared-acl       # 创建实验目录
touch ~/linux-lab/shared-acl/report.txt  # 创建实验文件
getfacl ~/linux-lab/shared-acl/report.txt # 查看基本 ACL、owner、group 和 mask
getfacl -p ~/linux-lab/shared-acl/report.txt # -p=absolute names，不去掉绝对路径前导斜杠
```

没有扩展 ACL 时，也会显示 owner/group/other 基本条目。

## `setfacl`：设置 ACL

`setfacl` 是 *set file access control list*。

如果存在练习用户 `linuxlab`：

```bash
setfacl -m u:linuxlab:r-- ~/linux-lab/shared-acl/report.txt  # -m=modify；u=user；给 linuxlab 只读
getfacl ~/linux-lab/shared-acl/report.txt                    # 验证新增 user 条目和 mask
```

如果没有该用户，可用自己的用户名观察语法，但给 owner 再加命名 ACL 没有实际教学价值。

删除指定条目：

```bash
setfacl -x u:linuxlab ~/linux-lab/shared-acl/report.txt  # -x=remove，删除该用户 ACL 条目
getfacl ~/linux-lab/shared-acl/report.txt                 # 验证结果
```

清除所有扩展 ACL：

```bash
setfacl -b ~/linux-lab/shared-acl/report.txt  # -b=remove all extended ACL；基本权限仍保留
```

## ACL mask：有效权限上限

ACL 中的 `mask::` 限制命名用户、命名组和所属组条目的最大有效权限，但不限制 owner 和 others。

示例输出可能类似：

```text
user::rw-
user:linuxlab:r--
group::r--
mask::r--
other::---
```

如果命名条目写了 `rwx`，mask 只有 `r--`，实际有效权限仍最多为 `r--`。`getfacl` 常会在受限条目旁显示 effective 提示。

```bash
setfacl -m m::r-- ~/linux-lab/shared-acl/report.txt  # m=mask，把相关 ACL 有效上限设为只读
getfacl ~/linux-lab/shared-acl/report.txt             # 观察 effective 权限
```

`chmod` 可能改变 ACL mask，因此使用 ACL 后仍要在权限变更后重新 `getfacl` 验证。

## 默认 ACL：让新内容继承规则

目录的 default ACL 会成为新建子项的初始 ACL，并继续受创建程序和 umask/ACL 计算影响。

```bash
setfacl -m d:u:linuxlab:rwx ~/linux-lab/shared-acl  # d=default；给新建子项默认用户条目
setfacl -m d:m::rwx ~/linux-lab/shared-acl         # 设置默认 ACL mask
getfacl ~/linux-lab/shared-acl                      # 查看 access ACL 和 default ACL
touch ~/linux-lab/shared-acl/inherited.txt          # 创建新文件观察继承；文件通常不会凭空获得 x
getfacl ~/linux-lab/shared-acl/inherited.txt        # 验证新文件 ACL
```

删除目录默认 ACL：

```bash
setfacl -k ~/linux-lab/shared-acl  # -k=remove default ACL，仅删除默认条目
```

## 团队共享目录设计

假设存在 `developers` 组，需求是组员可协作、其他人不可访问、新内容继承组：

```bash
sudo groupadd developers                    # groupadd=创建组；已存在时不要重复执行
sudo mkdir -p /srv/team-project             # 创建专用共享目录
sudo chown root:developers /srv/team-project # owner=root，group=developers
sudo chmod 2770 /srv/team-project            # 2=SGID；owner/group=rwx；others=---
sudo setfacl -m d:g:developers:rwx /srv/team-project # 新内容默认给 developers 组 rwx 上限
sudo setfacl -m d:m::rwx /srv/team-project           # 默认 mask 允许 rwx
getfacl /srv/team-project                     # 验证完整规则
```

这是系统级示例，只在练习机执行。实际项目还要决定：谁能删除他人文件、是否需要 sticky bit、应用 umask、备份软件是否保留 ACL。

### SGID 与默认 ACL 各自负责什么

- SGID 目录：让新内容继承目录的 group。
- 默认 ACL：让新内容继承更细的权限条目。
- umask/应用显式 mode：仍可能影响最终基本权限。

## 备份 ACL

复制和备份工具未必默认保留 ACL。GNU `cp -a` 通常尝试保留，`tar`/`rsync` 则需要确认选项和文件系统支持。

```bash
(cd ~/linux-lab && getfacl -R shared-acl > backup/shared-acl.rules)  # 在固定基准目录导出相对路径规则
(cd ~/linux-lab && setfacl --restore=backup/shared-acl.rules)        # 回到同一基准恢复；会修改权限，只在副本验证
```

`getfacl` 默认可能去掉绝对路径开头的 `/`，所以导出与恢复必须约定同一基准目录；不能在任意当前位置直接执行 `--restore`。恢复前还应在测试副本验证路径、owner/group 映射和 mask，不能把旧系统 UID/GID 假设直接套到新机器。

## 文件属性也可能阻止修改

`lsattr` 是 *list attributes*；`chattr` 是 *change attributes*。某些 Linux 文件系统支持 immutable 等属性。

```bash
lsattr ~/linux-lab/shared-acl/report.txt  # 只读查看扩展文件属性；文件系统不支持时结果不同
```

immutable 属性可能让 root 也不能普通删除/写入，必须先明确来源和业务目的。不要看到权限正常就立刻用 `chattr -i`；先检查它是否是安全基线或运维保护。

## AppArmor 与 SELinux

传统 mode/ACL 属于 DAC。AppArmor 和 SELinux 属于额外的强制访问控制（MAC，*Mandatory Access Control*），即使 DAC 允许，也可能拒绝操作。

Ubuntu 常见只读检查：

```bash
sudo aa-status  # AppArmor status；显示加载和 enforcing 配置，工具可能需安装
```

RHEL 系常见只读检查：

```bash
getenforce      # 显示 SELinux Enforcing/Permissive/Disabled 状态
sestatus        # SELinux status：显示更详细状态
```

不要通过永久关闭 AppArmor/SELinux来“修复”权限问题。正确流程是查看拒绝日志、确认应用所需行为、修正标签或策略，并验证最小范围。

## 权限拒绝的完整排查顺序

```bash
id                                          # 1. 当前有效身份和组
namei -l /path/to/target                    # 2. 每一级目录基本权限；替换真实路径
stat -c '%A %a %U:%G %n' /path/to/target   # 3. 目标 owner/group/mode
getfacl /path/to/target                     # 4. ACL 和 mask
lsattr /path/to/target                      # 5. 文件属性
findmnt --target /path/to/target            # 6. 文件系统是否只读及挂载选项
```

然后再结合 AppArmor/SELinux、容器、systemd sandbox 和应用自身权限排查。

## 动手练习

1. 为一个实验文件增加命名用户只读 ACL，再删除该条目。
2. 修改 ACL mask，观察 effective 权限变化。
3. 为实验目录设置默认 ACL，创建新文件并验证继承。
4. 画出 SGID、默认 ACL、umask 对共享目录的分工。
5. 在自己的发行版只读查看 AppArmor 或 SELinux 状态。

## 自测

1. ACL 主要解决传统权限的什么限制？
2. ACL mask 限制哪些条目？
3. default ACL 写在文件还是目录上？
4. 为什么 `chmod` 后要重新检查 ACL？
5. DAC 权限允许但仍 Permission denied，还应检查哪些层？

## 本节重点

- ACL 提供额外用户/组授权，mask 决定相关条目的有效上限。
- 共享目录常组合 SGID、默认 ACL、正确 owner/group 和 umask。
- 权限不是只有 `rwx`；文件属性、挂载、AppArmor/SELinux 和服务沙箱都可能参与。
