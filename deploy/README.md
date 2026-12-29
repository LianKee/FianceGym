# 腾讯云 Linux 常驻部署

推荐支持所用 API 的地域，Ubuntu 22.04 或 24.04，Python 3.10+、tzdata 和 systemd。腾讯云主机需能通过 HTTPS 正常访问 api.notion.com、query1.finance.yahoo.com、query2.finance.yahoo.com 。确认模型服务支持当地业务和账户。无需开放 8091 或部署公开网页。

1. 在开发机运行 `bash deploy/package.sh`，将输出的压缩包通过已有 SSH 连接传到服务器的私有空目录。在该目录解包，执行 `sudo bash deploy/install.sh`。首次运行会创建空配置并停止。
2. 在服务器用 `sudoedit /etc/fiancegym.env` 填入研究中心页面 ID NOTION_ROOT 和只读 NOTION_TOKEN。研究使用 Notion 中的 Dot 记录，未配置结构化研究时暂停新买入。使用服务器自己的密钥，云开发环境的代理变量不能复制使用。不要把文件提交到 Git。
3. 新账户可直接再次运行安装脚本。已有模拟账户若要迁移，先停止开发机的写入服务，用 Python sqlite3.Connection.backup 创建一致备份，经安全连接迁移到服务器 /var/lib/fiancegym/reports.sqlite，设置目录 0700、文件 0600、属主 fiancegym:fiancegym。首次安装时可提前创建该系统用户与目录，切勿覆盖已有账本。仅运行一份交易服务。备份包含私人报告，请加密保存。
4. 再次运行 `sudo bash deploy/install.sh`。检查 `systemctl status fiancegym`、`sudo journalctl -u fiancegym -n 30` 和 `curl -fsS http://127.0.0.1:8091/health`。首次调研需等待，确认 finished 持续更新、notion 为 true、errors 为空、aiEnabled 与 studies 符合预期。state 为 ok 只表示行情和 Notion 已同步。外部监控应在 next 超过 15 分钟未更新时告警。
5. 本机运行 `ssh -N -L 8091:127.0.0.1:8091 服务器别名`，浏览器访问本机 8091。退出隧道不影响服务器。停止服务用 `sudo systemctl disable --now fiancegym`。更新时保留配置和数据，重新打包安装。旧版本在 /opt/fiancegym/release.*，回退前先备份账本并确认数据格式兼容。
