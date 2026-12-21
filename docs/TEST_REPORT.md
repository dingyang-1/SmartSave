# Smart Save 测试数据与测试报告

> 报告版本：0.1.0 · 2026-12-21  
> 执行环境：Windows 11，Python 3.12.10，Tkinter 8.6，SQLite 3.49.1  
> 数据原则：所有测试使用 pytest `tmp_path` 或脚本创建的临时目录，不使用真实用户文件。

## 1. 已执行命令

```powershell
D:\SmartSave\.venv\Scripts\python.exe -m pytest D:\SmartSave\tests
D:\SmartSave\.venv\Scripts\python.exe -m ruff check D:\SmartSave\src D:\SmartSave\tests
D:\SmartSave\.venv\Scripts\python.exe -m mypy D:\SmartSave\src
D:\SmartSave\.venv\Scripts\python.exe -m smart_save --demo
```

实际结果：

```text
pytest: 5 passed in 0.15s
ruff: All checks passed!
mypy: Success: no issues found in 10 source files
demo: completed successfully
```

## 2. 当前自动化测试数据

### 2.1 Tokenizer 数据

| 输入 | 预期 |
|---|---|
| `AcmeInvoice_报销单_2026.pdf` | 包含 `acme`、`invoice`、`报销`、`销单` |
| `IMG_1234.jpg` | 判定为通用文件名 |
| `Acme_Invoice.pdf` | 不判定为通用文件名 |
| `报告.txt` | 合法文件名 |
| `..\escape.txt` | 非法文件名 |

### 2.2 路径安全数据

| 数据 | 预期 |
|---|---|
| 临时 root 下的 `child` | 允许 |
| 相对路径 `..` | 拒绝 |
| 越过授权根的目录 | 拒绝 |
| 符号链接/重解析点目录 | 索引时跳过 |

### 2.3 推荐和保存数据

测试自动创建：

```text
<tmp>/Documents/
├── Finance/
│   └── Invoices/
└── Projects/
    └── Alpha/
```

测试操作：

1. 将 `Documents` 授权为 root；
2. 建立目录索引；
3. 输入 `Acme_Invoice_2026.pdf`；
4. 验证推荐结果是有效状态之一；
5. 将 `fixture` 文本保存到 Invoices；
6. 验证文件内容和 SaveEvent 目标目录。

### 2.4 移动和撤销数据

测试自动创建：

```text
<tmp>/Inbox/one/test.txt       内容：hello
<tmp>/Documents/Archive/       目标目录
```

测试操作：

1. 授权 Inbox 和 Documents；
2. 创建移动计划并记录源 hash；
3. 执行移动；
4. 验证源消失、目标存在；
5. 执行 undo；
6. 验证源恢复且内容仍为 `hello`。

## 3. 测试覆盖范围

### 已覆盖

- 文件名中文/英文 token；
- 通用文件名判断；
- 文件名非法字符；
- 授权根 containment；
- SQLite grant/folder/event 基础数据；
- 基础推荐运行；
- 文件成功保存；
- 保存事件写入；
- 文件移动；
- SHA-256 hash；
- 移动撤销；
- 代码风格和类型检查；
- CLI demo smoke。

### 尚未执行

- Tkinter 真实窗口人工交互；
- Windows 文件权限、磁盘满、长路径和 junction；
- Windows 睡眠/唤醒；
- PyInstaller 安装/升级/卸载；
- 文件 watcher 丢事件和 reconcile；
- 内容解析 sandbox；
- PDF/Office 处理；
- 批量整理 UI；
- 跨卷故障恢复；
- 多账户/企业策略；
- 屏幕阅读器和 200% 缩放；
- 完整 E2E 计划中的 F/C/I/S/P 场景。

这些项目必须标记为 `NOT RUN`，不能把当前 5 个单元测试通过解释成完整产品验收通过。

## 4. 缺陷和后续优先级

1. 增加完整数据库迁移和 Windows DPAPI 保护；
2. 将目录成员文件画像加入推荐；
3. 实现 staging 目录稳定检测和内容特征；
4. 完成冲突、跨卷和重启恢复的自动化测试；
5. 增加 Tkinter 交互测试与 Windows 手工验收；
6. 构建 PyInstaller 包并测试卸载不删除用户文件；
7. 运行完整设计文档中的 E2E 矩阵。
