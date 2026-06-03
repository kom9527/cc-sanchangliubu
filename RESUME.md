三省六部 · 重启断点
===================

重启后，CC 会自动读取 memory/six-ministries-deployment-progress.md
也可直接告诉 CC："继续三省六部第一期建设"。

当前进度：
  ✅ 户部 — 完成，测试通过
  ⏸️ 吏部 — 基础设施就绪，迁移待完成
  ⏸️ 测试验证 + 总战报 — 待完成

依赖服务（需重启后确认）：
  - PostgreSQL (端口 5432)
  - Ollama (ollama serve)

Ollama 模型：
  - nomic-embed-text (嵌入)
  - qwen2.5:0.5b (LLM)

待解决：
  - Ollama 嵌入 API 长时间运行后超时 → 重启后排查根因
