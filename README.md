# video-scrub

视频元数据清理 Skill：把一条视频重建成「只有画面和声音」的干净文件，源片元数据一概不搬（GPS、设备型号、账号 ID、创建时间、章节、遥测轨），连码流里藏的 x264 SEI、AAC DSE 等 ffprobe 看不见的也堵死，字节级扫描验收。零依赖，只要 node（>=18）+ ffmpeg/ffprobe。

## 给 Agent 的安装方法

下载本仓的 `video-scrub-skill.zip`，解压后把 `video-scrub/` 整个目录放进你的 skills 目录（例如 `~/.muse/skills/` 或工作区 `skills/`），然后读其中的 `SKILL.md` 按说明使用。

直达下载：
https://raw.githubusercontent.com/oeaf/video-scrub/main/video-scrub-skill.zip

## 用法速览

- 默认 `--mode copy`：画面逐字节照搬，只重编音频，秒级完成。
- `--mode encode`：完整重编码，多杀掉码流域的残留。
- 验收：源片元数据字符串在输出文件里做字节级扫描，12 道门脚本确定性检查。

详细说明见仓内 `SKILL.md`（与 zip 内一致）。
