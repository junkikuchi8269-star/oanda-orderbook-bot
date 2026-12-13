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
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.goto(TARGET_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(4000)

        # 「オープンオーダー」を含む親の枠要素を探してその部分だけ撮る例
        heading = page.get_by_text("オープンオーダー", exact=False).first
        # 必要に応じて上位の枠要素（例: グラフ全体を包むdiv）を指定する
        target_box = heading.locator("xpath=ancestor::div[contains(@class, 'row') or position()<=6]").last

        if heading.count() > 0:
            heading.scroll_into_view_if_needed()
            page.wait_for_timeout(1000)
            # 要素単体をスクショ（余計なヘッダーや左メニューが写りにくくなる）
            heading.locator("xpath=../..").screenshot(path=str(out_path))
        else:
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
