# 06 环境变量与 Shell 配置

## 学习目标

- 区分 Shell 变量与环境变量。
- 理解父进程、子进程和环境继承。
- 看懂并安全修改 `PATH`。
- 掌握 `env`、`printenv`、`export`、`unset`、`source`、`alias`。
- 理解 Bash 登录/交互启动文件的基本差异。

## 变量与环境变量

Shell 变量只存在于当前 Shell；使用 `export` 后，它会进入随后启动的子进程环境。

```bash
course='linux'                     # 定义当前 Shell 变量；等号两边不能有空格
printf '%s\n' "$course"           # 双引号展开变量并保持为一个参数
bash -c 'printf "%s\n" "$course"' # bash=Bourne Again Shell；子 Shell 通常看不到未导出的变量
export course                      # export=导出，让之后的子进程继承
bash -c 'printf "%s\n" "$course"' # 新子 Shell 现在可读取 course
```

子进程继承的是启动时的环境副本。子进程修改变量，不会反向修改父 Shell。

## `env` 与 `printenv`

`env` 源自 *environment*；`printenv` 是 *print environment*。

```bash
env                         # 显示当前进程将传给子进程的环境，可能包含敏感信息
printenv HOME               # 只显示 HOME 环境变量
printenv PATH               # 显示 PATH
env DEMO_MODE=test bash -c 'printf "%s\n" "$DEMO_MODE"'  # 只给这一条命令临时设置变量
env -i PATH=/usr/bin:/bin bash --noprofile --norc  # -i=ignore environment，启动最小环境；实验用
```

不要把完整 `env` 输出粘贴到公开问题、日志或聊天中，其中可能有 Token、代理凭据和云平台密钥。

## `export` 与 `unset`

```bash
export APP_ENV='development'  # 创建并导出环境变量
export LOG_LEVEL='INFO'       # 子进程可继承
unset LOG_LEVEL               # unset=取消设置当前 Shell 中的变量
printenv LOG_LEVEL            # 无输出且退出码通常非 0，表示已不存在
```

命令行导出只影响当前 Shell 会话和其子进程；退出终端后通常失效。

## `PATH`：命令搜索路径

`PATH` 是一组以冒号分隔的目录。输入不含 `/` 的命令时，Shell 按顺序搜索。

```bash
printf '%s\n' "$PATH"           # 查看原始 PATH 字符串
printf '%s\n' "$PATH" | tr ':' '\n'  # tr=translate，把冒号改成换行，便于阅读
command -v python3              # 查看 Shell 将执行的 python3
type -a python3                 # 显示所有解析结果，包括别名/多个路径
```

临时把自己的脚本目录加到 PATH 前面：

```bash
mkdir -p "$HOME/.local/bin"            # 创建用户级可执行目录
export PATH="$HOME/.local/bin:$PATH"   # 前置自己的目录；双引号保护整体
```

安全注意：

- 不要把 `.` 或空目录项放在 PATH 前面，否则当前目录中的恶意同名程序可能优先执行。
- 不要用 `PATH=/new/path` 覆盖整个原值，除非明确想构造隔离环境。
- 修改后用 `command -v` 验证实际解析结果。
- 如果 Bash 缓存了旧路径，可用 `hash -r` 清除命令位置缓存。

```bash
hash -r  # -r=reset，清除 Bash 记住的命令路径
```

## 常见内置变量

| 变量 | 英文含义 | 作用 |
| --- | --- | --- |
| `HOME` | home directory | 当前用户家目录 |
| `USER` | user | 当前用户名称（环境提供，不应用作安全授权依据） |
| `SHELL` | login shell | 账户配置的登录 Shell 路径 |
| `PWD` | present/working directory | 当前工作目录 |
| `OLDPWD` | old working directory | 上一次工作目录 |
| `PATH` | search path | 命令搜索目录 |
| `LANG` | language/locale | 默认语言和区域设置 |
| `TZ` | time zone | 部分程序使用的时区 |
| `PS1` | prompt string 1 | 交互式主提示符格式 |

变量名含义不等于可信身份来源。例如脚本授权应依据有效 UID、文件权限或认证结果，而不是用户可改的 `USER` 字符串。

## `source`：在当前 Shell 执行文件

`source` 是英文“来源/载入”。`.` 是其 POSIX 等价写法。

