# 文字 NPC Demo

独立模拟 50 个 NPC 在简化地图上的行为。人物按路径移动，头顶显示当前目的和动作。寻路、座位和物件占用、多人协调、交易、持物和中断都由模拟状态推进。当前有 96 个启用行为，`adjust_clothes` 暂停用。正式街景仍使用自己的 NPC 系统，是否接入以后再决定。

## 运行和检查

在 Godot 里打开 `res://scenes/text_behavior_test/level.tscn`，按 F6 运行。空格暂停，R 重来，T 触发跌倒，滚轮缩放，拖动平移，F 复位。

在 `godot/` 目录下运行：

```powershell
godot --headless --path . -s res://tools/check_text_behavior.gd
godot --headless --path . -s res://tools/scan_text_behavior.gd -- --seconds=240
python tools/audit_text_behavior.py
```

## 增加行为

运行数据在 [table.json](../../godot/npc/text_behavior/table.json)。已有动作时只加一条 `rows`，例如 `"idle": {"base": 1.2, "action": "stand_idle"}`。新动作再补一条 `actions`，填 `label`、`mode`、`posture` 和实际需要的手、工具或位置条件。纯文字动作可写 `"clip": null`。

拿工具、占用设施、多人和多步行为优先复用已有模板和步骤。共用执行器负责准备、寻路、资源分配、中断和提交结果。只有场景需要提供新设施、物件或测试事件时才改 [demo.json](../../godot/scenes/text_behavior_test/demo.json)。
