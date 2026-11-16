# Phicomm N1 · ImmortalWrt

<p align="center">
  <img src="https://qna.smzdm.com/201805/03/5aeb02b7628e87053.jpg_e1080.jpg" alt="Phicomm N1" width="360">
</p>

基于 ImmortalWrt 稳定版，采用 Flippy 内核与镜像打包方案，为斐讯 N1 定制的单网口旁路由固件。

[下载构建产物](https://github.com/spadesv/n1-immortalwrt-native/actions)

> 当前为测试版，正在进行实机验收。eMMC 安装、恢复与升级尚未完成验证。

## 📦 固件信息

| 项目 | 配置 |
| --- | --- |
| 系统 | ImmortalWrt 25.12.2 |
| 内核 | 6.12.117-flippy-95+o |
| 管理界面 | Argon 3.1.4-r1 |
| 代理管理 | HomeProxy 26.298.29275~c84adb9 |
| 代理核心 | sing-box 1.12.25-r1 |
| 管理地址 | http://192.168.2.2 |
| 默认用户名 | root |
| 默认密码 | 无（空密码），首次登录后设置 |

## 🌐 网络环境

按主路由 `192.168.2.1`、N1 旁路由 `192.168.2.2` 预置。主路由负责拨号和 DHCP；需要代理的设备将 IPv4 网关和 DNS 指向 N1。其他网段请先调整地址，避免地址冲突。

仅用于有线旁路由，不集成 Docker 或 AdGuardHome，不预置 PPPoE 拨号、Wi-Fi 接入等功能。HomeProxy 不包含订阅或节点。

默认关闭 DHCPv4 / DHCPv6 / RA / NDP、FullCone 和硬件流量卸载，开启软件流量卸载，保留 DNS、防火墙、IPv4 转发与单网口回程 NAT。

CPU 使用 schedutil，范围 1.0–1.512 GHz。白灯在启动时点亮，启动流程到达 rc.local 后熄灭。

## 🧩 内置组件

- [HomeProxy](https://github.com/immortalwrt/homeproxy)
- [Argon](https://github.com/jerrykuku/luci-theme-argon)
- LuCI 防火墙、软件包管理和 ttyd 网页终端
- CoreMark、htop、tcpdump、ethtool 及存储维护工具
- SSH 安装、备份与恢复工具；LuCI 关机入口

保留 ImmortalWrt 原生 SSH 欢迎界面及 LuCI 温度、频率显示，不集成晶晨宝盒。

## 🚀 安装到 eMMC

**当前仅建议 U 盘测试。以下为安装流程说明，不代表 eMMC 验收已完成。安装会重新分区并清除 eMMC 数据，请提前备份。**

1. 下载 Actions 构建产物并解压 ZIP，按 `SHA256SUMS` 校验 `release/` 中的 `.img.gz`。
2. 将镜像写入 U 盘，从 U 盘启动 N1，完成系统检查。
3. SSH 登录并执行安装命令：

```sh
ssh root@192.168.2.2
n1-install
```

4. 核对提示后输入 `ERASE`。脚本固定选择 N1 和 Btrfs，无需选择机型或共享分区类型，不安装 Docker 或 AdGuardHome。默认保留现有底层引导。
5. 安装成功后正常关机，断电并移除 U 盘，再上电验证 eMMC 启动。

| 命令 | 配置处理 |
| --- | --- |
| `n1-install` | 迁移 U 盘当前密码与配置 |
| `n1-install --fresh` | 使用出厂配置，root 密码恢复为空 |

`--vendor-bootloader` 会额外写入随附厂商引导，通常无需使用。保留可用启动 U 盘与独立备份。安装会清除全部 eMMC 分区数据，包括共享分区。

升级和恢复工具仍需实测，不使用 LuCI 通用 sysupgrade 升级此镜像。

## 🔧 手动构建

打开 **Actions → Build N1 ImmortalWrt Native → Run workflow → main**。

代码推送不会自动构建或发布。失败构建的产物可能只有日志。版本与软件包配置位于 `config/`，技术说明见 [docs/NOTES.md](docs/NOTES.md)。

## 🙏 致谢

[ImmortalWrt](https://github.com/immortalwrt/immortalwrt) · [OpenWrt / LuCI](https://github.com/openwrt/luci) · [Flippy](https://github.com/unifreq/openwrt_packit) · [ophub](https://github.com/ophub/amlogic-s9xxx-openwrt) · [HomeProxy](https://github.com/immortalwrt/homeproxy) · [sing-box](https://github.com/SagerNet/sing-box) · [Argon](https://github.com/jerrykuku/luci-theme-argon)

由 **SpadesV** 集成与维护，非 ImmortalWrt 官方发布的 N1 固件。项目自有脚本采用 [GPL-2.0-only](LICENSE)，第三方组件适用各自许可证。
