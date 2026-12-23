# debian-chrome

在 Debian 13 VPS 上运行带原生地址栏的中文 Chromium。用电脑或手机打开安装完成后显示的地址，登录后即可操作浏览器。网页请求从 VPS 发出，本地浏览器负责显示画面和传递输入。

## 一键安装

在 Debian 13 的 SSH 终端中以 root 身份执行。命令先下载完整安装脚本，下载失败时不会运行。

```bash
curl -fsSL https://raw.githubusercontent.com/agueda3/debian-chrome/main/install.sh -o debian-chrome-install.sh && bash debian-chrome-install.sh
```

普通用户请将最后的 `bash` 换成 `sudo bash`。如果系统缺少 curl，先运行 `apt-get update && apt-get install -y curl ca-certificates`。安装脚本需要 root 权限，运行前可以[查看源码](install.sh)。

安装时按顺序选择三项，连续回车可使用默认值。

| 选项 | 默认值 | 其他选择 |
| --- | --- | --- |
| Chrome User-Agent | 1 · Windows | 2 · macOS，3 · Linux |
| 外部 TCP 端口 | 在 12000–59999 中随机选取空闲端口 | 手动指定，例如 `12345`。跳过占用或浏览器限制的端口 |
| SSL / HTTPS | Y · 开启 | n · 关闭，仅适用于受信网络。HTTP 会明文传输密码、画面和键盘输入 |

需要使用 systemd、支持非特权用户命名空间和 nftables 的 Debian 13 VPS。建议使用独立的 KVM 虚拟机，至少 2 GiB 内存、3 GiB 可用磁盘。无需提前安装桌面环境、Docker 或 Nginx。

## 打开浏览器

1. 记下终端输出的访问地址、账号 `chrome`、随机密码和证书 SHA-256 指纹。只在云安全组和系统防火墙中向自己的 IP 放行选定的 TCP 端口，同时检查 IPv6 规则。脚本不会自动开放入站端口。
2. 在本地浏览器打开显示的地址，例如 `https://203.0.113.10:12345/`。默认使用自签名证书，首次访问会有警告。**先在证书详情里核对 SHA-256 指纹**，一致后再继续并输入账号密码。
3. 在画面内的 Chromium 地址栏输入网址，按回车访问。左侧小箭头可以选中远程地址栏、粘贴中文、发送回车和切换全屏。手机上选择「选中地址栏」，输入网址后点「粘贴到远端」，再从菜单点「回车」。

![登录后显示的远程 Chromium 窗口和左侧工具栏入口](docs/browser.png)

如果 VPS 位于 NAT 后面，自动识别的地址可能是内网 IP。请确认公网端口映射，使用公网地址连接，或安装时传入 `--host 公网IP`。这个参数影响显示的地址和自签名证书，服务仍在可用的 IPv4 和 IPv6 接口上监听。

## 管理

以下命令以 root 身份运行。普通用户请在命令前加 `sudo`。

| 命令 | 作用 |
| --- | --- |
| `debian-chrome info` | 查看地址、密码、UA 和证书指纹 |
| `debian-chrome status` | 查看网页服务和浏览器的运行状态 |
| `debian-chrome restart` | 结束当前会话并启动全新的浏览器 |
| `debian-chrome reset-password` | 生成新密码并重启，断开原有连接 |
| `debian-chrome stop` / `debian-chrome start` | 停止或启动两个服务 |
| `debian-chrome logs` | 查看最近 80 行服务日志 |
| `debian-chrome uninstall` | 确认后删除本项目的服务、账号、配置、证书和网络规则，保留 APT 软件包 |

再次执行安装命令可以更换 UA、端口或 HTTPS 设置，也可以更新程序。重装会清空浏览会话并保留登录密码。如果曾经使用明文 HTTP，重新启用 HTTPS 后建议立即重置密码。证书有效期为一年，证书到期前七天内或到期后重新安装会生成新证书。主机 IP 变更时也会重新签发，请重新核对指纹。

