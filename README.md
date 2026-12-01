# aria-dl

给人用、也给 AI agent 用的单文件下载队列。当前版本 **0.9.0**。

支持 BT / 磁力链接（aria2c，metadata 久无进展时自动改用 rqbit）、HTTP(S) 直链、HLS/DASH（`.m3u8` / `.mpd`）、视频站点（yt-dlp），以及 Instagram / X / Pinterest 图集（gallery-dl）。终端里是一行状态；加 `--json` 则 stdout 只有一份 JSON。完整命令见 `aria-dl --help`，文档位置见 `aria-dl help`。

源码：[https://github.com/DamoMind/aria-dl](https://github.com/DamoMind/aria-dl)（MIT）

给 agent 的 JSON / 退出码说明见 [AGENTS.md](AGENTS.md)。`aria-dl schema`、`aria-dl tools` 是机器可读的权威接口。

## 安装与依赖

系统需求：Python 3（只用标准库，不必 pip 装包）。

| 工具 | 用途 | 许可证（供参考） | 安装 |
| --- | --- | --- | --- |
| aria2c | BT / 磁力 / HTTP(S) | GPL-2.0-or-later | `brew install aria2` |
| yt-dlp | YouTube、Bilibili 等视频；HLS/DASH | Unlicense | `brew install yt-dlp` |
| ffmpeg | 音视频封装、HLS 合并 | LGPL/GPL | `brew install ffmpeg` |
| gallery-dl | Instagram / X / Pinterest 图集 | GPL-2.0-only | `brew install gallery-dl` |
| rqbit | aria2 久无 metadata 时的 BT 后备 | Apache-2.0 | `brew install rqbit` |

macOS 一键安装（会装二进制、拷贝本 README，并注册每 60 秒跑一次的 `com.damomind.aria-dl` 调度；**不会**改已有的订阅用 LaunchAgent）：

```bash
git clone https://github.com/DamoMind/aria-dl.git
cd aria-dl
./install.sh
# 可选：只给 YouTube 走本地代理（不改系统代理）
./install.sh --youtube-proxy http://127.0.0.1:2081
```

二进制默认在 `~/.local/bin/aria-dl`，任务数据在 `~/.local/share/aria-dl/`。安装后再执行一次自检：

```bash
aria-dl version
aria-dl selftest
```

## 常用命令

```bash
# 添加任务（同一 URL 是同一个任务 id，不会重复建）
aria-dl add 'magnet:?xt=urn:btih:...' --dir ~/Downloads
aria-dl add 'https://example.com/file.zip'
aria-dl add 'https://www.youtube.com/watch?v=XXXXXXXXXXX'
aria-dl add -f urls.txt --when night

# 查看正在运行的任务（含 job 列表里没有的孤儿 aria2c；也会列出等待重试的任务）
aria-dl ps
aria-dl ps --json
aria-dl status            # 不带 ID 时与 ps 相同
aria-dl status <ID>
aria-dl list

# 暂停 / 继续 / 删除记录（只删任务记录，不删已下载文件）
aria-dl pause <ID>
aria-dl resume <ID>
aria-dl resume failed
aria-dl resume paused
aria-dl remove <ID>
aria-dl remove failed
aria-dl remove complete

# 日志（会脱敏，不会打印 cookie 或代理密码）
aria-dl log <ID> -n 40
```

## 图站：gallery-dl 路由

Instagram、X（twitter.com / x.com）、Pinterest 默认走 **gallery-dl**。YouTube 等视频站点仍走 **yt-dlp**。若某个 Instagram/X 链接其实是视频、想强制用 yt-dlp，加 `--media`。

```bash
aria-dl add 'https://www.instagram.com/p/XXXX/'
aria-dl add 'https://x.com/user/status/XXXX'
aria-dl add 'https://www.pinterest.com/pin/XXXX/'
aria-dl add --media 'https://www.instagram.com/reel/XXXX/'
```

这些站点常常需要登录 cookie，见下一节。没有 cookie 时，公开页也可能因站点接口变化而失败。

## Cookies（Netscape cookies.txt）

`aria-dl cookies import` 把浏览器导出的 Netscape 格式 cookies 存到配置目录，权限 **0600**，再交给 yt-dlp / gallery-dl。内容**不会**打印到终端或日志。没有浏览器扩展。

```bash
aria-dl cookies import ~/Downloads/cookies.txt --site instagram
aria-dl cookies import ~/Downloads/cookies.txt --site x
aria-dl cookies import ~/Downloads/cookies.txt --site pinterest
aria-dl cookies import ~/Downloads/cookies.txt --site youtube
aria-dl cookies import ~/Downloads/cookies.txt --site bilibili
aria-dl cookies status
```

`--site` 可省略：若文件里的域名只能对应一个站点，会自动识别；多个站点时必须指定。也可继续用原来的浏览器导入（主要面向 YouTube）：

```bash
aria-dl cookies refresh                  # 在「终端」里跑一次，方便后台任务使用
aria-dl cookies refresh --browser chrome
```

`--cookies-from-browser`、环境变量 `ARIA_DL_COOKIES_FROM_BROWSER`、`config.json` 的 `cookies_from_browser` 仍然可用。不要和 cookies 文件同时传给 yt-dlp。

## HLS / DASH

链接路径以 `.m3u8` 或 `.mpd` 结尾时，走 yt-dlp（通常再交给 ffmpeg）。可附带 Referer 与自定义请求头：

```bash
aria-dl add 'https://example.com/live/master.m3u8' \
  --referer 'https://example.com/' \
  --header 'Origin: https://example.com/'
```

`--header` 可重复。此路径不走 127.0.0.1:2081（该代理只给 YouTube）。

## BT：每任务 DHT / tracker，以及 rqbit 后备

每个磁力 / torrent 任务都会：

- 在任务目录里使用自己的 `dht.dat` / `dht6.dat`（若已有一份填过节点的 `dht.dat`，会先复制过去作引导）
- 加上公共 DHT 入口
- 在启动时检查一份精简 tracker 列表，丢掉连不上的

BT **绝不走代理**（包括 127.0.0.1:2081）。

若 aria2 在可配置的时间内一直拿不到 metadata（默认 10 分钟），会自动改用 **rqbit** 在**同一下载目录**重试：

```bash
aria-dl config set bt_metadata_timeout 600    # 秒，默认 600
aria-dl ps                                    # 后备引擎会显示 engine:rqbit
```

## 失败与停滞时的自动重试

进程失败、或下载长时间没有进展，都会进入 `retrying`，退避为 2 分钟、5 分钟、15 分钟、30 分钟、60 分钟，并加抖动，最多 `--retries` 次（默认 5，环境变量 `ARIA_DL_MAX_RETRIES`，`0` 关闭）。`aria-dl ps` 会显示例如 `retry 2/5 @03:20`。

停滞超时默认 20 分钟（仅对已经开始下数据、但速度与进度不再变化的任务；BT 还在等 metadata 时走上面的 rqbit 后备，而不是这条规则）：

```bash
aria-dl config set stall_timeout 1200         # 秒，默认 1200
aria-dl add SOURCE --retries 5
```

## 断网恢复后自动续传

Mac 的网络经常掉线。0.8.0 起，调度（LaunchAgent 每 60 秒一次的 `aria-dl tick`，以及每个任务退出时的 tick）会在**有活动任务时**做一次很轻的连通性探测：直接对几个公共地址发起 TCP 连接（默认 `1.1.1.1:443`、`8.8.8.8:53`、`223.5.5.5:53`、`9.9.9.9:443`，任意一个能连上即算“在线”；不走代理、不发 HTTP 请求），最多每 30 秒一次。

- **判定为“因网络停下”的任务**（`stop_cause` = `network`）：日志里出现连接被拒、DNS 解析失败、超时、`Network is unreachable` 等字样；aria2 以网络类退出码 2 / 6 / 19 退出；或者任务运行期间探测到过断网。下载“停滞”的任务只有在停滞期间确实探测到断网时才算网络原因——网络一直正常、只是没人做种的 BT 停滞**不会**被自动续传。
- **网络从断开恢复**时，这些处于 `retrying` / `failed` 的任务会立刻重新排队（不必等 2–60 分钟的退避），排队仍受并发上限约束；`failed` 的任务重试计数会清零。
- **你手动 `pause` 的任务永远不会被自动续传**：暂停时会记下 `paused_by: user`，只有你自己 `aria-dl resume` 才会清掉。
- 限流：两次“恢复处理”之间至少隔 `auto_resume_gap` 秒（默认 60，防止网络抖动时反复拉起）；同一任务连续自动续传的间隔按 1、2、4、8… 分钟递增（最长 1 小时），每 24 小时最多 `auto_resume_max_per_day` 次（默认 12）。
- 日志：`~/.local/share/aria-dl/autoresume.log`（只记时间、断网/恢复、任务 id，不含 URL 参数之外的敏感信息，也不含 cookie）。

```bash
aria-dl net                 # 当前网络判断、上次断网时间、恢复时会自动续传的任务
aria-dl net --check         # 立刻探测一次（只报告，不改任务）
aria-dl ps                  # 等待重试的任务后面会显示 auto-resume:armed / backoff / daily_cap / off

aria-dl config set auto_resume off              # 关闭（默认开启；也可用环境变量 ARIA_DL_AUTO_RESUME=off）
aria-dl config set net_probe_hosts '1.1.1.1:443,8.8.8.8:53'   # 自定义探测目标
aria-dl config set net_probe_interval 30        # 探测最小间隔（秒）
aria-dl config set auto_resume_gap 60
aria-dl config set auto_resume_max_per_day 12
```

注意：如果断网和恢复都发生在两次探测之间（不到半分钟），就不会触发“恢复”事件，任务照常按退避时间重试。aria2 下载 HTTP 直链时自身会无限重连，网络回来后通常自己就会继续，不需要这项功能介入。

## 同一文件的备用来源（0.10.0）

任务停滞，或 BT 种子数太少持续一段时间后，`aria-dl` 会自动给**同一个文件**加上 / 换成你事先提供的备用来源。它**只用你给的来源**：不会去种子站搜索，也不会按标题、清晰度去“找差不多的版本”。

可用的备用来源：

- `--mirror URL`（可重复）：同一个文件的其他 HTTP/HTTPS 下载地址。对 BT 单文件任务，镜像会作为 HTTP web seed（BEP 19）使用。
- `--alt FILE|URL`（可重复）：同一个文件的 `.torrent` / 磁力链接（infohash 必须相同，其中的 tracker 会被合并进来），或者 `.metalink` / `.meta4`（其中的镜像地址、大小、sha-256 会被读取）。
- `.torrent` 里自带的 web seed（`url-list`）由 aria2 自动使用。

```bash
# 添加时一起提供（只能一次加一个来源）
aria-dl add https://a.example/file.iso --mirror https://b.example/pub/file.iso --sha256 <64位十六进制>
aria-dl add 'magnet:?xt=urn:btih:…' --alt ~/Downloads/same.torrent --mirror https://c.example/file.iso

# 给已有任务追加；--now 立刻切换（不等阈值，暂停中的任务不会被启动）
aria-dl sources <ID> --mirror https://d.example/file.iso
aria-dl sources <ID> --alt ~/Downloads/file.meta4 --now
```

**接受前一定先校验**，不符合的来源会被拒绝并记入日志：

- HTTP 镜像：直连（不走代理）取文件大小，必须与原任务的大小一致（大小来自 aria2 的 `.aria2` 控制文件或原地址的响应头）。拿不到大小时，只有提供了 `--sha256`（或 metalink 里的 sha-256）才接受，此时 aria2 会在下载完后校验整个文件的 sha-256，不一致就算失败。
- `.torrent` / 磁力：infohash 必须与原任务相同。
- 镜像当作 BT 的 web seed：只用于单文件种子，且大小必须与种子里的长度一致；aria2 还会按种子的分块哈希逐块校验。只有磁力、还没拿到 metadata 时，镜像无法作为 web seed，会被拒绝。

**触发条件**（任务正在运行时由 `tick` 检查）：

- 原来源直接失败（例如 404、连接被拒），任务进入重试等待时——但因断网失败的交给“断网自动续传”处理；
- 下载停滞或只是在“滴水”：`fallback_after` 秒（默认 300；aria2 每分钟才报告一次进度，所以至少按 120 秒算）内平均速度低于 `fallback_min_speed`（默认 10K/s）；
- BT 种子数持续低于 `fallback_min_seeds`（默认 1，即 0 个种子）超过 `fallback_after` 秒；
- 磁力链接超过 `fallback_after` 秒还没拿到 metadata；
- 或者执行了 `aria-dl sources ID --now`。

触发后，`aria-dl` 让当前进程正常保存进度退出，再用 aria2 在**同一目录、同一文件名**下续传：HTTP 任务以原地址 + 镜像多源下载；BT 任务改用相同 infohash 的种子文件，加上合并的 tracker 和 web seed。所有备用来源都校验不过时，状态显示 `exhausted`，任务照常按原来的重试规则继续；30 分钟后会重新校验一次，追加新来源后立即可以再试。

```bash
aria-dl config set fallback off          # 关闭（默认 on；也可用环境变量 ARIA_DL_FALLBACK=off）
aria-dl config set fallback_after 300    # 停滞多少秒后切换
aria-dl config set fallback_min_seeds 1  # 种子数低于此值算“太少”
aria-dl config set fallback_min_speed 10K  # 平均低于此速度算停滞（也可写 512、1M）
```

`aria-dl ps` / `status` 会显示 `fallback:armed`（有备用来源、待命）、`active`（已切换）、`exhausted`（都不可用）或 `off`。每次切换和拒绝都会写日志：详细原因（含被拒的地址，敏感参数已隐去）写在该任务的日志里；`fallback.log` 只记任务 id 和数量，不含 URL。

与其他功能的关系：

- **BT 绝不走代理**；校验镜像大小的请求也是直连。YouTube 等 yt-dlp / gallery-dl 任务不支持备用来源。
- **隐私清理**：任务完成后，镜像地址、备用种子文件、切换记录和 sha256 会跟其他记录一起删除，存根里不留。
- **断网自动续传**：切换后的来源会保留在任务里，断网恢复后续传仍然使用它们；手动暂停的任务不会被切换或启动。

## 隐私：下载完自动清理、端口只在下载时打开

**下载完成后自动清理**（`privacy_cleanup`，默认 `immediate`）：任务成功完成后，下一次 `tick`（就是任务退出时那次）会删除该任务的日志、DHT 文件、aria2 控制文件（`.aria2`）、aria2 保存的 `<infohash>.torrent`、yt-dlp 的 `.part` / `.ytdl` / 分片残留，以及任务记录里的磁力链接 / URL / tracker / 请求头 / RPC 密钥等。**下载好的文件本身不动**。任务记录只留一个小存根：`id`、`state: complete`、`output_paths`（下好的文件路径），这样 `aria-dl status ID --wait` 仍能告诉你文件在哪；不想留存根就用 `aria-dl purge ID --forget`。

```bash
aria-dl config set privacy_cleanup immediate   # 默认：完成后立刻清
aria-dl config set privacy_cleanup 1d          # 完成 1 天后再清（也可 6h、7d、30m）
aria-dl config set privacy_cleanup off         # 不自动清

aria-dl purge <ID>             # 手动清理一个已完成/已失败的任务
aria-dl purge --all            # 清理所有已完成/已失败的任务
aria-dl purge --all --forget   # 连存根也删掉
aria-dl purge --all --dry-run  # 只看会清什么
```

`purge` 只处理 `complete`（已完成）和 `failed`（已失败、不再重试）的任务；`running`、`queued`、`waiting`、`paused`、`retrying` 的任务**一律跳过**（指名这样的任务时退出码为 1）。已失败的任务清理后记录整个删除，已下载的部分数据留在下载目录，但 `.aria2` 控制文件会删掉（之后无法续传）。用 `remove` 取消的任务本来就会删掉记录。

**进行中任务的日志**：下载工具的输出会先经过 `aria-dl __logfilter` 再写进日志，URL 里的 `token`、`sig` / `signature`、`key`、`auth`、`X-Amz-Signature` 等查询参数值和 `Cookie:` / `Authorization:` 头会被替换成 `[redacted]`。`aria-dl log` 输出时也会再过滤一次。Cookie 永远不打印。

**BT 端口只在下载时存在**：

- aria2c 的 BT 监听端口、DHT UDP 端口、LPD 和本机 RPC 端口都属于这个 aria2c 进程；任务完成（`--seed-time=0` 不做种；由于开了本机 RPC，aria2 下完后不会自己退出，`tick` 发现 RPC 里已没有进行中的下载就会通过 RPC 让它正常退出——0.9.0 之前 aria2 的 BT 任务下完后会一直挂着、端口一直开着）、失败、暂停、删除时进程退出，端口随之关闭。暂停/删除会先发 SIGINT（让 aria2 保存控制文件），30 秒内没退出就强制结束，并清理工作目录在该任务目录下的残留 aria2c/rqbit 进程。
- aria2 本身不支持 UPnP / NAT-PMP，所以不会在路由器上开映射。
- rqbit 以 `--exit-on-finish` 运行（下完即退出，不做种），并加上 `--disable-http-api`（不开 HTTP API 端口）、`--disable-upnp-port-forward`（不做 UPnP 映射）、`--disable-dht-persistence`（不在磁盘留 DHT 状态）。在 0.9.0 之前，rqbit 下完后会一直做种、端口一直开着。

## 频道订阅

订阅 YouTube 或 Bilibili 频道 / 播放列表。用 download archive 避免重复添加。可安装每天 **03:00** 运行的 LaunchAgent `com.damomind.aria-dl-sub`（**不会**改已有的 `com.damomind.aria-dl` 或其他 LaunchAgent）：

```bash
aria-dl sub add 'https://www.youtube.com/@SomeChannel' --name '某个频道' --when now
aria-dl sub add 'https://space.bilibili.com/XXXX' --when night
aria-dl sub list
aria-dl sub fetch --dry-run          # 只列出新内容，不排队下载
aria-dl sub fetch                    # 把新内容加入队列
aria-dl sub rm <id>
aria-dl sub install-agent --hour 3   # 安装/更新 03:00 的定时任务
```

先 `--dry-run` 看一下再正式 fetch 更稳妥。

## 按站点规则

可按平台设置清晰度、仅音频、字幕、是否嵌入封面/元数据、输出目录（支持 `{site}` / `{platform}` 占位符）。添加任务时自动套用；命令行上的 `--dir` / `--audio` / `--max-height` 优先于规则。

```bash
aria-dl rules set youtube max_height 1080
aria-dl rules set youtube subtitles 'zh-Hans,en'
aria-dl rules set youtube embed_thumbnail true
aria-dl rules set youtube embed_metadata true
aria-dl rules set youtube dir '~/Downloads/{site}'
aria-dl rules set instagram dir '~/Downloads/Instagram'
aria-dl rules set default audio_format m4a
aria-dl rules get
aria-dl rules get youtube
aria-dl rules unset youtube subtitles
aria-dl rules unset instagram
```

可用键：`max_height`、`audio_only`、`audio_format`、`subtitles`、`embed_thumbnail`、`embed_metadata`、`dir`。

## 配置与代理规则

```bash
aria-dl config get
aria-dl config get youtube_proxy
aria-dl config set youtube_proxy http://127.0.0.1:2081
aria-dl config set bt_metadata_timeout 600
aria-dl config set stall_timeout 1200
aria-dl config set fallback_after 300
aria-dl config unset proxy
```

代理规则（请当作硬约束）：

- **只有 YouTube** 可以使用 `127.0.0.1:2081`（`youtube_proxy` 或作业级 `--proxy`）。
- **不会**修改系统 HTTP/HTTPS/SOCKS 代理，也不会改 `HTTP_PROXY` / `HTTPS_PROXY`。
- **BT / 磁力 / rqbit 绝不走代理。** gallery-dl 与非 YouTube 的 HLS 也不会走 2081。
- 配置或 JSON 里的代理只显示 `host:port`，不会回显用户名和密码。
- 若代理端口没开，该次尝试改走直连。

其它常用项：`--when now|night`（`night` = 本地 22:00–08:00 且默认路由是 Wi-Fi）、`--dir`、`--limit`、`--name`、`--retries`、`--audio`、`--max-height`。

并发默认：最多 2 个媒体任务（yt-dlp / gallery-dl / HLS）+ 3 个 aria2/rqbit 任务。可用 `ARIA_DL_MAX_MEDIA`、`ARIA_DL_MAX_ARIA` 调整。

## 自检

```bash
aria-dl selftest
```

不发起真实下载。会检查 BT 默认参数、路由、代理隔离、cookie 导入权限与脱敏、规则与订阅的本地逻辑、进度解析等。

## 已知未充分实测的部分

以下在 0.7.0–0.9.0 开发时只做了自检或有限试跑，线上行为可能因站点而异：

- 用 rqbit 对「一直拿不到 metadata 的真实磁链」做自动切换（开发时没有拿正在跑/已暂停的任务去试）。
- Instagram / X 真实图集（通常需要 cookies）。
- 无 cookies 时的公开 Pinterest 链接（试跑遇到 API 失败）。
- Bilibili 订阅的在线拉取（YouTube 订阅 `--dry-run` 已试过）。
- 真实任务卡住满 20 分钟后的自动重试。
- 把站点规则套到一整个真实 YouTube 下载流程。
- 隐私清理与端口关闭只用本机生成的文件、本机 HTTP 服务器、本机 tracker + 本机做种的私有种子测过。
- 断网恢复续传只用本机 HTTP 测试服务器模拟过断网（停掉服务器、探测目标指向它），没有真的关掉 Mac 的 Wi-Fi。

## 安全与隐私

- Cookie 值不会出现在 `ps` / `status` / `log` / `cookies status` / JSON 里。
- 不要把令牌放进 URL 查询串（查询串会保留；URL 用户信息会被去掉）。
- `remove` 只删除任务记录，不删除 `dir` 里的文件。
- 配置文件权限为 0600。任务状态、日志、cookies、下载内容都不应提交进 git。

## 测试

```bash
python3 tests/test_agent_cli.py
aria-dl selftest
```

## 许可证

MIT。见 [LICENSE](LICENSE)。外部工具各有自己的许可证，见上文依赖表。
