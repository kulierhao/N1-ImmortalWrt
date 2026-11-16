# N1 ImmortalWrt Native

面向斐讯 N1 的 ImmortalWrt 原生风格适配固件。复用成熟的引导、内核与镜像打包方案，精简额外界面；这是个人维护的适配版，并非官方 N1 固件。

**当前为 v0.1 候选构建配置，尚未完成首次 Actions 构建和 N1 实机验收。**

| 组件 | 选择 |
| --- | --- |
| 系统 | ImmortalWrt 25.12.2，官方 armsr/armv8 ImageBuilder |
| 内核 | Flippy `6.12.117-flippy-95+o`，保留真实版本标识 |
| 镜像打包 | Flippy openwrt_packit，固定提交与 N1 专用入口 |
| 管理界面 | 原有 LuCI + Argon 3.1.4，保留 Bootstrap 可选 |
| 代理 | HomeProxy + sing-box 1.12.25-r1 |
| 其他 | 中文 LuCI/终端、CoreMark、htop、tcpdump、ethtool 和安装恢复工具 |
| CPU 默认 | schedutil，1000000–1512000 kHz；不是锁频或超频 |
| SSH | 恢复所选发行版原有横幅、shell 和登录配置，移除额外状态展示 |
| Logo 灯 | 内核设备树默认亮；正常启动到 rc.local 后熄灭；不是代理连通性指示灯 |
| 宝盒 | 不安装 LuCI 插件；保留经过固定版本审查的安装、备份、恢复脚本 |

## 手动构建

打开 **Actions → Build N1 ImmortalWrt Native → Run workflow → main**。

只有 `workflow_dispatch`：推送代码、建仓库或定时任务均不会触发构建。本项目不自动发布 Release，也不操作你的 N1。

完成后下载该次运行的 `n1-native-…` Artifact。固件位于 `release/`，附带 `SHA256SUMS`；审计记录标明静态检查与实机测试的区别。若构建失败，Artifact 可能只有诊断记录，不能当固件刷入。

发布版软件源中的包可能更新；关键版本不匹配时构建会停止，而不是静默换版。每次记录完整 manifest 和实际软件包校验值，不宣称逐字节可重复。

## 首次测试

先在电脑上校验 `.img.gz`，写入 U 盘启动；不要直接覆盖现用 eMMC。

默认管理地址 `192.168.2.2`、上游 `192.168.2.1`，DHCP 服务关闭。测试时避免与正在使用的同地址设备同时接入。HomeProxy 不内置订阅或节点，用户自行配置。首次进入后设置管理员密码。

先确认 LuCI/SSH、温度频率、网络、DNS、代理、重启、灯光正常，再考虑安装。

## eMMC 安装与维护

从本固件的 U 盘系统启动后，通过 SSH 执行：

```sh
n1-install
```

该命令检查 N1 型号、USB 根分区和唯一 eMMC，要求输入 `ERASE`，然后固定选择 N1 和 Btrfs，调用固定版本的 Flippy 安装脚本。**将清除 eMMC 原系统数据；首次尚待实机验证。** 默认保留现有 eMMC 底层引导。

普通安装会继承 U 盘的密码和配置。这是当前系统迁移，不是初始化遗漏。

若希望安装后回到本固件出厂配置、重新设置密码：

```sh
n1-install --fresh
```

此模式使用只读出厂 `/etc` 快照，不复制 U 盘用户密码、配置或 root 私有历史；安装器仍会生成 eMMC 对应的 UUID/fstab。管理员密码需重新设置。

通常无需重刷底层引导。确需在安装时写入随附的 N1 厂商引导，可显式增加 `--vendor-bootloader`，它会要求同一次清除确认并先备份现有引导区。当前 Flippy 与旧固定 Ophub 的两份 N1 引导候选文件逐字节相同；不能把重写同一文件当成更换了一套不同引导。

首次扩容、安装和升级脚本中的 Docker/AdGuardHome 附加配置均已去掉。保留分区、系统复制、UUID/fstab 与快照流程。

LuCI 的“系统 → 关机”提供关机入口。N1 关机后可能仍有供电，需确认系统停止后再断电。

本版本保留 `openwrt-backup`、`openwrt-update-amlogic` 和 Btrfs firstboot 恢复底层。备份仍沿用原清单并包括 HomeProxy 用户数据。升级与恢复必须另行实测；不能将通用 LuCI sysupgrade 当作已经支持的升级方式。当前最保守的恢复途径是保留可用 U 盘与旧固件。

## 温度、频率与 SSH 的依赖

ImmortalWrt LuCI 状态页 → 原生 RPC `getCPUInfo` → `autocore` 的 `/sbin/cpuinfo` → CPUFreq/thermal sysfs。

armsr 下 CPU 温度与频率由 cpuinfo 合并输出；`/sbin/tempinfo` 并非这个目标必须安装的文件。Ophub 的 SSH 扩展来自 `/etc/profile.d/30-sysinfo.sh`。本项目移除该扩展，保留原生 LuCI/RPC/cpuinfo，并在打包后逐字节校验恢复的文件。温度驱动和内核温控不删除。

## 来源与范围

- 系统：https://github.com/immortalwrt/immortalwrt
- Flippy 内核源码：https://github.com/unifreq/linux-6.12.y
- Flippy 配套产物分发：https://github.com/ophub/kernel/releases/tag/kernel_flippy
- 镜像打包：https://github.com/unifreq/openwrt_packit
- 安装维护脚本：Flippy 仓库随附版本（与 Ophub 共享成果）
- Btrfs 恢复辅助程序：保留文件内 Ophub 来源与许可
- 本项目基于 spadesv/n1-openwrt-immortalwrt 的固定基线提交 `8b2062c4384be6e3e049e9d27a9744c64416d5a3` 定制。

保留上游许可证和必要来源信息。v0.1 保守保留底层维护依赖，不以极限精简为目标。软件包见 `config/common.packages` 与 `config/immortalwrt/packages.txt`，版本及 SHA256 见配置文件。

构建前检查、已知边界与引导比对见 [构建审查](docs/BUILD_REVIEW.md)。
