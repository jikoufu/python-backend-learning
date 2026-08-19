# 04 终端快捷键与 Vim 最小生存指南

## 学习目标

- 熟练使用终端编辑快捷键和历史搜索。
- 遇到 Vim 时能进入编辑、保存和退出。
- 知道什么时候使用 `nano`、`vim`，什么时候先备份和校验配置。

## Bash/Readline 高频快捷键

| 快捷键 | 英文联想 | 作用 |
| --- | --- | --- |
| `Ctrl+A` | beginning of line | 光标回到行首 |
| `Ctrl+E` | end | 光标移动到行尾 |
| `Ctrl+U` | undo/cut to start（记忆联想） | 删除光标到行首 |
| `Ctrl+K` | kill to end | 删除光标到行尾 |
| `Ctrl+W` | word | 删除光标前一个单词 |
| `Ctrl+Y` | yank | 粘贴刚刚剪切的内容 |
| `Ctrl+R` | reverse search | 反向搜索历史命令 |
| `Ctrl+L` | clear screen | 清屏，效果类似 `clear` |
| `Ctrl+C` | interrupt | 向前台进程发送中断信号 |
| `Ctrl+D` | end of file | 输入结束；空命令行时通常退出 Shell |
| `Tab` | completion | 补全命令、路径或参数 |

其中 `Ctrl+U` 的字母并不是一个可靠的官方全称，表格中的英文只用于记忆；应以实际效果为准。

## 历史命令

`history` 是英文单词“历史”。

```bash
history              # 显示当前 Shell 保存的历史命令
history 20           # 只显示最近 20 条
history | grep ssh   # 通过管道筛选包含 ssh 的历史
!!                   # 重新执行上一条命令；执行前必须确认上一条是什么
!$                   # 展开为上一条命令的最后一个参数
```

不要在命令行直接输入密码、Token 或私钥内容，它们可能进入 history。发现敏感信息时应立即轮换凭据，而不只是删除历史记录。

## 选择编辑器

- `nano`：界面提示直观，适合第一次编辑文本。
- `vi`：名称来自 *visual editor*，几乎所有服务器都能找到兼容版本。
- `vim`：*Vi IMproved*，即增强版 Vi，适合长期使用。

## Vim 的三种核心模式

```text
普通模式：移动、删除、复制，按 Esc 回到这里
插入模式：输入文字，普通模式按 i 进入
命令行模式：保存、退出、搜索，普通模式按 : 或 / 进入
```

### 最小操作集

| 操作 | 按键 | 英文联想 |
| --- | --- | --- |
| 进入插入模式 | `i` | insert |
| 回到普通模式 | `Esc` | escape |
| 保存 | `:w` | write |
| 退出 | `:q` | quit |
| 保存并退出 | `:wq` | write + quit |
| 放弃修改退出 | `:q!` | quit + force；会丢弃本次编辑 |
| 搜索 | `/error` | 向下搜索 error |
| 下一个匹配 | `n` | next |
| 显示行号 | `:set number` | 设置 number 选项 |
| 跳到第 50 行 | `:50` | 输入目标行号 |
| 撤销 | `u` | undo |

## 安全编辑配置文件

以 Nginx 配置为例：

```bash
sudo cp -a /etc/nginx/nginx.conf /etc/nginx/nginx.conf.bak  # cp 源自 copy 的截短；-a=archive，先保留原文件属性
sudoedit /etc/nginx/nginx.conf                              # sudoedit=以安全方式编辑系统文件
sudo nginx -t                                               # -t=test，保存后先检测语法
sudo systemctl reload nginx                                 # reload=重载配置，语法通过后再生效
```

`sudoedit` 会使用当前用户的编辑器处理临时副本，再以管理员权限写回，通常比直接 `sudo vim 文件` 更符合最小权限思路。

## 动手练习

1. 用 `Ctrl+R` 找到一条之前执行过的 `ls` 命令，但先不要立即回车。
2. 在实验区创建 `vim-lab.txt`，写入三行文字，保存并退出。
3. 重新打开文件，搜索一个词，撤销一次修改。
4. 用 `nano` 打开同一文件，观察屏幕底部快捷键提示。

## 自测

1. Vim 中误进入插入模式时，如何安全回到普通模式？
2. `:q!` 为什么有数据丢失风险？
3. 修改服务配置后，为什么要先执行语法检查再 reload？

## 本节重点

- 先掌握“进入编辑、保存、退出、搜索”，再逐步学习 Vim 高级操作。
- 历史展开很高效，也可能重复执行危险命令；回车前必须核对。
- 系统配置遵循“备份 → 编辑 → 语法检查 → 生效 → 验证”。
