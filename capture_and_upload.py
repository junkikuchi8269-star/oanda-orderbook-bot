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
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = context.new_page()
        page.goto(TARGET_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(5000)

        # 「USD/JPY」の選択欄を見つけて、そこからさらに下へスクロールする
        selector = page.get_by_text("USD/JPY").first
        if selector.count() > 0:
            selector.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            page.evaluate("window.scrollBy(0, 550)")
        else:
            # 見つからない場合はページ上部から一気に約950px下へスクロール
            page.evaluate("window.scrollTo(0, 950)")

        # グラフの描画完了を待つ
        page.wait_for_timeout(2000)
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
