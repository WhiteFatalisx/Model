# 模型资料

- [轻量索引](catalog/index.json)
- [按 EM 分组的完整配置](catalog/groups/)
- [兼容旧版本的完整目录](catalog.json)
- [完整目录 Schema](catalog.schema.json)
- [索引 Schema](catalog/index.schema.json)
- [资源接入规范](CONTRIBUTING.md)
- [导出与校验工具](../tools/catalog/)
- [验证记录及技术说明](../docs/)

以组文件中的真实资源身份为准。索引只用于浏览、筛选和定位；模型配置在查看时按需载入。不得单独修改索引内的哈希或大小，必须由生成工具重算。

历史的 CONTRIBUTING_AI.md 保留为完整兼容副本；已有验证器的命令和位置不变。模型二进制仍由已配置 Release 提供。
