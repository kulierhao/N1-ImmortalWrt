<div align="center">
  <img src="https://qna.smzdm.com/201805/03/5aeb02b7628e87053.jpg_e1080.jpg" alt="Phicomm N1" width="320">
  <h1>Phicomm N1 · ImmortalWrt</h1>
  <p>基于 ImmortalWrt 稳定版与 Flippy 内核构建，专为斐讯 N1 定制的纯净单网口旁路由固件。</p>
  <p>
    <a href="https://github.com/spadesv/N1-ImmortalWrt/releases">
      <img src="https://img.shields.io/badge/下载固件-Releases-18181b?style=flat-square&logo=github&logoColor=white" alt="下载固件">
    </a>
  </p>
</div>

<table width="100%">
  <thead>
    <tr>
      <th colspan="2" align="left">固件环境</th>
      <th colspan="2" align="left">登录与网络拓扑</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="14%"><b>系统版本</b></td>
      <td width="36%">ImmortalWrt 25.12.2</td>
      <td width="14%"><b>管理页面</b></td>
      <td width="36%"><a href="http://192.168.2.2">192.168.2.2</a></td>
    </tr>
    <tr>
      <td><b>内核版本</b></td>
      <td>6.12.117-flippy-95+o</td>
      <td><b>登录凭据</b></td>
      <td>用户名 <code>root</code> · 默认密码 <code>空</code>（直接登录）</td>
    </tr>
    <tr>
      <td><b>默认主题</b></td>
      <td>Carbon 1.1.6-r1（很漂亮的新主题）</td>
      <td><b>主路由地址</b></td>
      <td><code>192.168.2.1</code>（负责拨号与 DHCP）</td>
    </tr>
    <tr>
      <td><b>灯光控制</b></td>
      <td>系统启动完成后自动关灯</td>
      <td><b>客户端接入</b></td>
      <td>需经过 N1 的设备将网关和 DNS 设为 <code>192.168.2.2</code></td>
    </tr>
  </tbody>
</table>

<sub>注：首次连接时电脑需与 N1 处于同一网段；使用其他网段时，请先临时将电脑设为同网段地址，登录后台后修改 N1 的地址、网关和 DNS。</sub>

### 内置组件

<table width="100%">
  <thead>
    <tr>
      <th width="18%" align="left">用途</th>
      <th width="82%" align="left">组件</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>代理管理</b></td>
      <td>HomeProxy <code>26.298.29275~c84adb9</code></td>
    </tr>
    <tr>
      <td><b>代理核心</b></td>
      <td>sing-box <code>1.12.25-r1</code></td>
    </tr>
    <tr>
      <td><b>系统管理</b></td>
      <td>防火墙 · 软件包管理 · ttyd 网页终端 · autocore</td>
    </tr>
    <tr>
      <td><b>诊断工具</b></td>
      <td>iperf3 · mtr · CoreMark · htop · tcpdump · ethtool</td>
    </tr>
    <tr>
      <td><b>安装维护</b></td>
      <td>eMMC 安装 · 固件升级 · 备份与恢复 · 关机入口</td>
    </tr>
  </tbody>
</table>

### 安装到 eMMC

> **注意**：安装会重新分区并清除 eMMC 中的原有系统、配置和数据，请提前备份并保留可用的启动 U 盘。

1. 下载 `.img.gz` 固件及 `SHA256SUMS` 并校验文件完整性。
2. 将镜像写入 U 盘，插入 N1 **靠近 HDMI 的 USB 接口**通电启动。
3. 通过终端登录 SSH（直接登录），执行安装命令（**无需选择机型和文件系统**）：

   ```sh
   ssh root@192.168.2.2
   emmc
   ```

4. 核对目标设备后输入 `yes`，等待安装完成。
5. 正常关机，断电并拔出 U 盘，重新上电从 eMMC 启动（系统启动完成后指示灯自动熄灭）。

### 固件升级

打开 **系统 → 备份/升级**，上传本项目新版本的 `.img.gz` 固件（与写入 U 盘使用同一个文件），校验通过后确认升级，等待设备自动重启。

* **保留配置（默认）**：自动保留已安装的软件、配置、密码及共享分区中的个人数据。
* **恢复默认**：取消勾选“保留软件和配置”后将恢复新固件默认设置，重启后通过 `192.168.2.2` 重新连接。

---

<div align="center">
  <p>
    <a href="https://github.com/openwrt/openwrt">OpenWrt / LuCI</a> ·
    <a href="https://github.com/immortalwrt/immortalwrt">ImmortalWrt</a> ·
    <a href="https://github.com/unifreq/openwrt_packit">Flippy</a> ·
    <a href="https://github.com/ophub/amlogic-s9xxx-openwrt">ophub</a> ·
    <a href="https://github.com/immortalwrt/homeproxy">HomeProxy</a> ·
    <a href="https://github.com/SagerNet/sing-box">sing-box</a> ·
    <a href="https://github.com/mrjoechen/luci-theme-carbon">Carbon</a>
  </p>
  <p>
    <sub>由 <b>SpadesV</b> 集成与维护，非 ImmortalWrt 官方发布的 N1 固件。项目自有脚本采用 <a href="LICENSE">GPL-2.0-only</a>，第三方组件适用各自许可证。</sub>
  </p>
</div>
