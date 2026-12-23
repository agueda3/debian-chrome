# debian-chrome

在 Debian 13 VPS 上运行带原生地址栏的中文 Chromium。用电脑或手机打开安装完成后显示的地址，登录后即可操作浏览器。网页请求默认从 VPS 发出，也可以选用 Cloudflare WARP 出口。支持本机与远程浏览器双向复制粘贴文字。

## 一键安装

在 Debian 13 的 SSH 终端中以 root 身份执行。命令先下载完整安装脚本，下载失败时不会运行。

```bash
curl -fsSL https://raw.githubusercontent.com/agueda3/debian-chrome/main/install.sh -o debian-chrome-install.sh && bash debian-chrome-install.sh
```

普通用户请将最后的 `bash` 换成 `sudo bash`。如果系统缺少 curl，先运行 `apt-get update && apt-get install -y curl ca-certificates`。安装脚本需要 root 权限，运行前可以[查看源码](install.sh)。

安装时按顺序选择五项，连续回车可使用默认值。

| 选项 | 默认值 | 其他选择 |
| --- | --- | --- |
| Chrome User-Agent | 1 · Windows | 2 · macOS，3 · Linux，4 · 原生 Chromium（不覆盖 UA） |
| 外部 TCP 端口 | 在 12000–59999 中随机选取空闲端口 | 手动指定，例如 `12345`。跳过占用或浏览器限制的端口 |
| SSL / HTTPS | Y · 开启 | n · 关闭，仅适用于受信网络。HTTP 会明文传输密码、画面和键盘输入 |
| Cloudflare WARP | N · 关闭 | y · 同意 Cloudflare 条款并启用浏览器专用出口 |
| 外部访问密码 | 回车生成 32 位随机十六进制密码 | 自己输入并确认，输入时不回显。建议至少 12 位 |

需要使用 systemd、支持非特权用户命名空间和 nftables 的 Debian 13 VPS。建议使用独立的 KVM 虚拟机，至少 2 GiB 内存、3 GiB 可用磁盘。无需提前安装桌面环境、Docker 或 Nginx。

