<div align="center">
  <img src="https://qna.smzdm.com/201805/03/5aeb02b7628e87053.jpg_e1080.jpg" alt="Phicomm N1" width="320" style="border-radius: 8px; box-shadow: 0 4px 8px rgba(0,0,0,0.1);">

  <h1>🚀 Phicomm N1 · ImmortalWrt</h1>
  
  <p><em>基于 ImmortalWrt 稳定版，专为斐讯 N1 深度定制的单网口旁路由固件</em></p>

  <!-- 版本与信息徽章，可根据实际链接和版本号调整 -->
  <a href="https://github.com/immortalwrt/immortalwrt"><img src="https://img.shields.io/badge/ImmortalWrt-25.12.2-blue.svg?style=flat-square" alt="ImmortalWrt"></a>
  <img src="https://img.shields.io/badge/Kernel-6.12.117_flippy-orange.svg?style=flat-square" alt="Kernel">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--2.0-green.svg?style=flat-square" alt="License"></a>

  <br><br>
  
  [**📥 立即下载最新固件**](https://github.com/spadesv/N1-ImmortalWrt/releases) &nbsp;&nbsp;|&nbsp;&nbsp; [📖 查阅安装指南](#-刷入-emmc-installation)

</div>

---

## 📊 核心概览 (Overview)

| 📦 固件参数 | 详情 | 🔑 管理信息 | 详情 |
| :--- | :--- | :--- | :--- |
| **系统版本** | ImmortalWrt 25.12.2 | **管理后台** | [http://192.168.2.2](http://192.168.2.2) |
| **核心内核** | 6.12.117-flippy-95+o | **默认账户** | `root` |
| **默认主题** | Carbon 1.1.6-r1 | **默认密码** | *(空)* 首登后设置 |

<br>

## 🧩 内置组件 (Components)

精简冗余，为您保留最核心的代理、路由与诊断工具：

* **🛡️ 代理网络**: `HomeProxy 26.298.29275` (核心组件: `sing-box 1.12.25-r1`)
* **⚙️ 系统管理**: 防火墙 · 软件包管理 · ttyd 网页终端
* **🩺 诊断工具**: `iperf3` · `mtr` · `CoreMark` · `htop` · `tcpdump` · `ethtool`
* **🛠️ 安装维护**: eMMC 安装 · 固件升级 · 备份与恢复工具 · 关机入口

<br>

## 🌐 网络拓扑 (Network)

> 💡 **适用场景**：典型的有线旁路由环境（由主路由负责拨号和 DHCP 服务）。

| 设备角色 | IP 地址分配 | 网关与 DNS 设置 |
| :--- | :--- | :--- |
| **主路由** | `192.168.2.1` | - |
| **N1 (旁路由)** | `192.168.2.2` | 指向主路由 (`192.168.2.1`) |
| **客户端设备** | 由主路由分配 | 指向 N1 (`192.168.2.2`) |

**首次连接指引**：
请确保配置用电脑与 N1 处于 `192.168.2.x` 这一同一网段。若当前处于其他网段，请先临时将电脑修改为该网段 IP。成功登录 LuCI 后，即可根据您真实的局域网环境修改 N1 的 IP、网关与 DNS。

<br>

## ⚡ 刷入 eMMC (Installation)

> ⚠️ **高危操作提醒**：安装将重新分区并**彻底清除 eMMC 中的原有系统、配置和数据**，请务必提前备份！安装使用固件的出厂内容，不会继承 U 盘上的任何配置或后续安装的软件。默认保留现有底层引导。

1. **准备镜像**：下载固件及 `SHA256SUMS`，校验 `.img.gz` 文件完整性。
2. **U盘引导**：将镜像写入 U 盘，从 U 盘启动 N1 并确认系统运行正常。（*注：设备需已具备 U 盘启动条件；原厂系统首次使用需先完成引导准备*）。
3. **执行脚本**：通过 SSH 登录 N1，执行以下安装命令：
   
```bash
   ssh root@192.168.2.2
   emmc
