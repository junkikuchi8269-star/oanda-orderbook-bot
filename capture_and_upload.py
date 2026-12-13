import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from playwright.sync_api import sync_playwright

TARGET_URL = "https://www.oanda.jp/lab-education/oanda_lab/oanda_rab/open_position/"
FOLDER_ID = os.environ["GDRIVE_FOLDER_ID"]
SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def get_drive_service():
    token_json = os.environ.get("GDRIVE_TOKEN_JSON")
    if token_json:
        creds = Credentials.from_authorized_user_info(json.loads(token_json), SCOPES)
    else:
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())

    return build("drive", "v3", credentials=creds)


def capture_screenshot(out_path: Path):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1200})
        page = context.new_page()
        page.goto(TARGET_URL, wait_until="domcontentloaded", timeout=30000)
        # グラフの描画完了を待つ（描画が間に合わない場合は 6000〜8000 に増やす）
        page.wait_for_timeout(5000)

        # グラフ（canvas または svg）があればその位置を基準にする
        chart = page.locator("canvas, svg").first
        if chart.count() > 0:
            chart.scroll_into_view_if_needed()
            page.wait_for_timeout(1500)
            box = chart.bounding_box()
            if box:
                # グラフの少し上から左右のグラフ全体が入る範囲を切り抜く
                clip_area = {
                    "x": max(0, box["x"] - 40),
                    "y": max(0, box["y"] - 120),
                    "width": 1150,
                    "height": 760,
                }
                page.screenshot(path=str(out_path), clip=clip_area)
                browser.close()
                return

        # 見つからない場合は画面上部からそのまま保存
        page.screenshot(path=str(out_path), full_page=False)
        browser.close()


def upload_to_drive(file_path: Path, folder_id: str):
    service = get_drive_service()
    file_metadata = {
        "name": file_path.name,
        "parents": [folder_id],
    }
    media = MediaFileUpload(str(file_path), mimetype="image/png", resumable=True)
    uploaded = (
        service.files()
        .create(body=file_metadata, media_body=media, fields="id, webViewLink")
        .execute()
    )
    print(f"Uploaded: {file_path.name} -> {uploaded.get('webViewLink')}")


if __name__ == "__main__":
    jst = timezone(timedelta(hours=9))
    timestamp = datetime.now(jst).strftime("%Y%m%d_%H%M%S")
    img_path = Path(f"orderbook_{timestamp}.png")

    capture_screenshot(img_path)
    upload_to_drive(img_path, FOLDER_ID)