安装后，在 VPS 的 SSH 终端输入 `debian-chrome` 即可进入[管理菜单](#管理菜单)，随时修改单项设置。

## 打开浏览器

1. 安装完成后会直接打印访问地址、账号 `chrome`、完整密码、UA、WARP 设置及 HTTPS 证书指纹。请妥善保存密码，不要分享终端截图。仅在云安全组和系统防火墙中向自己的 IP 放行选定的 TCP 端口，同时检查 IPv6 规则。脚本不会自动开放入站端口。
2. 在本地浏览器打开显示的地址，例如 `https://203.0.113.10:12345/`。默认使用自签名证书，首次访问会有警告。**先在证书详情里核对 SHA-256 指纹**，一致后再继续并输入账号密码。
3. 在画面内的 Chromium 地址栏输入网址，按回车访问。左侧小箭头可以选中远程地址栏、粘贴中文、发送回车和切换全屏。手机上选择「选中地址栏」，输入网址后点「粘贴到远端」，再从菜单点「回车」。

![登录后显示的远程 Chromium 窗口和左侧工具栏入口](docs/browser.png)

如果 VPS 位于 NAT 后面，自动识别的地址可能是内网 IP。请确认公网端口映射，使用公网地址连接，或安装时传入 `--host 公网IP`。这个参数影响显示的地址和自签名证书，服务仍在可用的 IPv4 和 IPv6 接口上监听。

## 直接复制粘贴

- **本机到远程**　在本机复制文字，点击远程地址栏或输入框，按 `Ctrl+V`。macOS 用 `⌘V`。
- **远程到本机**　在远程网页中选中文字，按 `Ctrl+C` 或 `⌘C`，看到「已复制到本机」后即可在本地粘贴。也可以使用左侧菜单的「复制到本机」。只选中文字不会改写本机剪贴板。
- 仅支持纯文本，包括中文和表情。快捷粘贴单次上限 120 KiB，不轮询本地剪贴板。请优先使用 HTTPS。遇到浏览器权限限制时，可从选中弹窗手动复制，或用「输入文字」面板粘贴。

## 可选的 Cloudflare WARP 出口

默认关闭。选择开启前请阅读 [Cloudflare 应用条款](https://www.cloudflare.com/application/terms/)。脚本使用 [Cloudflare 官方 Linux 软件源](https://pkg.cloudflareclient.com/) 及其[本地代理模式](https://developers.cloudflare.com/warp-client/warp-modes/)，在 Debian 13 的 amd64 或 arm64 系统上安装客户端。需要 VPS 允许 MASQUE 使用 UDP。

- Chromium 只使用 `127.0.0.1:40000` 上的 SOCKS5 代理，目标域名交由代理解析。此端口仅供本机使用，不要对外开放。SSH、网页入口和其他程序的默认路由保持不变。
- 浏览器账号的其他 IP 连接会被阻断，不支持代理转发的 UDP 流量也会被拦截。WARP 中断时浏览器无法联网，不会切换到 VPS 直连。部分依赖 WebRTC 或 UDP 的功能可能不可用。
- 安装时和浏览器服务启动前会通过代理访问 [Cloudflare 检测页](https://www.cloudflare.com/cdn-cgi/trace)，仅在返回 `warp=on` 或 `warp=plus` 后放行。连接失败可用 `warp-cli status` 和 `debian-chrome warp-status` 排查，再执行 `debian-chrome restart`。
- 若机器已有 Cloudflare 客户端，脚本仅复用已通过验证的本地 WARP 代理，不接管已有配置。通过菜单关闭 WARP 或卸载时，会停止并禁用由本项目安装的 WARP 服务，保留官方软件包、APT 源和注册信息。

## 管理菜单

在 VPS 上以 root 身份运行以下命令。普通用户请使用 `sudo debian-chrome`。

```bash
debian-chrome
```

菜单顶部显示当前地址、服务状态和各项设置，默认隐藏密码。输入数字并按回车即可操作。保存后自动回到菜单，无需重装。

| 编号 | 操作 | 生效方式 |
| --- | --- | --- |
| 1 | 修改浏览器 UA | 选择 Windows、macOS、Linux 或原生 Chromium，确认后重建浏览会话 |
| 2 | 修改访问端口 | 输入新端口，回车随机选择，输入 0 返回。记得调整防火墙和云安全组 |
| 3 | 修改访问密码 | 隐藏输入两次，直接回车生成随机密码。新密码会显示在终端 |
| 4 | 开启或关闭 HTTPS | 确认后使用新地址访问。首次开启会自动生成自签名证书 |
| 5 | 管理 WARP | 开启、重试、关闭或检查实际出口 |
| 6 | 查看地址和密码 | 显示完整凭据及 HTTPS 证书指纹 |
| 7 / 8 / 9 | 查看状态、启动或停止、重启 | 停止或重启会清空当前会话 |
| 10 | 一键更新 | 从 GitHub 获取最新版，保留配置、密码和证书。没有变化时不重启 |
| 11 | 一键卸载 | 输入 `uninstall` 确认永久删除，直接回车取消 |
| 0 | 退出菜单 | 正在运行的服务会继续运行 |

修改端口、密码或 HTTPS 只会重启网页入口，已有网页连接会断开。请使用新地址或新密码重新连接，远程标签页会保留到会话超时。若服务原先已停止，设置会在下次启动时生效。

修改 UA 或切换 WARP 需要重建浏览器，**请先保存当前工作**。首次开启 WARP 会安装所需的 Cloudflare 客户端及依赖。若验证失败，浏览器保持断网。进入菜单 5，选 1 重试，或选 2 明确切回 VPS 直连。

### 更新与卸载

**旧版菜单没有 10 和 11 时**，在 VPS 上以 root 身份运行下面的命令一次。适用于安装器已有 WARP 选项的版本，即使安装时没有启用 WARP 也能更新。请保留末尾的 `--update`，省略它会进入重装流程并重设密码。

```bash
curl -fsSL https://raw.githubusercontent.com/agueda3/debian-chrome/main/install.sh -o debian-chrome-install.sh && bash debian-chrome-install.sh --update
```

以后运行 `debian-chrome` 选 **10**，或直接执行 `debian-chrome update`。更新器通过 HTTPS 从 [GitHub main 分支](https://github.com/agueda3/debian-chrome/tree/main) 获取完整的 `install.sh`，核对文件大小、Git 对象编号、项目标识和 Bash 语法，再以 root 权限运行。请仅在信任该仓库时使用。GitHub API 限流时可稍后重试或使用上面的命令。

- 更新只替换项目程序及服务文件，保留 `/etc/debian-chrome/` 中的 UA、端口、访问地址、HTTPS、WARP、密码、证书及密钥。不会重新注册 WARP 或升级 APT 软件包。
- **请先保存当前工作。** 程序有变化时会重启正在运行的服务，清空临时标签页、登录状态和下载。已停止的服务保持停止。未发现变化或下载失败时不会打断会话。替换或启动检查失败时，更新器会尝试恢复旧程序，但无法恢复已关闭的标签页。
- 如暂时不能断开会话，可把命令末尾的 `--update` 改成 `--update-menu`，仅刷新菜单和相关脚本，不重启服务。之后可选 10 检查完整更新。
- 卸载选 **11**，或执行 `debian-chrome uninstall`。输入 `uninstall` 确认后会删除项目的服务、本地专用账号、网络规则、程序、配置、密码和证书。通过 APT 安装的依赖、WARP 软件包、软件源和注册信息会保留。

### 常用命令

| 命令 | 作用 |
| --- | --- |
| `debian-chrome` | 打开交互式管理菜单 |
| `debian-chrome ua` / `port` / `password` / `ssl` / `warp` | 直接进入对应设置，例如 `debian-chrome port` |
| `debian-chrome info` | 查看地址、密码、UA 和证书指纹 |
| `debian-chrome status` | 查看网页服务和浏览器的运行状态 |
| `debian-chrome warp-status` | 检查所配置的 WARP 出口能否通过 Cloudflare 验证 |
| `debian-chrome restart` | 结束当前会话并启动全新的浏览器 |
| `debian-chrome reset-password` | 生成新密码并重启网页入口，断开原有连接 |
| `debian-chrome stop` / `debian-chrome start` | 停止或启动两个服务 |
| `debian-chrome logs` | 查看系统记录的服务启停和故障状态 |
| `debian-chrome update` | 从 GitHub 更新，保留设置和凭据 |
| `debian-chrome uninstall` | 确认后删除本项目的服务、账号、配置、证书和网络规则，保留 APT 软件包 |

日常修改请使用管理菜单。**完整重装会清空会话并重设密码。** 自签名证书有效期为一年，证书到期前七天内或到期后重新开启 HTTPS 会生成新证书，请重新核对指纹。

下载脚本后可使用参数跳过交互。例如指定 Linux UA、端口 12345 和 HTTPS，其他参数使用默认值。

```bash
bash debian-chrome-install.sh --defaults --ua linux --port 12345 --ssl yes
```

可用参数为 `--ua windows|macos|linux|native`、`--port random|端口号`、`--ssl yes|no`、`--warp yes|no`、`--host IP` 和 `--defaults`。使用 `--defaults` 时自动生成密码。若要非交互式开启 WARP，请在阅读并同意 Cloudflare 条款后加上 `--warp yes --accept-warp-terms`。自定义密码只在交互终端输入，避免写入命令历史。

### Cloudflare 真人验证反复出现

1. 保存工作后，在管理菜单选 **1 → 4 → y**，让 Chromium 使用自身的 User-Agent。前三个选项都会改写 UA，包括 Linux。[Cloudflare 的浏览器兼容性说明](https://developers.cloudflare.com/cloudflare-challenges/reference/supported-browsers/)建议在排查时关闭 UA 覆盖。更新不会替你修改当前选择。
2. 在**远程 Chromium 的地址栏**打开 [Cloudflare 官方兼容性检查](https://debug.challenges.cloudflare.com/)。确认 Chromium 已通过 Debian APT 更新，站点允许 JavaScript 和 Cookie。验证过程中保持同一会话和网络出口。重建无痕会话会清空之前的 Cookie，网站可能再次要求验证。
3. 如果正在使用 WARP，可在菜单选 **5 → 3** 检查出口。只有愿意让网站看到 VPS 的直连 IP 时，才考虑关闭 WARP 后重新测试。WARP 连通不代表网站会放行。
4. 如果仍然循环，请记录页面显示的错误码和 Ray ID，联系网站管理员。参阅 [Cloudflare 验证循环排查](https://developers.cloudflare.com/cloudflare-challenges/troubleshooting/challenge-solve-issues/)。仅凭等待验证的画面无法确定原因。

## 隐私与使用范围

- **仅供个人使用。** 使用同一密码连接的设备共享同一个画面，可以读取和操作已登录的网页。HTTP Basic 登录信息可能被本地浏览器缓存，建议使用本地无痕窗口，用完后关闭所有相关窗口。
- 远程 Chromium 以无痕模式启动，使用独立的临时用户目录。关闭本地标签页后可短时间重连，全部客户端断开约 10 分钟后自动重建会话。关闭远程最后一个浏览器窗口或执行 `debian-chrome restart` 会提前重建。会话中的下载也会随之丢失。
- 本项目不记录浏览网址、按键、剪贴板内容或屏幕画面。HTTP 访问日志及浏览器和网关进程的标准输出、错误日志均关闭。服务启停及故障状态仍由 systemd 维护。脚本不会清除系统已有日志，也无法控制操作系统审计、VPS 服务商、Cloudflare、DNS 或网站自己的记录。
- 本地设备仍可能保留远程入口地址、认证缓存、剪贴板历史及终端输出。请使用本地无痕窗口并注意剪贴板同步。登录网站账号仍然会暴露身份。UA 跟随已安装 Chromium 的主版本，仅切换传统 User-Agent 字符串，系统平台、字体和 [Client Hints](https://developer.chrome.com/docs/privacy-security/user-agent-client-hints) 等信号仍可能显示 Linux。
- 可以访问 VPS 网络能够访问、且兼容 Chromium 的公网网站。站点本身的访问限制、DRM、验证码等仍然有效。远程画面支持鼠标、触摸和键盘，当前不转发声音、摄像头、麦克风或本地文件。
- 使用独立的低权限账号并保留 Chromium 沙箱。服务与宿主机共用内核，建议使用单独的 VPS，避免与敏感数据或管理服务混用。

## 架构与排查

`本地浏览器 → HTTPS / WSS → Python aiohttp → Unix 套接字 → TigerVNC + Openbox + Chromium`

noVNC、Chromium 和依赖通过 Debian APT 安装。登录保护覆盖客户端文件和 WebSocket。TigerVNC 只使用本机 Unix 套接字，无需开放 5900、6080 等端口。密码和证书保存在仅 root 可访问的 `/etc/debian-chrome/`，网页服务通过 systemd 凭据读取。

浏览器运行时使用独立的 `inet debian_chrome` nftables 表，仅限制 `dchrome` 账号的出站流量。直连模式允许向系统指定的 DNS 服务器查询，阻止通过回环接口和常见私网、链路本地网段访问内网服务或云元数据。WARP 模式仅允许连接指定的本地代理。手工清空防火墙规则或更换系统 DNS 后，执行 `debian-chrome restart` 重新加载。请及时安装 Debian 安全更新并重启服务以使用新版 Chromium。

- **连接超时**　先执行 `debian-chrome status` 和 `debian-chrome info` 核对地址、协议和端口，再检查云安全组、防火墙及 NAT 映射。
- **页面持续重连**　执行 `debian-chrome logs`，确认两项服务均已启动。使用代理时需要完整转发同源的 `/ws` WebSocket 请求，建议先用安装器给出的地址直连。
- **沙箱或 nftables 检查失败**　部分受限容器缺少内核能力。请使用支持用户命名空间和 nftables 的完整虚拟机，保留浏览器沙箱。

## 修改和测试

`src/` 包含安装逻辑、服务脚本和网页网关，`web/` 是客户端。修改源码后需要重新生成并一起提交独立的 `install.sh`。构建只需 Python 3，测试在 Debian 13 上使用 `python3-aiohttp` 和 `shellcheck`。

```bash
python3 build.py
python3 build.py --check
bash -n install.sh
shellcheck -x install.sh src/*.sh tests/*.sh
bash tests/options.sh
bash tests/settings.sh
bash tests/update.sh
python3 -m unittest discover -s tests -v
```

另有 [管理菜单集成测试](tests/menu-smoke.sh)，只用于临时虚拟机。它会更改密码和端口、切换 HTTP 与 HTTPS 并清空浏览会话。请勿在日常 VPS 上执行。