```bash
printf "export LAB_COLOR='blue'\n" > ~/linux-lab/tmp/lab.env  # 创建可信实验配置
source ~/linux-lab/tmp/lab.env                                # 在当前 Shell 读取并执行
printf '%s\n' "$LAB_COLOR"                                   # 验证变量已进入当前 Shell
. ~/linux-lab/tmp/lab.env                                     # 点命令的等价形式
```

`source` 会执行文件中的任意 Shell 代码，不只是读取键值。不能 source 不可信下载文件。

## Bash 启动文件

Bash 是否为登录 Shell、是否交互，会影响读取哪些文件。常见简化关系：

| 场景 | 常见读取文件 |
| --- | --- |
| 登录 Bash | `/etc/profile`，随后用户的 `~/.bash_profile`、`~/.bash_login` 或 `~/.profile` 中第一个存在者 |
| 交互式非登录 Bash | `/etc/bash.bashrc`（Debian 系常见）和 `~/.bashrc` |
| 非交互脚本 | 通常不读取上述交互配置；行为受 `BASH_ENV` 等影响 |

发行版配置可能互相 source。例如 Ubuntu 的 `~/.profile` 常会读取 `~/.bashrc`，但不要假设所有系统相同。

向 `~/.bashrc` 添加 PATH 时应保证重复加载不会反复追加：

```bash
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;                         # 已存在：不处理
  *) export PATH="$HOME/.local/bin:$PATH" ;;         # 不存在：添加到前面
esac
```

保存后：

```bash
source ~/.bashrc                  # 在当前交互 Shell 重新加载；仅 source 自己信任的文件
command -v your-command           # 验证目标命令解析位置；替换为真实命令名
```

## `alias`：交互式别名

`alias` 是英文“别名”。适合交互快捷方式，不适合作为脚本依赖。

```bash
alias                             # 列出当前别名
alias ll='ls -lah'                # 定义 ll，命令主体用单引号保护
type ll                           # 验证 ll 被解析为 alias
unalias ll                        # unalias=删除别名
```

脚本默认不展开交互别名。需要复用逻辑时写函数或独立脚本，而不是依赖 alias。

## `.env` 文件不是 Bash 标准

许多框架把 `KEY=value` 文件称作 `.env`，但其解析规则可能不同：

- 有的支持引号，有的不支持。
- 有的不会展开 `$VAR`。
- 有的允许 `export`，有的不允许。
- `source .env` 会执行其中所有 Shell 语法，风险更高。

应使用应用或库规定的解析方式，并将含密钥文件权限收紧、加入 `.gitignore`。

## 常见错误

- `command not found`：命令未安装、PATH 不含目录、拼写错误或脚本无执行权限。
- 当前终端可用，cron/systemd 不可用：它们的环境和 PATH 不同；在配置中使用绝对路径并明确环境。
- 修改 `~/.bashrc` 后无效：当前 Shell 尚未重新加载，或当前场景不读取该文件。
- `sudo` 后变量消失：sudo 默认会过滤/重置部分环境，这是安全策略，不要通过全量保留环境绕过。

排查命令：

```bash
type -a command_name             # 把 command_name 替换为真实名称，查看解析类型
command -v command_name          # 查看实际路径；找不到时返回非零
printenv PATH                    # 查看当前环境 PATH
env -i PATH=/usr/bin:/bin command_name  # 在最小环境复现；替换命令名
```

## 动手练习

1. 创建普通 Shell 变量，证明子 Shell 看不到；export 后再次验证。
2. 把 `~/.local/bin` 临时加入 PATH，并使用 `command -v` 验证。
3. 定义、查看、删除一个 alias。
4. 比较新登录 Shell、普通新终端和 `bash --noprofile --norc` 中的环境。
5. 找出当前 Bash 会读取的用户配置文件，并只做只读查看。

## 自测

1. Shell 变量和环境变量的区别是什么？
2. 子进程能修改父进程环境吗？
3. 为什么不建议把 `.` 放到 PATH 最前面？
4. `source` 与启动子 Shell 执行脚本有什么不同？
5. 为什么 cron 中不能依赖交互终端的 PATH？

## 本节重点

- `export` 决定变量是否进入之后启动的子进程环境。
- PATH 的顺序决定同名命令优先级，修改后必须验证解析结果。
- Shell 启动文件按场景读取；配置问题要先确认当前 Shell 类型。
