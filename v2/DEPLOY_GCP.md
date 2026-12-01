# 无界 RPG 2.0 · Google Cloud 免费 `e2-micro` 上云部署指南

只要按下面这几项避坑勾选，Google Cloud 的 **Always Free（永久免费层）** 可以长期免费运行无界 RPG 2.0，手机用 4G/5G 随时打开浏览器就能玩（支持「添加到主屏幕」像 App 一样全屏运行）。

---

## 第一步：创建永久免费的 `e2-micro` 虚拟机（避坑清单）

登录 [Google Cloud Console](https://console.cloud.google.com/) → **Compute Engine → VM instances → Create Instance**，按下面逐项核对：

| 配置项 | 必须选的值 | 避坑提醒 |
|---|---|---|
| **区域 (Region)** | `us-west1`（俄勒冈，离亚洲最近）或 `us-central1` / `us-east1` | 只有这 3 个美国区在永久免费额度内 |
| **机器类型 (Machine type)** | 通用 → `E2` → **`e2-micro`** | 2 vCPU 共享 + 1 GB 内存 |
| **启动磁盘 (Boot disk)** | 操作系统选 **Ubuntu 24.04 LTS**，磁盘类型改选 **Standard persistent disk（标准永久磁盘）**，大小 **`30 GB`** | ⚠️ 默认是 Balanced（平衡磁盘）会收费，**务必改成 Standard** |
| **防火墙 (Firewall)** | 勾选 **Allow HTTP traffic**（如需直接用 80 端口访问） | 或者在 VPC 防火墙放行 TCP `18800` 端口 |
| **网络层级 (Networking → Network Service Tier)** | 选 **Standard（标准）** | 避免高级网络流量计费 |

创建完成后，记下实例的 **外部 IP（External IP）**，点击右侧 **SSH** 按钮在浏览器里直接打开终端。

---

## 第二步：给 1 GB 内存加 2 GB Swap（防止构建前端时内存不足）

在 SSH 终端里直接复制执行：

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

---

## 第三步：安装 Docker 并一键启动无界 RPG 2.0

```bash
# 1. 安装 Docker & Compose
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker

# 2. 拉取代码
git clone https://github.com/yoyuyoyu123/my-rpg.git
cd my-rpg

# 3. 创建 .env 并填入你的 API Key 和访问密码
cp .env.example .env
nano .env
```

在 `nano .env` 中至少填好：
- `DEEPSEEK_API_KEY=你的密钥`（或其他服务商 Key）
- `WUJI_ACCESS_PASSWORD=你自己设的登录口令`（**公网必设**，保护 API 额度和存档）
- `WUJI_PORT=80`（如果你勾选了 Allow HTTP traffic，用 `80` 端口就能直接通过 `http://你的外部IP` 打开，不用记端口号；否则保持 `18800`）

按 `Ctrl+O` 回车保存，`Ctrl+X` 退出，然后一键构建启动：

```bash
docker compose up -d --build
```

等 1~2 分钟构建完毕后，执行 `docker compose ps` 看到 `healthy` 即可！

---

## 第四步：手机直接开玩

1. 手机浏览器访问 `http://你的外部IP`（如果 `WUJI_PORT=18800` 则访问 `http://你的外部IP:18800`）。
2. 输入你在 `.env` 里设置的 `WUJI_ACCESS_PASSWORD`，解锁后浏览器会自动保持 30 天登录态。
3. **强烈推荐**：在手机浏览器点分享/菜单 → **添加到主屏幕**，之后点桌面图标就能像原生 App 一样全屏游玩。

---

## 日常更新与存档备份

- **存档位置**：你的所有存档都持久化保存在服务器的 `~/my-rpg/wuji_data/wuji_v2.db` 里，重建容器不会丢存档。
- **以后同步 GitHub 新版本**（2 条命令搞定，存档无损）：
  ```bash
  cd ~/my-rpg
  git pull && docker compose up -d --build
  ```
- **查看运行日志**：
  ```bash
  docker compose logs -f --tail=100
  ```
