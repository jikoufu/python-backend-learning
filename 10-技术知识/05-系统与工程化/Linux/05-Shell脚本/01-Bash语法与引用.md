# 01 Bash 基础语法与安全引用

## 学习目标

- 理解 Bash 脚本的执行模型、shebang 和退出码。
- 掌握变量、引用、参数展开、命令替换和算术展开。
- 使用条件、`case`、循环、函数和数组组织逻辑。
- 正确处理文件名中的空格和特殊字符。
- 理解“source 脚本”和“启动子进程执行脚本”的区别。

## Bash 是什么

`Bash` 是 *Bourne Again Shell*，名称既表示对 Bourne shell 的增强，也是一句英文双关。它既是交互 Shell，也是脚本解释器。

```bash
bash --version       # 查看 Bash 版本；只读
printf '%s\n' "$BASH_VERSION"  # Bash 内置变量，输出当前实例版本
```

本课程明确使用 Bash。`/bin/sh` 在 Ubuntu 中常指向 Dash，不能保证支持 Bash 数组、`[[ ... ]]`、`pipefail` 等语法。

## 第一个脚本

创建 `~/linux-lab/scripts/hello.sh`：

```bash
#!/usr/bin/env bash

name="${1:-Linux learner}"
printf 'Hello, %s!\n' "$name"
```

逐行解释：

- `#!/usr/bin/env bash`：shebang，要求系统通过 `env` 在 PATH 中寻找 Bash。
- `${1:-Linux learner}`：第一个位置参数为空或未设置时使用默认值。
- `printf`：*print formatted*，按格式输出；`%s` 接收字符串。
- `"$name"`：双引号保持变量结果为一个参数。

验证：

```bash
bash -n ~/linux-lab/scripts/hello.sh      # -n=no execution，只检查 Bash 语法
bash ~/linux-lab/scripts/hello.sh         # 显式用 Bash 执行，不要求文件有 x 权限
bash ~/linux-lab/scripts/hello.sh 'Zhang San' # 传入一个含空格的位置参数
chmod u+x ~/linux-lab/scripts/hello.sh    # chmod=change mode；只给 owner 加执行权限
~/linux-lab/scripts/hello.sh Linux        # 通过 shebang 直接执行
```

## 执行与 source 的区别

```bash
bash script.sh       # 启动子 Bash；变量和 cd 不会反向改变当前 Shell
./script.sh          # 内核读取 shebang，启动解释器；同样是子进程
source script.sh     # 在当前 Shell 执行；变量、函数和 cd 会保留下来
. script.sh          # source 的 POSIX 点命令写法
```

不要 source 不可信脚本。它获得当前 Shell 的全部权限、变量和工作目录控制权。

## 变量赋值规则

```bash
course='Linux'                  # 等号两边不能有空格
lesson_count=8                  # Bash 默认把值存为字符串，算术上下文再解释数字
readonly course                # readonly=只读，之后不能在当前 Shell 改写
printf 'course=%s lessons=%s\n' "$course" "$lesson_count"
```

错误示例：

```text
course = Linux
```

Shell 会把 `course` 当命令、`=` 和 `Linux` 当参数，而不是赋值。

## 引用：最重要的可靠性规则

```bash
filename='report final.txt'     # 值含空格
touch "$filename"              # 正确：作为一个文件名
printf '<%s>\n' "$filename"    # 正确：一个参数
printf '<%s>\n' $filename      # 错误演示：未引用会拆成两个参数
```

三种方式：

- 单引号：完全按字面值，变量不展开。
- 双引号：变量/命令替换会展开，但结果不继续单词分割和 glob。
- 反斜杠：保护紧随其后的一个字符。

路径和外部数据变量默认写 `"$var"`。只有明确需要单词分割或 glob 时才不引用，并应在注释中说明。

## 参数展开

```bash
env_name="${APP_ENV:-development}"  # 未设置或为空时使用默认值，但不修改 APP_ENV
: "${CONFIG_FILE:=/etc/myapp.conf}" # := 使用默认值并赋回变量；: 是不做事的内置命令
: "${TOKEN:?TOKEN 必须设置}"         # 未设置或为空时打印消息并让非交互脚本失败
length="${#env_name}"               # ${#var}=字符串长度
base="${filename%.txt}"             # % 删除最短后缀模式 .txt
printf '%s %s %s\n' "$env_name" "$length" "$base"
```

