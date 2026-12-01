# Changelog

## 0.10.0 — 2026-12-01

- 新增**同一文件的备用来源**：原来源直接失败（非断网）、任务停滞或平均速度低于 `fallback_min_speed`（默认 10K/s）、BT 种子数太少（`fallback_min_seeds`，默认 1）或磁力拿不到 metadata 超过 `fallback_after` 秒（默认 300）后，自动加上 / 换成用户提供的同一文件的其他来源，在同一目录同一文件名下续传。不做任何种子站搜索或按标题/清晰度匹配。
- `add` 新增可重复的 `--mirror URL`、`--alt FILE|URL`（相同 infohash 的 `.torrent` / 磁力，或 metalink）和 `--sha256`；新增 `aria-dl sources ID [--mirror] [--alt] [--sha256] [--now]` 给已有任务追加来源或立即切换。
- 接受前校验：HTTP 镜像大小必须一致（拿不到大小时需要 sha256，aria2 下载完校验）；种子 / 磁力 infohash 必须一致，并合并其 tracker；镜像作为 BT web seed（BEP 19）只用于大小一致的单文件种子。种子自带的 web seed 照常使用。校验请求直连，BT 绝不走代理。
- `ps` / `status` 显示 `fallback`（`armed` / `active` / `exhausted` / `off`）；`config set fallback off` 可关闭。切换与拒绝的详情写在任务日志，`fallback.log` 只记 id 和数量。
- 隐私清理会删除镜像地址、备用种子文件和切换记录；断网自动续传沿用切换后的来源；手动暂停的任务不会被切换。

## 0.9.0 — 2026-12-01

- 新增**下载完成后的隐私清理**：`privacy_cleanup`（默认 `immediate`，可设 `6h` / `1d` / `7d` / `off`）。完成的任务会删除日志、DHT 文件、`.aria2` 控制文件、aria2 保存的 `<infohash>.torrent`、yt-dlp 残留，以及记录里的 URL / 磁力 / tracker / 请求头 / RPC 密钥；只保留下载的文件和一个带 `output_paths` 的存根。
- 新增 `aria-dl purge ID… | --all [--forget] [--dry-run]`：只处理已完成 / 已失败的任务，绝不碰运行中、排队、等待、暂停、重试中的任务。
- 进行中任务的日志经过过滤器写入：URL 中 token、sig/signature、key、auth、X-Amz-* 等参数值和 Cookie / Authorization 头会被隐去；`aria-dl log` 输出也会过滤。
- 修复：开了本机 RPC 的 aria2 BT 任务下完后不会退出（任务一直显示 running、端口一直开着）。现在 `tick` 发现 RPC 中已无进行中/等待的下载时，记录文件路径并通过 RPC 让 aria2 正常退出。
- rqbit 改为 `--exit-on-finish`（下完退出、不做种，此前会一直开着端口做种）、`--disable-http-api`、`--disable-upnp-port-forward`、`--disable-dht-persistence`。暂停 / 删除时的残留进程清理也覆盖 rqbit。BT 仍然绝不走代理。

## 0.8.0 — 2026-12-01

- 新增**断网恢复后自动续传**：`tick` 在有活动任务时用直连 TCP 探测网络（不走代理，默认最多每 30 秒一次），发现“断开 → 恢复”后，立即重新排队因网络原因停下的 `retrying` / `failed` 任务。
- 任务新增 `stop_cause`（`network` / `stalled` / `error`）。网络原因的判定：日志里的连接/DNS/超时错误、aria2 退出码 2/6/19，或运行期间探测到过断网。网络正常时的 BT 停滞不算。
- `pause` 会记录 `paused_by: user`；自动续传永远不碰手动暂停的任务，`resume` 时清除。
- 限流：恢复处理之间至少 60 秒（`auto_resume_gap`）；同一任务按 1/2/4… 分钟（最长 1 小时）退避，每天最多 12 次（`auto_resume_max_per_day`）。`config set auto_resume off` 可关闭。
- 新增 `aria-dl net [--check]`；`ps` / `status` 显示 `auto_resume`（`armed` / `backoff` / `daily_cap` / `off`）。日志写在 `autoresume.log`。
- 识别更多 yt-dlp / gallery-dl 的网络错误文本（DNS 失败、连接中断、`Errno 50/51/60/61/65` 等）。

## 0.7.0 — 2026-11-30

- Instagram / X / Pinterest 图集默认走 gallery-dl；加 `--media` 仍可强制用 yt-dlp 下视频。
- 新增 `aria-dl cookies import FILE [--site]`：按站点保存 Netscape cookies（权限 0600），交给 yt-dlp / gallery-dl；内容不会打印或写入日志。
- 新增 rqbit（Apache-2.0）作为 BT 后备：aria2 在 `bt_metadata_timeout` 秒内（默认 600）拿不到 metadata 时，在同一目录改用 rqbit 重试。BT 绝不走代理。
- 接受 `.m3u8` / `.mpd`，交给 yt-dlp/ffmpeg；支持 `--referer` 与可重复的 `--header`。
- 失败或停滞的任务会按 2m / 5m / 15m / 30m / 60m 加抖动重试，次数有上限；`aria-dl ps` 会显示重试信息和引擎。新增 `stall_timeout`（默认 1200 秒）。
- 新增 `aria-dl sub add/list/rm/fetch`，可订阅 YouTube / Bilibili 频道，并用 download archive 去重。`aria-dl sub install-agent` 安装每天 03:00 的 LaunchAgent `com.damomind.aria-dl-sub`，不改已有的 launchd 任务。
- 新增 `aria-dl rules`：按站点配置清晰度、仅音频、字幕、嵌入封面/元数据、带 `{site}` 占位符的输出目录，添加任务时自动套用。
- `aria-dl selftest` 覆盖上述路由、代理隔离、cookie 导入、规则与订阅等逻辑。`aria-dl help` 指向本 README。

## 0.6.1 — 2026-11-30

- `aria-dl ps` 能解析带 `UL:` 字段的 aria2 进度行（此前正在下载的任务会显示成 stalled、没有速度）。
- `pause` 会先把状态写成暂停，再给进程发信号，并清理任务目录里残留的 aria2c，避免包装脚本退出时的 `tick` 把任务重新拉起。
- `ps` 中的任务名会做 URL 解码。

## 0.6.0 — 2026-11-30

- 每个磁力 / torrent 任务使用自己的 DHT 文件（可从已有的 dht.dat 引导）、DHT 入口，以及一份启动时校验过的精简 tracker 列表。
- 新增 `aria-dl ps`（`aria-dl status` 不带 ID 时相同）：列出所有正在运行的任务，包括 job 列表里没有的孤儿 aria2c。
- 新的 / 重新启动的 BT 任务可在 127.0.0.1 的随机端口上开本机 RPC（不对外），密钥不会打印。
- 新增 `aria-dl selftest`。
