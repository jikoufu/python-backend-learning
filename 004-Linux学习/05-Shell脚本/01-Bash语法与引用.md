# 01 Bash 基础语法与安全引用

## 概念：Shell 先展开，再执行

Bash 会先进行变量、通配符和命令替换，再执行命令。正确引用变量是脚本可靠性的核心。

```bash
name='Linux learner'
echo "Hello, $name"       # 双引号保留一个整体，并展开变量
echo '$name'               # 单引号不展开
printf 'Hello, %s\n' "$name" # 比 echo 更适合可控格式
```

路径或输入变量几乎都应写成 `"$var"`，否则空格和通配符会被拆分或扩展：

```bash
file='report final.txt'
touch "$file"
rm -- "$file"
```

## 脚本骨架

```bash
#!/usr/bin/env bash
set -euo pipefail

log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }

main() {
  local target="${1:?用法：$0 <目标目录>}"
  [[ -d "$target" ]] || { log "目录不存在：$target"; return 1; }
  log "开始处理：$target"
}

main "$@"
```

- `-e`：未处理的命令失败时退出（仍要理解例外）。
- `-u`：使用未定义变量时报错；用 `${var:-默认值}` 提供默认值。
- `pipefail`：管道任一环节失败，整个管道失败。
- `"$@"`：保留每个原始参数边界；不要用 `$*` 代替。

## 条件、循环、函数

```bash
if [[ -f "$1" ]]; then
  echo '是普通文件'
elif [[ -d "$1" ]]; then
  echo '是目录'
fi

for env in dev test prod; do
  printf 'deploy to %s\n' "$env"
done

while read -r line; do
  printf 'line=%s\n' "$line"
done < input.txt
```

在 Bash 中优先使用 `[[ ... ]]`，比旧式 `[ ... ]` 更少受空格和通配符影响。读取文件要用 `read -r`，避免反斜杠被吞掉。

## 参数解析与调试

```bash
bash -n script.sh  # 只检查语法
bash -x script.sh arg # 输出执行轨迹；可能暴露密钥，谨慎
shellcheck script.sh  # 静态检查，建议安装
```

不要 `eval` 不可信输入；不要用字符串拼接生成命令后执行；机密通过受限环境变量、密钥管理服务或权限为 600 的文件提供。

## 动手练习

1. 写 `greet.sh`，接收名字参数，未传参数时打印用法并返回非 0。
2. 让它遍历一个包含空格的文件名，确保未被拆成两个参数。
3. 使用 `bash -n` 和 ShellCheck 检查脚本。

## 本节重点

- `set -euo pipefail`、`"$@"`、`"$变量"` 是 Bash 的基本安全习惯。
- 脚本先 `bash -n` 和小范围测试，再用于真实任务。
