# Phicomm N1 · ImmortalWrt

**纯粹 · 克制 · 专为斐讯 N1 打造的原生级单臂旁路由固件**

![Phicomm N1](https://qna.smzdm.com/201805/03/5aeb02b7628e87053.jpg_e1080.jpg)

![ImmortalWrt](https://img.shields.io/badge/ImmortalWrt-25.12.2-18181b?style=flat-square) ![Kernel](https://img.shields.io/badge/Kernel-6.12.117--flippy--95%2Bo-18181b?style=flat-square) ![Theme](https://img.shields.io/badge/Theme-Carbon_1.1.6--r1-2563eb?style=flat-square) ![Proxy](https://img.shields.io/badge/HomeProxy-sing--box-18181b?style=flat-square)

[**📥 下载最新固件 Releases ↗**](../../releases)

---

## 固件规格

专为 **Phicomm N1（Amlogic S905D）** 定制的单网口旁路由系统。剔除 Docker、Samba、拨号组件与多设备冗余脚本，仅保留核心网络转发与代理分流能力，并将配置备份与双分区升级无缝融入原版 LuCI 界面。

| 项目 | 版本与特性 |
| :--- | :--- |
| **系统源码** | `ImmortalWrt 25.12.2` (`armsr/armv8` · `aarch64_generic`) |
| **内核版本** | `6.12.117-flippy-95+o` |
| **默认主题** | `Carbon 1.1.6-r1`（很漂亮的新主题） |
| **代理插件** | `HomeProxy 26.298.29275~c84adb9` |
| **代理核心** | `sing-box 1.12.25-r1` |
| **系统工具** | `autocore-arm` · `coremark` |
| **灯光控制** | 系统启动完成后自动关灯（夜间无光污染） |

## 网络拓扑与登录凭证

固件默认按家庭单臂旁路由拓扑预置，开机即用，不干扰主路由正常的拨号与 DHCP 分配。

| 配置项 | 默认参数 |
| :--- | :--- |
| **管理地址** | `http://192.168.2.2`（`255.255.255.0`） |
| **主路由网关** | `192.168.2.1` |
| **默认 DNS** | `192.168.2.1` |
| **DHCP 服务** | `已关闭`（禁用 DHCPv4 / DHCPv6 / RA / NDP） |
| **登录账号** | `root` |
| **默认密码** | `空`（直接登录） |

> **接入说明**：主路由保持正常拨号与开启 DHCP；需要走代理的设备，将网络设置中的 **网关** 与 **DNS** 手动指向 `192.168.2.2` 即可。

## 首次安装（写入 eMMC）

本固件内置专属的 `emmc` 刷写程序，**无需选择机型和文件系统**，一键将出厂纯净系统写入内置存储：

1. **写入启动盘**：使用写盘工具将 `.img.gz` 固件刷入 U 盘，插入靠近 HDMI 的 USB 接口通电启动。
2. **连接 SSH**：电脑连接至 `192.168.2.x` 网段，终端执行 `ssh root@192.168.2.2` 直接登录。
3. **一键刷入 eMMC**：在终端输入以下命令，并根据提示输入 `yes` 确认：
   ```sh
   emmc
   ```
4. **拔盘启动**：等待刷写完成，执行 `poweroff` 关机，拔掉 U 盘重新通电，即可从内置 eMMC 启动。

## 固件升级

从 eMMC 启动后，打开 **系统 → 备份/升级**，上传本项目新版本的 `.img.gz` 固件，校验通过后确认升级，等待设备自动重启。

## 致谢

**OpenWrt / LuCI · ImmortalWrt · Flippy · ophub · HomeProxy · sing-box · Carbon**

由 SpadesV 集成与维护，非 ImmortalWrt 官方发布的 N1 固件。项目自有脚本采用 GPL-2.0-only，第三方组件适用各自许可证。
