# 背景音乐配置

本目录维护可选的音乐目录，适用于单怪观察和沙盒模式。只添加有权公开分发的音频。用户自己导入的本地音频不进入公共目录。

## catalog.json

根对象 `schema: 1`、`tracks`（最多 192 条）。每行包含：

| 字段 | 说明 |
|---|---|
| id | 唯一稳定 ID；bgm- 前缀，勿使用 local- |
| title | 显示标题，1–80 字符 |
| file | 文件名及格式后缀，ASCII 字母/数字/短横线/下划线 |
| releaseTag | 空串表示 tracks/ 下仓库文件；valstrax-bgm 表示指定 Release 附件 |
| sha / size | 文件完整 SHA-256（小写 64 位）及实际字节数 |
| format | 文件后缀对应格式 |
| models | 绑定的怪物完整 ID 或 EM 族；空数组为手动选择 |

支持的文件扩展名：mp3、ogg、wav、flac、m4a、aac、opus、amr、mp4、mkv、mka、aiff、aif、3gp、3gpp、3g2、webm、ac3、eac3、alac、caf、wma、mid、midi。Android 实际解码能力依赖设备与编码，验收时须实际播放。大音频优先存 Release 附件：仓库文件限 100 MiB，客户端附件长度限 2 GiB−1 字节，平台附件自身限制仍适用。

## 验收

核验文件、SHA、大小、唯一 ID 与文件路径；下载后验证实际格式和播放。绑定完整模型优先于 EM 族；生成新怪物时按最新匹配曲目切换，手动选择独立于绑定模式。检查暂停、关闭、循环、音量、离开页面和后台恢复。用户原始音乐保持独立。
