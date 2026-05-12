# cf-dashboard-gtk 

使用 Python + GTK4 的本地 Cloudflare 管理面板：


- 用于本地管理dns和tunnel资源
- 使用本地 JSON 缓存，默认优先读取缓存，减少重复网络请求
- 所有网络操作都在后台线程执行，避免阻塞 GTK 主线程
![1](1.png)
## 运行

系统需要安装：

- Python 3.11+
- PyGObject / GTK 4

启动：

```bash
python3 app.py
```
安装desktop `bash install_desktop.sh`

首次打开后，点击右上角 `Settings` 填入：

- Cloudflare API Token
- Cloudflare Account ID
- DDNS 域名与 IP 查询接口

状态会按账户 profile 写入本地 `data/accounts/<profile>/state.json`，当前 profile 记录在 `data/accounts.json`

## 减少请求的实现

- Zones、DNS Records、Tunnels、Tunnel Details 都带 TTL 缓存
- 切换列表时优先显示本地缓存，再按需刷新
- 搜索在本地完成，不触发网络请求
- DDNS 仅在手动点击 Sync 时请求已配置的 IPv4/IPv6 接口
- Tunnel 详情只在选中具体 Tunnel 时请求
