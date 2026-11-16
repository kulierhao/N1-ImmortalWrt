# 构建前审查与来源

本页记录构建配置的技术边界，不代表已经完成 Actions 构建或 N1 实机验收。

## 当前来源

- ImmortalWrt 25.12.2 官方 armsr/armv8 ImageBuilder，固定归档 SHA256。
- Flippy `unifreq/openwrt_packit`：`20b8de06f2bb54a4301d5188a99f7de7112d5544`。
- 内核 `6.12.117-flippy-95+o`：固定发布包 SHA256，并校验内部归档、配置、模块 vermagic、N1 DTB 与灯光默认值。
- F 大 README 明确允许采用 OpenWrt 官方 rootfs；原文的 armvirt 目标名称属于历史名称，项目使用当前 armsr/armv8 rootfs。
- 保留的 Btrfs `firstboot` 恢复辅助程序来自 Ophub `137f880c980fd53bb9a3cc8c43a5b59f28d6235c` 的 `make-openwrt/openwrt-files/common-files/sbin/firstboot`。它不是打包入口，保留文件中的许可与来源。

## 从以往问题形成的检查

| 问题 | 当前处理 |
| --- | --- |
| 非 root 解包后 CGI/init 所有者错误 | 重打 rootfs 时强制数值 uid/gid 0:0；最终镜像再次核验可执行权限与所有者 |
| Btrfs 系统缺目标端 mkfs/安装依赖 | 明确保留 btrfs-progs、dosfstools、e2fsprogs、pv、uuidgen、tar、磁盘工具；按真实可执行文件检查 |
| 根分区首次快照缺失 | 先完成默认配置与脚本定制，再建立只读 etc-000；成品挂载检查 |
| 通用 kmod 与盒子内核混用 | 装包阶段保持官方依赖求解；打包阶段替换为一套配套 Flippy 模块，禁用设备端 generic kmods feed |
| 主题版本、设置页冲突 | 固定 Argon 3.1.4-r1，不装旧的独立 argon-config；核对 manifest 和文件 |
| HomeProxy/核心接口变动 | 核对真实包版本和预设选项，版本漂移主动停止 |
| ImageBuilder 加密配置兼容性 | 使用最小宿主 crypto 配置；不关闭 APK 签名校验 |
| 泛用 armsr 没有 N1 网口绑定 | 首次预设明确建立 br-lan、eth0，保持单口 NAT、网关/DNS 和 DHCP 关闭 |
| 多份 IRQ 策略互相覆盖 | netifd 与 rc.local 统一调用平台脚本；沿用 Flippy 的 balethirq 配置，不另设激进 ring 策略 |
| SSH 状态移除误伤 LuCI | 不调用 Flippy 的横幅/补充文件整合；校验原生 rpcd、cpuinfo 和状态页哈希 |
| 默认注入 Docker/AdGuardHome | 不调用无关整合函数；清理首次扩容、安装与升级三个入口；成品再次扫描 |
| 新工具默认追逐内核最新版本 | 不使用自动选版入口；固定完整内核版本、提交和校验值 |
| 全局卸载 loop 设备 | 将打包清理限制在本次分配的挂载点和 loop 设备 |
| 模块工具缺动态库 | 明确保留 zlib，构建时通过 QEMU 执行 kmod/核心版本查询 |
| 恢复后的密码为何不重设 | 普通安装复制当前 etc；--fresh 才使用出厂快照；目录级测试验证密码、配置和 root 私有文件的区别 |

历史 Nikki 的 GEO 移动标签和 SAFE_PATHS 问题属于另一个 OpenWrt/Nikki 分支；本项目只用 HomeProxy，不携带 Nikki/GEO 下载代码，也不因此擅改 HomeProxy 资源机制。

## 保留的旁路由默认值

N1 192.168.2.2/24，上游网关/DNS 192.168.2.1；DHCPv4/v6、RA、NDP 通告关闭；IPv4 转发开启；all/default/LAN 的 ICMP redirects 关闭；仅对 LAN 源、目的非本地网段的流量做 MASQUERADE。沿用当前配置的软件 flow offloading 开、硬件关闭；FullCone 关闭。HomeProxy 使用大陆绕行、Redirect/TProxy；不包含私人订阅或节点。CPU schedutil，1000000–1512000 kHz。

## N1 引导核对

| 文件 | Flippy SHA256 | 与旧固定 Ophub 文件比对 |
| --- | --- | --- |
| u-boot-n1.bin | 5094d8144688c5fc20424497afb11b04187c9efdf8adf95cd2a9fbbd951b8cfc | 逐字节相同 |
| u-boot-2015-phicomm-n1.bin | e8a5d40e7bf76e3f5fcbdfc7f6e65ff1a57b302bcf174a116a2cb9322d88bef9 | 逐字节相同 |

对照的旧 Ophub u-boot 提交为 `5414c200034a7c3f7a4b7ac3964d921b9b79369b`。此比较仅说明仓库中的候选文件相同，不证明用户机器目前引导区内容相同。

本次 Flippy 提交没有 `with_fip/s905d/n1-u-boot.bin.sd.bin`。上游在文件存在时才执行对应写盘，缺少该可选文件不等于传统链式启动不可用。本固件 BOOT 使用 Flippy 配套 `u-boot.ext`；正常安装保留 eMMC 底层引导。`--vendor-bootloader` 是显式重写厂商引导的安装选项，不是换成另一份不同的“F 大主线引导”。不提供盲刷主线 FIP 的操作。

用户曾执行的 Armbian `-m/-a` 参数，应结合当时脚本版本解释，不能据模糊记忆推断目前引导版本。若要改变底层引导，先在 USB 测试成功后读取实机信息并保留独立引导备份。

## 验证范围

本地已检查固定源码补丁可应用、Shell/Python/JSON/JS 语法、仅手动工作流、真实内核内容，以及安装复制逻辑的迁移/出厂两种模式。没有调用写盘函数，也没有触发 GitHub Actions。

首次手动构建还会执行真实软件包求解、版本检查、成品只读挂载、模块与快照检查、QEMU 版本查询。通过后仍需 N1 USB 冷启动、网络与代理、LuCI、灯光、重启验收；随后才能判断 eMMC 安装和升级的实机表现。