常见形式：

| 写法 | 含义 |
| --- | --- |
| `${var:-default}` | 空或未设置时临时使用默认值 |
| `${var:=default}` | 空或未设置时赋默认值 |
| `${var:?message}` | 空或未设置时报错 |
| `${var:+alternate}` | 已设置且非空时使用替代值 |
| `${#var}` | 长度 |
| `${var#pattern}` / `${var##pattern}` | 删除最短/最长前缀模式 |
| `${var%pattern}` / `${var%%pattern}` | 删除最短/最长后缀模式 |

## 命令替换

```bash
current_dir="$(pwd)"                    # 执行 pwd，去除末尾换行后赋值
timestamp="$(date '+%Y%m%d_%H%M%S')"    # date：按指定格式输出时间
printf 'dir=%s time=%s\n' "$current_dir" "$timestamp"
```

不要使用旧式反引号 `` `command` ``；`$(...)` 更易读且可嵌套。

捕获输出时仍要检查失败：

```bash
if content="$(cat "$filename")"; then  # 赋值命令的退出码来自命令替换
  printf '读取成功，长度=%s\n' "${#content}"
else
  printf '读取失败：%s\n' "$filename" >&2
fi
```

## 算术展开

```bash
count=3
next=$((count + 1))                 # $((...))：整数算术展开
((count++))                         # 算术命令；结果为 0 时退出码为 1，set -e 场景需谨慎
printf 'next=%d count=%d\n' "$next" "$count" # %d=十进制整数
```

Bash 整数算术不是浮点计算；金额和精密计算不要直接依赖它。

## 位置参数与特殊参数

| 参数 | 含义 |
| --- | --- |
| `$0` | 脚本调用名 |
| `$1`…`$9` | 前 9 个位置参数 |
| `${10}` | 第 10 个及之后必须加大括号 |
| `$#` | 参数个数 |
| `"$@"` | 保留每个原始参数边界，脚本转发参数首选 |
| `"$*"` | 把全部参数合成一个字符串，分隔符受 IFS 影响 |
| `$?` | 上一条命令退出码 |
| `$$` | 当前 Shell PID |
| `$!` | 最近后台进程 PID |

观察参数边界：

```bash
for arg in "$@"; do                 # "$@" 逐个保留原始参数
  printf 'arg=<%s>\n' "$arg"
done
```

## 条件判断：`[[ ... ]]`

`[[ ... ]]` 是 Bash 条件语法；`test` 和 `[ ... ]` 是更传统形式。

```bash
path="${1:-$HOME/linux-lab}"

if [[ -f "$path" ]]; then           # -f=regular file
  printf '普通文件：%s\n' "$path"
elif [[ -d "$path" ]]; then         # -d=directory
  printf '目录：%s\n' "$path"
elif [[ -e "$path" ]]; then         # -e=exists
  printf '存在但不是普通文件/目录：%s\n' "$path"
else
  printf '不存在：%s\n' "$path" >&2
fi
```

常用测试：

| 表达式 | 含义 |
| --- | --- |
| `-e path` | 路径存在（跟随符号链接） |
| `-f path` | 普通文件 |
| `-d path` | 目录 |
| `-L path` | 符号链接 |
| `-r/-w/-x path` | 当前进程可读/可写/可执行 |
| `-s path` | 文件存在且大小大于 0 |
| `-z string` | 字符串为空 |
| `-n string` | 字符串非空 |
| `a == b` | 字符串相等 |
| `a =~ regex` | Bash 正则匹配，右侧通常不整体引用 |
| `a -eq b` | 整数相等 |

文件可写检查不等于后续写入一定成功：权限、竞态、只读文件系统、磁盘空间都可能变化。

## `case`：多分支匹配

```bash
action="${1:-help}"

case "$action" in
  start)
    printf '启动\n'
    ;;
  stop|restart)
    printf '动作：%s\n' "$action"
    ;;
  help|-h|--help)
    printf '用法：%s {start|stop|restart}\n' "$0"
    ;;
  *)
    printf '未知动作：%s\n' "$action" >&2
    exit 2
    ;;
esac
```

`case` 模式使用 glob 风格，不是正则。`;;` 结束一个分支。