下载脚本后可使用参数跳过交互。例如指定 Linux UA、端口 12345 和 HTTPS，其他参数使用默认值。

```bash
bash debian-chrome-install.sh --defaults --ua linux --port 12345 --ssl yes
```

可用参数为 `--ua windows|macos|linux`、`--port random|端口号`、`--ssl yes|no`、`--host IP` 和 `--defaults`。省略 `--defaults` 时，会询问未指定的前三项。

## 隐私与使用范围

- **仅供个人使用。** 使用同一密码连接的设备共享同一个画面，可以读取和操作已登录的网页。HTTP Basic 登录信息可能被本地浏览器缓存，建议使用本地无痕窗口，用完后关闭所有相关窗口。
- 远程 Chromium 以无痕模式启动，使用独立的临时用户目录。关闭本地标签页后可短时间重连，全部客户端断开约 10 分钟后自动重建会话。关闭远程最后一个浏览器窗口或执行 `debian-chrome restart` 会提前重建。会话中的下载也会随之丢失。
- 访问的网站通常看到 VPS 的出口 IP。VPS 服务商、DNS 服务及网站仍可能保留记录，登录账号也可能暴露身份。UA 跟随已安装 Chromium 的主版本，仅切换传统 User-Agent 字符串，系统平台、字体和 [Client Hints](https://developer.chrome.com/docs/privacy-security/user-agent-client-hints) 等信号仍可能显示 Linux。
- 可以访问 VPS 网络能够访问、且兼容 Chromium 的公网网站。站点本身的访问限制、DRM、验证码等仍然有效。远程画面支持鼠标、触摸和键盘，当前不转发声音、摄像头、麦克风或本地文件。
- 使用独立的低权限账号并保留 Chromium 沙箱。服务与宿主机共用内核，建议使用单独的 VPS，避免与敏感数据或管理服务混用。

## 架构与排查

`本地浏览器 → HTTPS / WSS → Python aiohttp → Unix 套接字 → TigerVNC + Openbox + Chromium`

noVNC、Chromium 和依赖通过 Debian APT 安装。登录保护覆盖客户端文件和 WebSocket。TigerVNC 只使用本机 Unix 套接字，无需开放 5900、6080 等端口。密码和证书保存在仅 root 可访问的 `/etc/debian-chrome/`，网页服务通过 systemd 凭据读取。

浏览器运行时使用独立的 `inet debian_chrome` nftables 表，仅限制 `dchrome` 账号的出站流量。允许向系统指定的 DNS 服务器查询，阻止通过回环接口和常见私网、链路本地网段访问内网服务或云元数据。手工清空防火墙规则或更换系统 DNS 后，执行 `debian-chrome restart` 重新加载。请及时安装 Debian 安全更新并重启服务以使用新版 Chromium。

- **连接超时**　先执行 `debian-chrome status` 和 `debian-chrome info` 核对地址、协议和端口，再检查云安全组、防火墙及 NAT 映射。
- **页面持续重连**　执行 `debian-chrome logs`，确认两项服务均已启动。使用代理时需要完整转发同源的 `/ws` WebSocket 请求，建议先用安装器给出的地址直连。
- **沙箱或 nftables 检查失败**　部分受限容器缺少内核能力。请使用支持用户命名空间和 nftables 的完整虚拟机，保留浏览器沙箱。

## 修改和测试

`src/` 包含安装逻辑、服务脚本和网页网关，`web/` 是客户端。修改源码后需要重新生成并一起提交独立的 `install.sh`。构建只需 Python 3，测试在 Debian 13 上使用 `python3-aiohttp` 和 `shellcheck`。

```bash
python3 build.py
python3 build.py --check
bash -n install.sh
shellcheck install.sh src/*.sh tests/options.sh
bash tests/options.sh
python3 -m unittest discover -s tests -v
```
