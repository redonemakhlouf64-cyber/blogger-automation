import os
import sys
import time

from bs4 import BeautifulSoup
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

FILE_PATH = "index.html"
TITLE = "صفحة الهبوط الجديدة"
LABEL = "landing-page"
SCOPES = ["https://www.googleapis.com/auth/blogger"]


def call(req):
    """Execute a request, retrying transient Blogger API failures."""
    for attempt in range(5):
        try:
            return req.execute()
        except HttpError as e:
            if e.resp.status in (429, 500, 502, 503) and attempt < 4:
                time.sleep(2 ** attempt)
                continue
            raise


def get_env(name):
    value = os.environ.get(name)
    if not value:
        print(f"خطأ: المتغير {name} غير موجود.")
        sys.exit(1)
    return value


def load_body(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            html = f.read()
    except FileNotFoundError:
        print(f"خطأ: الملف {path} غير موجود.")
        sys.exit(1)

    soup = BeautifulSoup(html, "html.parser")
    return soup.body.decode_contents() if soup.body else html


def main():
    client_id = get_env("BLOGGER_CLIENT_ID")
    client_secret = get_env("BLOGGER_CLIENT_SECRET")
    refresh_token = get_env("BLOGGER_REFRESH_TOKEN")
    blog_id = get_env("BLOGGER_BLOG_ID")

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES,
    )
    service = build("blogger", "v3", credentials=creds)

    post_body = {
        "kind": "blogger#post",
        "title": TITLE,
        "content": load_body(FILE_PATH),
        "labels": [LABEL],
    }

    # Idempotency without any state file: find the post by its unique label.
    try:
        existing = call(
            service.posts().list(blogId=blog_id, labels=LABEL, maxResults=10)
        ).get("items", [])
    except RefreshError as e:
        print(
            "خطأ: تعذّر الحصول على رمز وصول من Google (invalid_grant).\n"
            f"التفاصيل: {e}\n"
            "تحقق من صحة BLOGGER_REFRESH_TOKEN، ومن أن شاشة الموافقة (OAuth consent screen) "
            "منشورة وليست في وضع Testing — وإلا تنتهي صلاحية الرمز بعد 7 أيام."
        )
        sys.exit(1)
    post_id = existing[0]["id"] if existing else None

    try:
        if post_id:
            print(f"جاري تحديث المنشور رقم: {post_id}")
            response = call(
                service.posts().update(
                    blogId=blog_id, postId=post_id, body=post_body
                )
            )
        else:
            print("جاري إنشاء منشور جديد...")
            response = call(
                service.posts().insert(blogId=blog_id, body=post_body)
            )
    except HttpError as e:
        # The post was deleted or the ID no longer exists: recreate it.
        if post_id and e.resp.status == 404:
            print("المنشور السابق غير موجود، سيتم إنشاء منشور جديد.")
            response = call(
                service.posts().insert(blogId=blog_id, body=post_body)
            )
        else:
            print(f"حدث خطأ أثناء النشر: {e}")
            sys.exit(1)

    print(f"تم النشر بنجاح! رابط المنشور: {response.get('url')}")


if __name__ == "__main__":
    main()
