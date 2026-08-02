# 02 rwx 权限、所有权与 umask

## 概念：`ls -l` 的一行如何读

```text
-rwxr-x--- 1 alice developers 120 Aug 2 deploy.sh
 ↑  ↑↑↑↑↑↑↑↑↑
 类型 owner group others
```

`r=4`（读）、`w=2`（写）、`x=1`（执行）。三组数字相加：

```bash
chmod 750 deploy.sh  # owner=rwx(7)，group=rx(5)，others=---(0)
chmod 640 config.env # owner=rw，group=r，others=无权限
```

对**目录**来说：`r` 可以列出目录名，`w` 可以创建/删除条目，`x` 才能进入目录或访问其中已知名称的文件。目录缺 `x` 常让人误以为文件权限有问题。

## 修改所有者与组

```bash
sudo chown deploy:myapp /opt/myapp/config.env
sudo chown -R deploy:myapp /opt/myapp  # 递归修改前务必确认目录
chmod u+x deploy.sh                    # 给所有者加执行权
chmod g-w config.env                   # 移除组写权限
```

权限不对时先问：文件应该归谁？谁必须读、写、执行？只给所需的最小权限。`777` 往往是在掩盖所有权或组设计错误。

## umask：新文件的默认权限

`umask` 是创建文件时从最大默认权限中“扣掉”的位。常见值：

```bash
umask
umask 027  # 新文件通常为 640，新目录通常为 750
```

普通文件默认没有执行位；目录默认可执行（可进入）。这就是为什么新建 `.sh` 文件通常还要 `chmod +x`。

## 特殊权限（理解即可，谨慎使用）

- **Sticky bit**：目录内只有文件所有者、目录所有者或 root 能删除自己的文件。`/tmp` 常见 `1777`。
- **SGID 目录**：目录中新文件继承该目录的组，适合团队共享目录。`chmod 2775 shared`。
- **SUID**：可执行文件临时以文件所有者身份运行，风险较高；不要随意设置。

```bash
ls -ld /tmp       # 权限末尾的 t 表示 sticky bit
```

## 动手练习

1. 在实验区创建 `secret.txt`，设置为 `640`，用 `ls -l` 验证。
2. 创建目录并分别设置 `700`、`755`；解释他人能做什么。
3. 用数字法与符号法各完成一次权限修改。

## 本节重点

- 权限判断顺序：owner → group → others，不是三者叠加。
- 文件执行和目录进入都依赖 `x`，但含义不同。
- 用所有权、组和最小权限解决问题，避免 `chmod -R 777`。
