# EM 目录拆分与作者/管理器流程

远程目录：
- monster-models/catalog/index.json：schema:1、轻量 models（包括 nested sourceForms）、groups（EM、固定相对路径、size、sha256、真实成员ID）、legacySha、legacySize、legacyBlob。
- monster-models/catalog/groups/em001.json 等：schema:1 与该族完整 models。以原 variantOf 根 EM 为准，sourceForms 继续在真实锚点内保存；非EM鹭鹰龙的 ch07/ch04_900_0000 都在 em1164.json，真实ID不改。
- monster-models/catalog.json：严格同源、面向旧客户端和旧管理器。

首次发布使用 split_catalog.py split <完整旧 catalog.json> <暂存目录>，之后每个怪物组 JSON 为作者入口。编辑、增减合法组文件后运行 split_catalog.py assemble <monster-models根目录> [新的暂存目录]，重建摘要索引与 legacy，再执行 split_catalog.py verify <暂存目录>。所有新/改/删组、索引、legacy 必须同一次仓库提交；不要单独发布部分 files 或直接改 SHA。旧管理器若暂时仍写 legacy，新客户端刷新会轻量比较 GitHub 目录记录的 catalog.json Git blob SHA，并在不一致时走 legacy，不下载所有组。新管理器应统一提交三部分。

新版读索引后只使用摘要显示/筛选/识别下载及校验大小；选定模型才后台读取这一 EM 组，sha256/size/路径/成员/摘要完全验证通过后才进入渲染。组以内容SHA缓存；组失效时可读同一 revision 的 legacy；不能将摘要、过期或混合版本用于渲染。组内切换复用已验证完整组内存。相同文件/sha/size仍复用旧下载；多怪场景也只在添加已下载模型时解析对应组。旧应用仍读 catalog.json。离线新首次未读过的组需完整旧目录同版本已缓存，或恢复网络下载。轻量 Git metadata 检查暂不可用时不能保证立刻发现旧管理器单文件更新，下一次刷新恢复后会检查；推荐迁移到原子生成流程。

现有协议上限：摘要及单组各512KiB，模型目录32条在当前版本无需增加此限；原有独立大型 bodyConfiguration 等仍保留真实资产引用，不嵌入组。新增组必须是真正有效的规范EM与真实形态ID。
