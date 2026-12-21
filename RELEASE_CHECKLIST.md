# Smart Save 发布检查清单

## 文档

- [x] 产品设计文档
- [x] 数据模型和数据流说明
- [x] 已执行测试数据与结果
- [x] 安全说明
- [x] 隐私说明
- [ ] 完整 E2E 设备执行报告
- [ ] PyInstaller 构建报告

## 自动化检查

- [x] pytest
- [x] ruff
- [x] mypy
- [x] CLI smoke
- [ ] 完整 GUI E2E
- [ ] watcher/reconcile
- [ ] 内容解析器安全测试
- [ ] crash recovery

## Windows 人工检查

- [ ] Smart Save 窗口交互
- [ ] 文件夹选择
- [ ] 保存成功/取消/冲突
- [ ] junction/symlink 越权防护
- [ ] 只读目录/磁盘满
- [ ] 长路径和 Unicode 路径
- [ ] 睡眠/唤醒
- [ ] 无障碍和高缩放
- [ ] 安装/升级/卸载

## GitHub 发布

- [x] 独立本地仓库 `D:\SmartSave`
- [x] SSH 认证到 `dingyang-1`
- [x] 不包含 SSH 私钥
- [x] 不包含用户数据库或虚拟环境
- [ ] 推送前最终 `git diff --check`
- [ ] 推送前最终测试
- [ ] 推送到 `origin/main`
