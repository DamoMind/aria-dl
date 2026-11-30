# aria-dl

给人用、也给 AI agent 用的单文件下载队列。当前版本 **0.7.0**。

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

以下在 0.7.0 开发时只做了自检或有限试跑，线上行为可能因站点而异：

- 用 rqbit 对「一直拿不到 metadata 的真实磁链」做自动切换（开发时没有拿正在跑/已暂停的任务去试）。
- Instagram / X 真实图集（通常需要 cookies）。
- 无 cookies 时的公开 Pinterest 链接（试跑遇到 API 失败）。
- Bilibili 订阅的在线拉取（YouTube 订阅 `--dry-run` 已试过）。
- 真实任务卡住满 20 分钟后的自动重试。
- 把站点规则套到一整个真实 YouTube 下载流程。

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
