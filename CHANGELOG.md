# Changelog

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
