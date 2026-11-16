# Phicomm N1 · ImmortalWrt

<p align="center">
  <img src="https://qna.smzdm.com/201805/03/5aeb02b7628e87053.jpg_e1080.jpg" alt="Phicomm N1" width="360">
</p>

基于 ImmortalWrt 稳定版，采用 Flippy 内核与镜像打包方案，为斐讯 N1 定制的单网口旁路由固件。

[📥 下载固件](https://github.com/spadesv/N1-ImmortalWrt/releases)

<table width="100%">
  <thead>
    <tr>
      <th colspan="2" align="left">📦 固件信息</th>
      <th colspan="2" align="left">🔑 登录信息</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>系统</td>
      <td>ImmortalWrt 25.12.2</td>
      <td>管理页面</td>
      <td><a href="http://192.168.2.2">192.168.2.2</a></td>
    </tr>
    <tr>
      <td>内核</td>
      <td>6.12.117-flippy-95+o</td>
      <td>用户名</td>
      <td><code>root</code></td>
    </tr>
    <tr>
      <td>主题</td>
      <td>Carbon（构建时最新稳定版，Bootstrap 备用）</td>
      <td>默认密码</td>
      <td>空，首次登录后设置。</td>
    </tr>
  </tbody>
</table>

*以上为项目已审查基线版本；以后每次手动构建会选择当前 25.12.x 正式维护版及兼容的最新组件。实际固件版本以 Actions 构建记录、`resolved-upstreams.json` 和软件包清单为准。*

## 🧩 内置组件

| 用途 | 组件 |
| --- | --- |
| 代理管理 | HomeProxy 26.298.29275~c84adb9 |
| 代理核心 | sing-box 1.12.25-r1 |
| 系统管理 | 防火墙 · 软件包管理 · ttyd 网页终端 |
| 诊断工具 | iperf3 · mtr · CoreMark · htop · tcpdump · ethtool |
| 安装维护 | eMMC 安装 · 固件升级 · 备份与恢复工具 · 关机入口 |

**主题更新：** Carbon 内置作者原生的「系统 → Carbon 主题 → 检查更新 / 一键升级」。首次构建只锁定下载 APK 的版本、哈希与签名；设备安装后不会在 `/etc/apk/world` 固定 Carbon 版本，作者的更新器使用包内独立公钥验签，不要求额外导入系统 APK 信任公钥。保留配置升级时，如果你曾自行更新 Carbon 而新固件所附主题反而更旧，升级会在格式化备用系统分区前拒绝继续，提示重新构建新固件。

## 🌐 网络环境

适用于有线旁路由环境，主路由负责拨号和 DHCP。

| 设备 | 默认地址 |
| --- | --- |
| 主路由 | `192.168.2.1` |
| N1 旁路由 | `192.168.2.2` |

默认网关和上游 DNS 为 `192.168.2.1`。需要经过 N1 的设备，将 IPv4 网关和 DNS 设为 `192.168.2.2`。

首次连接时，电脑需与 N1 处于同一网段。使用其他网段时，先临时将电脑设为同网段地址，登录 LuCI 后修改 N1 的地址、网关和 DNS。

## 🚀 安装到 eMMC

**安装会重新分区，清除 eMMC 中的原有系统、配置和数据，请提前备份。**

安装使用固件出厂内容，不继承 U 盘上的密码、订阅、配置或后装软件，默认保留现有底层引导。请保留可用的启动 U 盘。

1. 下载固件及 `SHA256SUMS`，校验 `.img.gz` 文件。
2. 将镜像写入 U 盘，从 U 盘启动 N1，确认系统正常。设备需已具备 U 盘启动条件；原厂系统首次使用时，需先完成相应引导准备。
3. SSH 登录 N1，执行安装命令：

    ```sh
    ssh root@192.168.2.2
    emmc
    ```

4. 核对目标设备，输入 `yes`，等待安装完成。
5. 正常关机，断电并移除 U 盘，再上电从 eMMC 启动。
6. 首次登录 eMMC 系统后，重新设置密码及所需配置。

无需选择机型和文件系统：引导分区 `EMMC_BOOT` 使用 FAT32，系统分区 `EMMC_ROOTFS1`、`EMMC_ROOTFS2` 和数据分区 `EMMC_SHARED` 均使用 Btrfs。

## 🔄 固件升级

升级前请备份配置，并保留可用的启动 U 盘。升级期间保持网络和供电正常。

**自主更新步骤：** 打开仓库 Actions → `N1-ImmortalWrt` → `Run workflow`，保持 `publish=false`，手动构建并下载成功生成的 `.img.gz` 与 `SHA256SUMS`。构建会检查最新 **ImmortalWrt 25.12.x 正式维护版**、最新 **Flippy 6.12 内核**、最新 Flippy `master` 打包工具提交和签名验证的稳定 Carbon APK；HomeProxy / sing-box 从该 ImmortalWrt 固件所使用的官方软件源解析，不采用外部 `latest` 二进制。具体版本和校验值保存在构建附件中。上游变化若不兼容项目适配，构建会失败，不能把失败产物用于升级。

从 eMMC 启动后，打开 **系统 → 备份/升级**，使用保留原版 LuCI 风格的统一页面上传本项目新版本的 `.img.gz` 固件，校验通过后确认升级，等待设备自动重启。固件升级使用 N1 双根分区程序，不调用原版 `sysupgrade`。该页面的备份/恢复功能操作的是 **N1 配置归档**，不是整块 eMMC 固件镜像。

默认保留软件、配置和密码。额外安装的软件会先检查兼容性并恢复安装，无法恢复时中止升级；`EMMC_SHARED` 中的个人数据保留。

取消勾选“保留软件和配置”后，恢复新固件默认设置，使用 `192.168.2.2` 重新连接并设置密码。

## 🙏 致谢

[OpenWrt / LuCI](https://github.com/openwrt/openwrt) · [ImmortalWrt](https://github.com/immortalwrt/immortalwrt) · [Flippy](https://github.com/unifreq/openwrt_packit) · [ophub](https://github.com/ophub/amlogic-s9xxx-openwrt) · [HomeProxy](https://github.com/immortalwrt/homeproxy) · [sing-box](https://github.com/SagerNet/sing-box) · [Carbon](https://github.com/mrjoechen/luci-theme-carbon)

由 **SpadesV** 集成与维护，非 ImmortalWrt 官方发布的 N1 固件。项目自有脚本采用 [GPL-2.0-only](LICENSE)，第三方组件适用各自许可证。
