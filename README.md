# N1 ImmortalWrt

适用于斐讯 N1 的个人固件，由 **SpadesV** 维护。

基于 ImmortalWrt 正式版，使用 Flippy 内核与打包工具，保留原生 SSH 界面和 LuCI 状态信息。

| 组件 | 版本 |
| --- | --- |
| ImmortalWrt | 25.12.2 |
| Flippy 内核 | 6.12.117-flippy-95+o |
| Argon | 3.1.4 |
| sing-box | 1.12.25-r1 |

包含 HomeProxy、中文 LuCI、网页终端及必要的诊断和恢复工具。不包含晶晨宝盒、Docker 或 AdGuardHome。

## 使用

管理地址：`192.168.2.2`；上游网关与 DNS：`192.168.2.1`。DHCP 关闭，首次登录后设置密码。HomeProxy 需自行配置订阅。

CPU 使用 schedutil，频率范围 1.0–1.512 GHz。白灯在启动时点亮，启动流程到达 rc.local 后熄灭。

当前为测试版：已通过构建检查及初步 U 盘启动、重启测试；eMMC 安装、恢复和升级尚未完成实机验收。

## 构建

在 **Actions → Build N1 ImmortalWrt Native → Run workflow** 手动启动。

下载构建产物，按 `SHA256SUMS` 校验 `release/` 中的镜像后写入 U 盘。失败构建的产物可能只有日志。代码推送不会自动构建或发布。

## 安装

先从 U 盘启动并完成测试，再通过 SSH 安装：

```sh
n1-install
```

**安装会清除 eMMC 数据。** 默认迁移当前密码与配置，保留现有底层引导。

使用 `n1-install --fresh` 可安装出厂配置。`--vendor-bootloader` 会额外写入随附厂商引导，通常不需要。

保留可用的启动 U 盘和备份。当前不支持将 LuCI 通用 sysupgrade 视为已验证的升级方式。

## 项目结构

- `config/`：版本与软件包
- `files/`：系统配置和界面
- `scripts/`：构建与检查
- `tests/`：脚本测试
- `docs/`：技术说明

详见 [技术说明](docs/NOTES.md)。

## 致谢

感谢 [ImmortalWrt](https://github.com/immortalwrt/immortalwrt)、[Flippy](https://github.com/unifreq/openwrt_packit)、[ophub](https://github.com/ophub/amlogic-s9xxx-openwrt) 及相关项目。保留上游许可与来源信息。本项目不是官方 N1 固件。
