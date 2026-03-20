# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Meeting recording voiceprint recognition system that processes meeting audio through speech-to-text (ASR) and speaker identification. Supports direct audio URLs or integration with 笔聊 (Dedao) note-taking platform.

## Environment

**Always activate the virtual environment before running any commands:**
```bash
source venv/bin/activate
```

## Common Commands

```bash
# Full pipeline: ASR + voiceprint identification
python -m src.meeting_tool process -u "https://example.com/audio.mp3"

# ASR only
python -m src.meeting_tool recognize -u "https://example.com/audio.mp3"

# Voiceprint only (requires existing ASR result JSON)
python -m src.meeting_tool identify -a "audio.wav" -r result.json

# Dedao note mode - find by name
python -m src.meeting_tool dedao -n "企业AI学习小组活动"

# List all Dedao notes
python -m src.meeting_tool dedao-list

# Register voiceprint (from wespeaker subdirectory)
python -m wespeaker.voiceprint_faiss register -a <audio.wav> -n <Name>
```

## Architecture

### Core Modules

- **meeting_tool.py** - CLI entry point with subcommands: `process`, `recognize`, `identify`, `dedao`, `dedao-note`, `dedao-list`
- **volcengine_asr.py** - Volcengine ASR API client (submit task, query result, wait for completion)
- **dedao_api.py** - Dedao/Biji note platform API client (list notes, get detail, parse speaker segments)

### Voiceprint Subsystem (wespeaker/)

- **voiceprint_faiss.py** - FAISS-based voiceprint registration and search
- **voiceprint.index** - FAISS index file
- **voiceprint_meta.json** - Metadata mapping index entries to names

### Processing Flow

1. **Audio Input** → Download from URL or fetch from Dedao note
2. **ASR** → Volcengine API returns utterances with speaker labels and timestamps
3. **Segment Grouping** → Merge consecutive same-speaker utterances into continuous segments
4. **Voiceprint Identification** → For segments >15 seconds, extract embedding via wespeaker, search FAISS index
5. **Output** → JSON result + Markdown meeting record grouped by speaker

### Key Data Structures

- **ASR Result**: `{duration, segments: [{start, end, text, speaker, speaker_name}]}`
- **Dedao Parsed**: Speaker format is `🟢 说话人1 [HH:MM:SS]` extracted via regex in `parse_dedao_audio_content()`
- **Voiceprint**: numpy float32 embeddings, L2 normalized before FAISS search

## Configuration

Environment variables in `.env` (see `.env.example`):
- `APP_ID`, `ACCESS_TOKEN` - Volcengine ASR credentials
- `DEDAO_CLIENT_ID`, `DEDAO_AUTHORIZATION` - Dedao API credentials

## Dependencies

Core (`requirements.txt`): `python-dotenv`, `requests`

Optional (for voiceprint): `faiss-cpu`, `wespeaker` (install separately)
