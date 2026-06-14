# Relive 路線影片生成器

匯入含時間的 GPS 軌跡與照片，生成類似 [Relive](https://www.relive.cc/) 的動態路線影片。可設定 **9:16 / 16:9** 比例與 **720p / 1080p** 畫質。

## 功能

- 支援 **GPX**、**CSV** GPS 軌跡（需含時間戳）
- 依照片 **EXIF 拍攝時間** 自動對應到軌跡位置
- OpenStreetMap 地圖底圖、路線動態繪製、鏡頭跟隨
- 沿途照片縮圖面板、時間 / 距離 / 進度資訊列
- 輸出 **MP4 (H.264)**，可選 16:9 / 9:16、720p / 1080p

## 安裝

```bash
cd Relive
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

需要 Python 3.10+。影片編碼會自動使用 `imageio-ffmpeg` 內建的 FFmpeg。

## 圖形介面

```bash
python main.py
```

1. 選擇 GPS 檔案（`.gpx` 或 `.csv`）
2. （可選）選擇照片資料夾或檔案
3. 設定影片比例、畫質、長度、FPS
4. 按「生成影片」

## 命令列

```bash
python cli.py samples/demo_route.gpx -o output/demo.mp4 --preset "16:9 720p" --duration 20
```

### 參數

| 參數 | 說明 |
|------|------|
| `gps` | GPS 軌跡檔路徑 |
| `-o, --output` | 輸出 MP4 路徑 |
| `-p, --photos` | 照片檔或資料夾（可多個） |
| `--preset` | `16:9 1080p` / `16:9 720p` / `9:16 1080p` / `9:16 720p` |
| `--duration` | 影片秒數（預設 60） |
| `--fps` | 影格率（預設 30） |

## GPS 資料格式

### GPX

一般運動手錶、Strava 匯出的 `.gpx` 即可，軌跡點需含 `<time>`。

### CSV

需包含標題列，欄位名稱（不分大小寫）：

- `latitude` 或 `lat`
- `longitude` 或 `lon` / `lng`
- `time` 或 `timestamp`（ISO 8601，例如 `2026-06-14T08:00:00Z`）
- 可選：`elevation` / `ele` / `alt`

## 照片匹配

程式讀取照片的 `DateTimeOriginal` EXIF 時間，對應到 GPS 軌跡上最接近的時間點。照片拍攝時間須落在軌跡起訖時間內。

## 輸出解析度

| 預設 | 寬 × 高 |
|------|---------|
| 16:9 1080p | 1920 × 1080 |
| 16:9 720p | 1280 × 720 |
| 9:16 1080p | 1080 × 1920 |
| 9:16 720p | 720 × 1280 |

## 打包成 .exe（Windows）

```powershell
cd Relive
.venv\Scripts\activate
pip install -r requirements-build.txt
pyinstaller ReliveVideoGenerator.spec
```

完成後執行檔位於 `dist\ReliveVideoGenerator.exe`。首次執行解壓較慢屬正常現象；生成影片時仍需連線以下載地圖。

## 注意事項

- 首次渲染會下載 OpenStreetMap 圖資，需連線網路
- 地圖底圖只下載一次並快取，渲染速度較舊版大幅提升
- 1080p、60 秒、30 FPS 約 1800 張畫面，生成可能需要數分鐘
- 若只要快速預覽，可先用 `--preset "16:9 720p" --duration 15` 測試

## 授權

地圖資料 © [OpenStreetMap](https://www.openstreetmap.org/copyright) 貢獻者。
