# Video Tool (MVP Skeleton)

Desktop app using PySide6 for:
- Downloading videos from YouTube/Douyin via URL
- Downloading channel/profile videos in batch with limit
- Basic video editing tasks (trim, merge)
- Queue-based batch processing

## Quick Start

1. Install dependencies:
   pip install -r requirements.txt

2. Make sure FFmpeg is available in PATH:
   ffmpeg -version

3. Run app:
   python main.py

## Project Structure

- main.py: Entry point
- config/: settings and defaults
- app/ui/: Main window, tabs, widgets
- app/core/: downloader, editor, queue, batch processor
- app/services/: youtube/douyin and platform detector
- app/workers/: background worker for queue processing
- app/models/: task models and enums
- app/utils/: logger, filesystem utils, event hub

## Current MVP Notes

- Download engine uses yt-dlp.
- Edit engine uses ffmpeg subprocess.
- Queue UI is connected to live progress events.
- Channel detection is URL-based and can be extended.
- Douyin extraction behavior depends on yt-dlp extractor availability.

## Next Steps

- Add cookie file support per platform
- Add real video preview player (QMediaPlayer)
- Persist queue/history to SQLite
- Add retry and pause/resume controls
