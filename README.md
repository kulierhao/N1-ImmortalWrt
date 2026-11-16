<div align="center">

# Phicomm N1 · ImmortalWrt

<p>
  <img src="https://qna.smzdm.com/201805/03/5aeb02b7628e87053.jpg_e1080.jpg" alt="Phicomm N1" width="280" style="border-radius: 12px; margin: 20px 0;">
</p>

<p>
  <b>专为斐讯 N1 定制的纯净单臂旁路由固件</b><br>
  <sub>基于 ImmortalWrt 稳定分支与 Flippy 内核方案构建</sub>
</p>

<p>
  <a href="https://github.com/spadesv/N1-ImmortalWrt/releases">
    <img src="https://img.shields.io/badge/下载固件-Releases-black?style=for-the-badge&logo=github" alt="Releases">
  </a>
</p>

---

</div>

### 规格与环境

| 属性 | 参数 | 属性 | 参数 |
| :--- | :--- | :--- | :--- |
| **系统** | ImmortalWrt 25.12.2 | **管理地址** | `192.168.2.2` |
| **内核** | 6.12.117-flippy-95+o | **登录凭据** | `root` / 默认无密码 |
| **主题** | Carbon 1.1.6-r1 | **代理核心** | HomeProxy + sing-box |

### 快速安装（写入 eMMC）

> 安装将格式化内置存储，请确认已备份关键数据并备妥恢复 U 盘。

```sh
# 1. 镜像写入 U 盘后，插入靠近 HDMI 的接口通电启动
# 2. 终端免密登录旁路由
ssh root@192.168.2.2

# 3. 执行专属安装向导（自动适配机型与文件系统）
emmc
```
确认设备后输入 `yes`。写入完成正常关机拔出 U 盘，重新开机即可（完全启动后指示灯自动熄灭）。

### 系统升级

登录 Web 后台，进入 **系统 → 备份与更新**：
* 上传本项目的 `.img.gz` 固件包（与 U 盘刷机包通用）
* 默认保留已安装软件包、个人配置及共享存储分区数据
* 校验后确认更新，系统将自动写入备用分区并重启接管

---

### 致谢与鸣谢

本项目受益于以下优秀的开源项目与维护者：

- [OpenWrt](https://github.com/openwrt/openwrt) / [LuCI](https://github.com/openwrt/luci)
- [ImmortalWrt](https://github.com/immortalwrt/immortalwrt)
- [Flippy (openwrt_packit)](https://github.com/unifreq/openwrt_packit)
- [ophub (amlogic-s9xxx-openwrt)](https://github.com/ophub/amlogic-s9xxx-openwrt)
- [HomeProxy](https://github.com/immortalwrt/homeproxy)
- [sing-box](https://github.com/SagerNet/sing-box)
- [luci-theme-carbon](https://github.com/mrjoechen/luci-theme-carbon)

<br>

<div align="center">
  <sub>Crafted & Maintained by <b>SpadesV</b> · Licensed under <a href="LICENSE">GPL-2.0-only</a></sub>
</div>
