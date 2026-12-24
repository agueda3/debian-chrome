# debian-chrome

在 Debian 13 VPS 上一键部署轻量云桌面。新装默认使用 **Google Chrome 官方稳定版**，也可选择 Chromium 或同时使用两款浏览器。电脑或手机登录后，还能使用本机终端、Mousepad 文本编辑器和选装的 Telegram Desktop。浏览器默认通过 VPS 直连，可选 Cloudflare WARP。

**仅供个人使用。** 所有登录设备共享同一个桌面和已登录的应用。SSH 终端默认使用普通账号。**直登 root 或免密 `sudo su` 都会让任何能登录桌面的人取得整台 VPS 的 root 权限。** 请使用独立强密码、HTTPS 和 IP 白名单。

## 一键安装

需要以 systemd 启动、支持非特权用户命名空间和 nftables 的 Debian 13 VPS。请确认已有 Debian 的 `openssh-server` 和 `openssh-client`。建议使用独立的 KVM 虚拟机，至少 2 GiB 内存、3 GiB 可用磁盘，另为应用和个人资料预留空间。无需预装桌面、Docker 或 Nginx。

在 VPS 的 **SSH 终端**以 root 身份执行。命令先下载完整的[安装脚本](install.sh)，下载失败时不会运行。已有安装请看[更新与卸载](#更新与卸载)，直接重装会重设密码。

```bash
curl -fsSL https://raw.githubusercontent.com/agueda3/debian-chrome/main/install.sh -o debian-chrome-install.sh && bash debian-chrome-install.sh
```

普通用户请将最后的 `bash` 换成 `sudo bash`。若系统缺少 curl，先以 root 身份执行 `apt-get update && apt-get install -y curl ca-certificates`。

安装器按以下顺序询问。连续回车或使用 `--defaults` 即可采用新装默认值。

| 选项 | 默认值 | 其他选择 |
| --- | --- | --- |
| 浏览器 UA | 4 · 原生，跟随各浏览器默认值 | 1 · Windows，2 · macOS，3 · Linux |
| 外部 TCP 端口 | 在 12000–59999 中随机选择空闲端口 | 手动指定，例如 `12345`。跳过占用或浏览器限制的端口 |
| SSL / HTTPS | Y · 开启 | n · 仅限受信网络。HTTP 会明文传输密码、画面和按键 |
| Cloudflare WARP | N · 关闭 | y · 同意 Cloudflare 条款并为桌面浏览器开启代理 |
| 访问目录 | 回车生成 32 位随机十六进制目录 | 可自定义 1–96 个英文字母、数字、下划线或短横线，区分大小写 |
| 桌面访问密码 | 回车生成 32 位随机十六进制密码 | 自行输入并确认，输入时不回显。建议至少 12 位 |
| 桌面浏览器 | 1 · Google Chrome 官方稳定版 | 2 · Chromium，3 · 同时安装两款 |
| 保留浏览器资料 | Y · 保留 | n · 每次启动使用独立临时资料 |
| 安装 Telegram Desktop | N · 不安装 | y · 安装并显示桌面图标 |
| 保留 Telegram 登录 | Y · 保留，仅在选择安装时询问 | n · 使用临时资料 |
| SSH 终端登录权限 | 回车 · 普通账号 | `y` 允许免密 `sudo su`，输入 `root` 直接登录 root |

Google Chrome 支持 amd64 和 [arm64](https://blog.google/chromium/bringing-chrome-to-arm64-linux-devices/)。其他架构默认选择 Chromium，指定 Chrome 或两款时会提示改用 `--browser chromium`。安装器通过 HTTPS 从 [Google 官方软件源](https://www.google.com/linuxrepositories/) 下载 Chrome，核对公钥指纹、软件源签名和安装包的 SHA-256。后续 APT 软件源由 Google 的安装包维护。Chromium 来自 Debian 软件源。

### 安装参数

下面的示例安装两款浏览器，均使用临时资料，同时启用 Telegram 并保留其登录状态。

```bash
bash debian-chrome-install.sh --defaults --port 12345 --ssl yes \
  --path random --browser both --chrome-persist no --telegram yes --telegram-persist yes
```

使用 `--browser chrome|chromium|both` 选择浏览器。非交互安装 `--defaults` 在支持的架构上默认选择 `chrome`，自动生成密码并关闭终端免密授权。自定义密码只能在交互终端输入。

其他选项包括 `--ua windows|macos|linux|native`、`--port random|端口号`、`--ssl yes|no`、`--host IP`、`--path random|目录名`、`--warp yes|no`、`--chrome-persist yes|no`、`--telegram yes|no` 和 `--telegram-persist yes|no`。非交互开启 WARP 须先阅读并同意条款，再加 `--warp yes --accept-warp-terms`。

## 登录和使用桌面

1. 安装完成后，SSH 终端会显示地址、账号 `chrome`、完整密码、浏览器、UA、WARP 设置及 HTTPS 证书指纹。不要分享终端截图。在云安全组和防火墙中仅向自己的 IP 放行所选 TCP 端口，并检查 IPv6 规则。脚本不会自动放行入站流量。
2. 在本地浏览器打开包含目录的完整地址，例如 `https://203.0.113.10:12345/myDesk_7p9/`，保留末尾的 `/`。默认使用自签名证书，首次访问会有警告。**先核对证书详情中的 SHA-256 指纹**，与 SSH 终端显示的一致后再输入账号密码。
3. 桌面图标**单击选中，双击打开**。双击 Google Chrome 或 Chromium 后，在远程浏览器地址栏输入网址并回车。关闭浏览器后，双击桌面图标可重新打开。
4. 左键单击顶部任务栏的窗口标签可以切换、最小化或恢复窗口。

![同时安装 Google Chrome 和 Chromium 的 Debian 13 云桌面，文本编辑器中打开了出行清单](docs/desktop.png)

**只访问 IP 和端口看到 403 属于正常情况。** 根路径、错误目录及缺少末尾斜杠的地址均不会弹出登录框。正确目录下的页面、静态资源和 WebSocket 连接仍要求密码。目录可能出现在浏览历史、终端输出或上游代理日志中，请不要将目录当作密码。忘记完整地址时，在 SSH 终端运行 `debian-chrome info`。

左侧小箭头可展开桌面操作菜单。手机上快速连点两下浏览器图标打开应用，再点「浏览器地址栏」，输入网址后点「粘贴到远端」，最后点「回车」。

### 从顶部任务栏关闭窗口

**右键单击窗口标签，核对菜单中的标题，再选「关闭窗口」。** 后台和已最小化的窗口也支持此操作。按 `Esc` 或点击菜单外取消。

![示例网页 B 在前台，右键示例网页 A 的任务栏标签选择关闭窗口](docs/taskmenu.png)

关闭浏览器窗口会关闭其中的所有网页标签。只想关闭一个网页时，点远程浏览器内该网页标签上的「×」。

### 桌面文本文档

1. 在桌面空白处右键选择「新建文本文档」，或双击同名图标。输入文件名，按回车创建。自动补全 `.txt`，遇到同名文件会提示改名。
2. 文档会在 [Mousepad](https://packages.debian.org/trixie/mousepad) 中打开。点击工具栏的保存按钮或按 `Ctrl + S` 保存。按 `Ctrl + Z` 撤销，`Ctrl + F` 查找。也可使用中文拼音和左侧「输入文字」。
3. 双击桌面上的文档图标继续编辑。右键文档可以重命名或删除，删除前会再次确认。重命名或删除前请先关闭这份文档。

桌面显示 `/var/lib/debian-chrome-documents/` 中的普通 `.txt` 文件。**已保存的文档在更新、重启和清空浏览器或 Telegram 资料后仍会保留**，所有登录此桌面的人都可读写。关闭桌面前请先保存，卸载前请另行备份。

### 删除下载文件

双击桌面「下载文件」，或在桌面空白处右键选择「下载文件」。根据浏览器和所在位置选中文件，右键选「删除…」、点底部「删除…」或按 `Delete`。核对文件名和目录后再确认，**文件将从 VPS 永久删除，不经过回收站**。按 `F5` 刷新列表。

这里列出 Google Chrome 和 Chromium 各自家目录下的普通文件，以及 `Downloads` 和其子目录中的文件，包括当前的临时资料目录。隐藏文件、链接、浏览器配置目录和另存到其他位置的文件不会列出。浏览器的「打开文件」窗口仍用于选择文件。删除磁盘文件不会清除浏览器的下载历史。

### 中文输入与右键翻译

- 桌面内置 Fcitx 5 本地拼音。点进输入框，把本机键盘切到英文，按 `Ctrl + 空格` 或点左侧「中英文切换」。输入拼音，按空格选首项或数字键选词。再次切换回英文后再输入终端命令。也可通过「输入文字」使用本机输入法。
- **Google Chrome** 使用浏览器自带的翻译功能，不加载本项目的翻译扩展。
- **Chromium** 在普通 HTTP 或 HTTPS 网页的空白处右键选择「翻译此页」，选中文字后可选「翻译选中文字」。本项目的扩展只在点选时向 Google 翻译提交网址及其查询参数或选中的文字。请勿提交敏感内容。需登录的网页可能无法翻译。
- 扩展不作用于浏览器内部页面，无痕模式默认不运行扩展。可通过菜单 **14** 切换到保留或临时资料模式。

### 断开与重连

- **关闭本地标签页**后，重新打开原地址即可连接。所有客户端断开约 10 分钟后，系统会重建桌面，结束运行中的应用和终端任务。请提前保存工作。
- **VPS 使用 NAT** 时，自动识别到的可能是内网 IP。请检查公网端口映射，使用公网地址连接。安装时可传入 `--host 公网IP` 调整显示地址和自签名证书，服务仍在可用的 IPv4 和 IPv6 接口上监听。

### 应用与资料保存

- **切换浏览器**　在 SSH 终端运行 `debian-chrome browser`，或用管理菜单 **16**。选 **1** 仅 Google Chrome、**2** 仅 Chromium、**3** 同时使用，选 **0** 返回。保存工作后输入 `y` 确认切换，桌面重启后刷新网页。脚本只安装缺少的浏览器，隐藏未选中的图标，不卸载软件或迁移资料。选择保存在 `/etc/debian-chrome/desktop.conf` 的 `DESKTOP_BROWSER` 中。
- **资料目录**　Chromium 沿用 `/var/lib/debian-chrome-browser/`，Google Chrome 使用 `/var/lib/debian-chrome-google/`。每款浏览器有自己的登录信息、书签、历史和 `Downloads/`。两款浏览器以同一系统账号 `dchrome` 运行，目录分开存放不提供安全隔离。
- **共用设置**　UA、WARP 和菜单 **14** 的资料模式同时作用于两款浏览器。新装默认保留资料。选择临时或临时无痕模式后，退出浏览器时会清理其临时目录。
- **Telegram Desktop**　菜单 **13** 可选择关闭、启用并保留登录或启用临时模式。首次启用时通过 APT 安装 [telegram-desktop](https://packages.debian.org/trixie-backports/telegram-desktop)。现有软件源找不到该包时，会添加 Debian 官方的 [trixie-backports](https://backports.debian.org/Instructions/)。
- 切换应用模式会重启桌面。临时模式使用独立的临时资料，不会删除之前保存的资料。切回保留模式可再次使用原有资料。网站或 Telegram 仍可能要求重新登录。

### 从网页清空资料

点左侧小箭头，滚动到清理选项。**每项都会再次要求确认，默认取消。清空操作不可撤销。** 即使当前使用临时模式，也会删除所选应用原先保存的持久资料。

| 操作 | 范围 |
| --- | --- |
| 清空 Google Chrome 资料 | 仅关闭 Google Chrome，删除其本地登录信息、历史、书签、默认下载等资料 |
| 清空 Chromium 资料 | 仅关闭 Chromium，删除其本地登录信息、历史、书签、默认下载等资料 |
| 清空 Telegram 资料 | 关闭客户端，删除 VPS 上该客户端的登录和本地缓存，保留云端聊天 |
| 清空所有资料 | 清空两款浏览器和 Telegram 的资料，包括已隐藏应用的资料。桌面和终端继续运行 |
| 重启并清空所有会话 | 清空上述三款应用的资料，结束所有桌面连接、终端和正在运行的应用，自动重连新桌面 |

以上操作保留已保存的桌面文档、访问目录、密码、证书和应用设置，不会重启 VPS，也不会删除手动保存到项目资料目录以外的文件、系统日志或云端资料。请先备份重要文件。

### 本机 SSH 终端和 root 权限

双击「SSH 终端」即可通过 OpenSSH 免密登录这台 VPS，使用所选账号的交互式登录 Shell、家目录和配置。窗口右上角从左到右是最小化、最大化或还原、关闭。双击标题栏也可以在最大化和原始大小之间切换。

![SSH 终端标题栏，鼠标移到关闭按钮上时显示红底白叉](docs/terminal-buttons.png)

管理员可运行 `debian-chrome admin`，或选菜单 **12**，选择账号并输入 `y` 确认。切换后已有桌面终端会关闭，双击图标即可重新登录。

| 选项 | 登录方式 |
| --- | --- |
| 1 | 普通账号 `dchrome-term`，不授予 sudo。家目录为 `/var/lib/debian-chrome-terminal`，会保留文件、Shell 配置和历史 |
| 2 | 同一普通账号，允许执行 `sudo su` 取得 root 权限 |
| 3 | 直接登录 VPS 的 root，使用 root 自己的家目录和登录环境 |

旧用户保留原权限，更新不会自动切到 root。旧版终端的临时家目录 `/run/debian-chrome-terminal` 会随服务停止而清空，**第一次更新请先备份该目录中的个人文件，用独立 SSH 连接执行更新**。新版侧栏的资料清理不删除终端家目录。

连接使用 [systemd 的本地 Unix 套接字代理](https://manpages.debian.org/trixie/systemd/systemd-ssh-proxy.1.en.html) 和独立的 `sshd` 配置。密钥仅供这个本机入口使用，服务重启时重新生成。不新增 TCP 监听，不修改原有的 SSH 端口、`sshd_config` 或 `authorized_keys`。本机入口有独立的登录授权，不提供 SSH 转发，仍受系统 PAM 账号规则约束。

在桌面 SSH 中运行 `debian-chrome` 时，需要重启桌面的设置变更、版本更新和卸载会交给独立的 systemd 服务执行。窗口断开后，已提交的操作会继续。重新连接后可在菜单中核对设置。其他普通命令仍可能在会话结束时中断。修改入口目录、端口或密码前请保留独立 SSH 连接，以便重新获取登录信息。

浏览器、终端和 Telegram 共享同一 [X11 显示](https://manpages.debian.org/trixie/xserver-common/Xserver.1.en.html)。同一桌面程序可以影响其他窗口的输入和操作。授予 root 权限意味着也要信任桌面上运行的程序。SSH 登录记录、Shell 历史和审计日志由系统及 Shell 配置管理。

### 复制粘贴

- **本机到远程**　在本机复制文字，选中远程输入框，按 `Ctrl+V`，macOS 用 `⌘V`。也可以用「输入文字」面板粘贴中文。
- **SSH 终端**　用鼠标拖选文字，右键选「复制」，可在云桌面内右键「粘贴」。要传回本机，点网页底部短暂出现的「复制到本机」。没看到提示时，保持选中，点左侧「复制到本机」或按 `Ctrl+Insert`。终端也支持 `Ctrl+Shift+C`，部分本机浏览器会占用此快捷键。**终端里的 `Ctrl+C` 仍会中断前台命令。**
- **浏览器等图形应用**　选中文字，按 `Ctrl+C` 或 `⌘C`，或点左侧「复制到本机」。只选中文字不会改写本机剪贴板。
- 只传输纯文本，包括中文和表情。快捷粘贴单次上限 120 KiB，不轮询本地剪贴板。遇到权限限制时，可从弹窗手动复制。

## 可选的 Cloudflare WARP 出口

默认关闭。启用前请阅读 [Cloudflare 应用条款](https://www.cloudflare.com/application/terms/)。脚本使用 [Cloudflare 官方 Linux 软件源](https://pkg.cloudflareclient.com/) 和[本地代理模式](https://developers.cloudflare.com/warp-client/warp-modes/)，支持 Debian 13 amd64 和 arm64，需要 VPS 允许 MASQUE 使用 UDP。

- **WARP 同时适用于从本桌面图标启动的 Google Chrome 和 Chromium。** 终端和 Telegram 使用各自的系统账号，通过 VPS 直连。在其他账号下自行启动的程序不受该规则保护。SSH 和桌面访问入口也沿用原路由。
- 启用后，两款浏览器启动前都会通过 `127.0.0.1:40000` 的 SOCKS5 代理访问 [Cloudflare 检测页](https://www.cloudflare.com/cdn-cgi/trace)，仅在返回 `warp=on` 或 `warp=plus` 后启动。此端口只供本机使用，请勿对外开放。
- 目标域名由代理解析。浏览器账号的其他 IP 连接会被阻断，WARP 中断时不会切换到 VPS 直连。部分依赖 UDP 或 WebRTC 的功能可能不可用。出现问题可运行 `warp-cli status` 和 `debian-chrome warp-status`，在菜单 **5** 选 **1** 重试或选 **2** 切回 VPS 直连。
- 已安装 Cloudflare 客户端时，脚本仅复用验证通过的本地 WARP 代理。关闭 WARP 或卸载时，会停止并禁用本项目安装的 WARP 服务，保留软件包、APT 源和注册信息。

## 管理菜单

在 VPS 的 SSH 终端以 root 身份运行 `debian-chrome`，普通用户运行 `sudo debian-chrome`。菜单顶部显示当前地址、服务状态和设置，默认隐藏密码。输入编号并回车即可操作。

| 编号 | 操作 | 说明 |
| --- | --- | --- |
| 1 | 修改浏览器 UA | Windows、macOS、Linux 或各浏览器原生 UA |
| 2 | 修改访问端口 | 回车随机选择，输入 0 返回。记得调整云安全组和防火墙 |
| 3 | 修改访问密码 | 隐藏输入两次，回车随机生成。终端会显示新密码 |
| 4 | 切换 HTTPS | 首次开启时生成自签名证书 |
| 5 | 管理 WARP | 开启、重试、关闭或检查出口 |
| 6 | 查看地址和密码 | 显示完整凭据和证书指纹 |
| 7 / 8 / 9 | 查看状态、启停、重启 | 停止或重启会结束当前桌面会话 |
| 10 | 一键更新 | 保留原配置、密码、证书和持久资料。没有变化时不重启 |
| 11 | 一键卸载 | 输入 `uninstall` 确认永久删除，直接回车取消 |
| 12 | SSH 终端登录权限 | 1 普通账号，2 免密 `sudo su`，3 直登 root |
| 13 | 管理 Telegram Desktop | 关闭、启用并保留登录、启用临时模式 |
| 14 | 管理浏览器资料 | 两款浏览器共用。1 保留，2 临时，3 临时无痕 |
| 15 | 修改访问目录 | 输入自定义名称或回车随机生成。原入口失效，终端显示新地址 |
| 16 | 切换桌面浏览器 | 1 仅 Google Chrome，2 仅 Chromium，3 同时使用，0 返回 |
| 0 | 退出菜单 | 不影响正在运行的服务 |

修改目录、端口、密码或 HTTPS 只重启网页入口。已有连接会断开，请在桌面会话超时前用新地址或新密码重新连接。修改 UA、切换浏览器、WARP 或应用模式会重启桌面，**请先保存工作**。服务已停止时，设置在下次启动时生效。

### 更新与卸载

**升级前请保存工作，升级后刷新本地网页。** 旧版用户默认继续使用 Chromium，保留原有设置和资料。需要 Google Chrome 时再选菜单 **16**。首次从根地址版本更新时，程序会自动生成访问目录并显示完整地址，请保存新书签。

已有安装可运行 `debian-chrome` 选 **10**，或直接执行 `debian-chrome update`。更新器通过 HTTPS 从 [GitHub main 分支](https://github.com/agueda3/debian-chrome/tree/main) 获取完整的 `install.sh`，核对文件大小、Git 对象编号、项目标识和 Bash 语法后以 root 权限运行。请仅在信任该仓库时使用。

旧版菜单缺少更新选项或 GitHub API 限流时，可在 SSH 终端以 root 身份执行以下命令。适用于已有 WARP 选项的旧版，即使没有开启 WARP 也可更新。**请保留末尾的 `--update`**，省略它会进入重装流程并重设密码。

```bash
curl -fsSL https://raw.githubusercontent.com/agueda3/debian-chrome/main/install.sh -o debian-chrome-install.sh && bash debian-chrome-install.sh --update
```

- 更新会补齐缺少的依赖，保留 `/etc/debian-chrome/` 中的配置、密码、证书和密钥，以及应用的持久资料。程序有变化时重启正在运行的服务，已停止的服务保持停止。下载失败或没有变化时不会打断会话。
- 替换或启动检查失败时，更新器会尝试恢复旧程序，但无法恢复已结束的会话。需要暂缓重启时，可把 `--update` 换成 `--update-menu`，仅刷新菜单及相关脚本，稍后再选 **10** 完成升级。
- **卸载会永久删除桌面文档和持久资料，请先备份。** 选 **11** 或运行 `debian-chrome uninstall`，输入 `uninstall` 确认。卸载会移除普通终端账号的家目录、桌面文档、两款浏览器及 Telegram 的资料目录、专用账号、免密授权、服务、网络规则、程序、配置、密码和证书。root 家目录和通过 APT 安装的软件包会保留。

### 常用命令

| 命令 | 作用 |
| --- | --- |
| `debian-chrome ua` / `port` / `password` / `ssl` / `warp` / `admin` | 直接进入相应设置，例如 `debian-chrome port` |
| `debian-chrome info` | 查看地址、密码、浏览器、UA 和证书指纹 |
| `debian-chrome browser` | 选择 Google Chrome、Chromium 或同时使用两款 |
| `debian-chrome path` / `telegram` / `storage` | 直接修改入口目录、Telegram 或浏览器资料设置 |
| `debian-chrome status` | 查看网页入口、桌面和终端的状态 |
| `debian-chrome warp-status` | 验证 WARP 出口 |
| `debian-chrome restart` | 结束当前会话并启动新桌面 |
| `debian-chrome reset-password` | 生成新密码并重启网页入口 |
| `debian-chrome stop` / `debian-chrome start` | 停止或启动服务 |
| `debian-chrome logs` | 查看服务启停和故障记录 |

自签名证书有效期为一年。到期前七天内或到期后重新开启 HTTPS 会生成新证书，请重新核对指纹。

## 隐私与使用范围

- 远程桌面与 VPS 共用系统。建议使用独立 VPS，避免与敏感服务混用。HTTP Basic 凭据可能被本地浏览器缓存。建议使用本地无痕窗口，结束后关闭所有相关窗口。注意本机剪贴板历史和同步设置。
- 项目不主动记录屏幕、按键和剪贴板内容。持久模式会在 VPS 上保留应用资料。系统日志、终端历史、服务商、DNS、Cloudflare 和网站自己的记录不受桌面会话清理影响。
- 原生模式使用各浏览器自身的 UA。其他三种选项按所启动浏览器的主版本改写传统 User-Agent 字符串。平台、字体和 [Client Hints](https://developer.chrome.com/docs/privacy-security/user-agent-client-hints) 仍可能显示 Linux。登录账号也会暴露身份。
- 可访问 VPS 网络能够访问且兼容所选浏览器的公网网站。站点的访问限制、DRM 和验证码仍然有效。桌面支持鼠标、触摸和键盘，暂不转发声音、摄像头、麦克风或本机文件。

## 架构与排查

`本地浏览器 → HTTPS / WSS → Python aiohttp → Unix 套接字 → TigerVNC + Openbox 桌面`

桌面使用 GTK 3、tint2 和 [Debian 13 官方 Ceratopsian 壁纸](https://bits.debian.org/2024/12/ceratopsian-will-be-the-default-theme-for-debian-13.html)。登录保护覆盖客户端文件和 WebSocket。TigerVNC 只使用本机 Unix 套接字，无需开放 5900、6080 等端口。密码和证书保存在仅 root 可访问的 `/etc/debian-chrome/`，网页入口通过 systemd 凭据读取。

两款浏览器都保留沙箱。专用 nftables 表 `inet debian_chrome` 限制浏览器账号的出站流量。直连模式允许系统指定的 DNS 查询，阻止访问回环接口、常见私网及链路本地网段。WARP 模式只允许连接指定的本地代理。手工清空防火墙规则或更换 DNS 后，可执行 `debian-chrome restart` 重新加载。请及时安装 Debian 安全更新。

- **连接超时**　运行 `debian-chrome status` 和 `debian-chrome info` 核对地址、协议和端口，检查云安全组、防火墙和 NAT 映射。
- **画面持续重连**　运行 `debian-chrome logs` 检查服务状态。使用反向代理时须完整转发同源的 `/<访问目录>/ws` WebSocket 请求，不能去掉目录前缀。可先用安装器给出的地址直连排查。
- **沙箱或 nftables 检查失败**　部分容器缺少内核能力。请使用支持非特权用户命名空间和 nftables 的完整虚拟机。

### Cloudflare 真人验证反复出现

根据 [Cloudflare 错误码说明](https://developers.cloudflare.com/turnstile/troubleshooting/client-side-errors/error-codes/)，`600010` 属于 `600*` 通用验证失败，末尾数字供 Cloudflare 内部使用。这个错误码本身无法确定 IP 被封。「反馈已提交」只表示反馈发送成功。

1. 更新浏览器，允许 JavaScript 和 Cookie。若改过 UA，先保存工作，再选 **1 → 4 → y** 恢复原生 UA。参见 [Cloudflare 浏览器兼容性说明](https://developers.cloudflare.com/cloudflare-challenges/reference/supported-browsers/)。
2. 在本机和云桌面分别打开 [Cloudflare 官方检查页](https://debug.challenges.cloudflare.com/)，等待 **Turnstile Status** 最终结果。可用 **16 → 3 → y** 启用两款浏览器，在同一网络出口下对比 Google Chrome 和 Chromium。切换前请保存工作。
3. 新建无痕窗口做对照，无需清空资料。若只有普通窗口失败，优先检查扩展和站点数据。使用 WARP 时，可选 **5 → 3** 检查出口。关闭 WARP 会向网站暴露 VPS 直连 IP。
4. 若仍失败，可在验证页面提交反馈，并向网站客服提供域名、出错时间、错误码、Ray ID 及两款浏览器的对照结果。请勿公开含 IP、Session ID、Cookie 或账号信息的诊断截图。参阅 [Cloudflare 验证循环排查](https://developers.cloudflare.com/cloudflare-challenges/troubleshooting/challenge-solve-issues/)。

## 修改和测试

`src/` 包含安装逻辑、服务脚本和网页网关，`web/` 是客户端，`extension/` 是 Chromium 右键翻译扩展。修改源码后需要重新生成并一起提交独立的 `install.sh`。构建只需 Python 3，测试在 Debian 13 上使用 `python3-aiohttp`、`python3-xlib` 和 `shellcheck`。检查 JavaScript 语法还需要 Node.js。

```bash
python3 build.py
python3 build.py --check
bash -n install.sh
shellcheck -x install.sh src/*.sh tests/*.sh
node --check web/client.js
node --check extension/translate.js
node --test tests/translation.cjs tests/clipboard.cjs
bash tests/options.sh
bash tests/packages.sh
bash tests/settings.sh
bash tests/update.sh
python3 -m unittest discover -s tests -v
```

另有[管理菜单集成测试](tests/menu-smoke.sh)，只适用于临时虚拟机。该测试会更改密码和端口、切换 HTTP 与 HTTPS 并重建会话。请勿在日常 VPS 上执行。