## 循环

### `for`

```bash
for service in nginx redis myapp; do
  printf 'service=%s\n' "$service"
done
```

遍历参数：

```bash
for item in "$@"; do
  printf '%s\n' "$item"
done
```

不要用 `for file in $(find ...)` 处理文件名；命令替换会破坏空格和换行边界。Bash 可使用 NUL 分隔：

```bash
while IFS= read -r -d '' file; do
  printf 'file=%s\n' "$file"
done < <(find ~/linux-lab/files -type f -print0)
```

- `IFS=`：不去除首尾空白。
- `read -r`：不把反斜杠当转义。
- `-d ''`：以 NUL 作为分隔符。
- `< <(...)`：进程替换，把 `find -print0` 输出作为循环输入。

### `while`

```bash
attempt=1
while (( attempt <= 3 )); do
  printf '第 %d 次\n' "$attempt"
  ((attempt += 1))
done
```

读取文本行：

```bash
while IFS= read -r line; do
  printf 'line=%s\n' "$line"
done < ~/linux-lab/logs/app.log
```

## 函数与局部变量

```bash
log() {
  local level="${1:?缺少日志级别}"  # local=函数局部变量
  shift                             # shift：移除第一个位置参数
  printf '[%s] %-5s %s\n' "$(date '+%F %T')" "$level" "$*"
}

log INFO '任务开始'
log ERROR '连接失败'
```

函数的 `return` 只能返回 0～255 的状态码，不用于返回字符串。字符串结果通常写到 stdout，再由调用者捕获；日志应写 stderr，避免和数据混在一起。

## 数组

Bash 数组不是 POSIX sh 功能。

```bash
services=(nginx redis 'my app')         # 索引数组，第三个元素含空格
printf '第一个=%s\n' "${services[0]}"
printf '数量=%s\n' "${#services[@]}"

for service in "${services[@]}"; do    # 保留每个数组元素边界
  printf 'service=<%s>\n' "$service"
done
```

关联数组：

```bash
declare -A ports=([nginx]=80 [redis]=6379)  # -A=associative array
printf 'nginx=%s\n' "${ports[nginx]}"
```

## 退出码

```bash
if grep -q 'ERROR' ~/linux-lab/logs/app.log; then  # -q=quiet，用退出码表达是否匹配
  printf '发现错误\n'
  exit 0                                            # 0=脚本成功完成其检查逻辑
else
  status=$?                                         # 立即保存 grep 退出码
  printf '未匹配或读取失败，grep=%d\n' "$status" >&2
  exit "$status"
fi
```

注意 `grep` 的退出码：0 匹配、1 未匹配、2 常表示错误。业务脚本不能把“未匹配”和“文件读失败”混为一谈。

## 常见错误

- 变量赋值等号两边加空格：会被解析为命令。
- 使用未引用 `$@`、路径或文件名：参数边界被破坏。
- 用 `for x in $(cat file)` 读行：空白和 glob 会改变内容。
- `[` 条件缺空格：`[` 实际是命令，参数必须分开。
- 把 stdout 日志和函数返回数据混在一起：调用者无法可靠解析。
- 以为 `source` 与执行脚本相同：source 会永久改变当前 Shell 状态。

## 动手练习

1. 写脚本接收姓名参数，未传时使用默认值，能正确处理空格。
2. 用 `case` 实现 `start|stop|status|help` 四种动作。
3. 逐行读取实验日志，统计行数，不使用 `cat` 命令替换。
4. 建立含空格元素的数组并安全遍历。
5. 写一个函数将业务数据写 stdout、诊断信息写 stderr。

## 自测

1. Bash 与 `/bin/sh` 为什么不能默认视为相同？
2. `"$@"` 与 `"$*"` 的参数边界有何不同？
3. `[[ ... ]]` 中 `=~` 右侧是什么类型的模式？
4. 为什么不能用 `for file in $(find ...)` 处理任意文件名？
5. source 脚本会对当前 Shell 产生什么影响？

## 本节重点

- Bash 脚本可靠性的第一原则是保存参数边界：变量、路径、`"$@"` 正确引用。
- 条件靠退出码表达，必须区分“业务不匹配”和“命令执行错误”。
- 复杂逻辑用函数和清晰数据流组织，不靠字符串拼接后 `eval`。
