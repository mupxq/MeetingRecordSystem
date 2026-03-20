python -m src.meeting_tool process -a ""


# 使用 URL 识别

  python -m src.meeting_tool recognize -u "https://你的音频URL.mp3"

# 完整流程

s  python -m src.meeting_tool process -u "https://meeting-record-harry.tos-cn-beijing.volces.com/test_company_AI_meeting_part_000.mp3" -o output/

test_company_AI_meeting_part_000.mp3


# 完整流程（语音识别 + 声纹标注）

  /Users/harry/trae/MeetingRecordSystem/venv/bin/python -m src.meeting_tool process -u
  "https://meeting-record-harry.tos-cn-beijing.volces.com/test_company_AI_meeting_part_000.mp3"


/Users/harry/trae/MeetingRecordSystem/venv/bin/python -m src.meeting_tool recognize -u "https://meeting-record-harry.tos-cn-beijing.volces.com/5-S5E24.mp3"



⏺ 笔聊笔记模式完整命令：

# 方式1：根据笔记名称自动查找（推荐）

  python -m src.meeting_tool dedao -n "企业AI学习小组活动：会议记录数据化任务布置与AI认知分享"

# 方式2：先列出所有笔记，找到名称后再指定笔记ID

  python -m src.meeting_tool dedao-list
  python -m src.meeting_tool dedao-note -n "1904604715219063064"

# 指定输出目录

  python -m src.meeting_tool dedao -n "企业AI学习小组活动" -o ./output

# 指定声纹库路径（可选，默认使用 wespeaker/voiceprint.index）

  python -m src.meeting_tool dedao -n "企业AI学习小组活动"
    --voiceprint-index ./wespeaker/voiceprint.index 
    --voiceprint-meta ./wespeaker/voiceprint_meta.json
