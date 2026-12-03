from datetime import datetime
from io import BytesIO
import json
import re
from urllib.parse import urlencode
import pandas as pd
import requests

PUBLIC_URL = "https://disk.yandex.ru/d/FGGVoohwo53WCg"
API_RESOURCES = "https://cloud-api.yandex.net/v1/disk/public/resources"
API_DOWNLOAD = "https://cloud-api.yandex.net/v1/disk/public/resources/download"
GROUP_NAME = "ЭС-41"


def extract_date_key(name: str) -> datetime:
    """Извлекает дату вида ДД.ММ или ДД.ММ.ГГГГ из имени файла."""
    match = re.search(r"(\d{2})\.(\d{2})(?:\.(\d{4}))?", name)
    if not match:
        return datetime.min
    day, month = int(match.group(1)), int(match.group(2))
    year = int(match.group(3)) if match.group(3) else datetime.now().year
    try:
        return datetime(year, month, day)
    except ValueError:
        return datetime.min


def get_latest_xlsx_download_url(public_url: str) -> tuple[str, str]:
    resp = requests.get(
        f"{API_RESOURCES}?{urlencode({'public_key': public_url, 'limit': 100})}",
        timeout=20,
    )
    resp.raise_for_status()
    items = resp.json().get("_embedded", {}).get("items", [])

    xlsx_files = [
        item
        for item in items
        if item.get("type") == "file" and item.get("name", "").lower().endswith(".xlsx")
    ]
    if not xlsx_files:
        raise RuntimeError("В публичной папке Яндекс.Диска не найдено .xlsx файлов")

    xlsx_files.sort(
        key=lambda item: (extract_date_key(item.get("name", "")), item.get("modified", "")),
        reverse=True,
    )
    latest = xlsx_files[0]
    file_name = latest["name"]
    file_path = latest["path"]

    dl_resp = requests.get(
        f"{API_DOWNLOAD}?{urlencode({'public_key': public_url, 'path': file_path})}",
        timeout=20,
    )
    dl_resp.raise_for_status()
    return file_name, dl_resp.json()["href"]


def parse_group_schedule(xlsx_bytes: bytes, group_name: str = GROUP_NAME) -> dict:
    xls = pd.ExcelFile(BytesIO(xlsx_bytes))
    sheet_name = xls.sheet_names[0]
    df = pd.read_excel(BytesIO(xlsx_bytes), sheet_name=sheet_name, header=None)

    title_line1 = str(df.iat[0, 0]).strip() if pd.notna(df.iat[0, 0]) else ""
    title_line2 = str(df.iat[1, 0]).strip() if pd.notna(df.iat[1, 0]) else ""
    title = f"{title_line2} ({title_line1})".strip(" ()")

    group_pos = None
    for r in range(df.shape[0]):
        for c in range(df.shape[1]):
            val = df.iat[r, c]
            if pd.notna(val) and str(val).strip().upper() == group_name.upper():
                group_pos = (r, c)
                break
        if group_pos:
            break

    if not group_pos:
        raise ValueError(f"Группа {group_name} не найдена на листе {sheet_name}")

    g_row, g_col = group_pos
    lessons = []
    r = g_row + 1
    while r + 1 < df.shape[0]:
        row_labels = " ".join(str(x) for x in df.iloc[r, :3] if pd.notna(x))
        if "группа" in row_labels.lower():
            break

        pair_num = df.iat[r, 0]
        if pd.notna(pair_num):
            try:
                pair_idx = int(float(pair_num))
            except ValueError:
                r += 1
                continue

            subj = df.iat[r, g_col]
            room = df.iat[r, g_col + 2] if g_col + 2 < df.shape[1] else None
            teacher = df.iat[r + 1, g_col]

            lessons.append(
                {
                    "pair": pair_idx,
                    "subject": str(subj).strip() if pd.notna(subj) else "Окно / нет пары",
                    "room": str(room).strip() if pd.notna(room) else "",
                    "teacher": str(teacher).strip() if pd.notna(teacher) else "",
                }
            )
            r += 2
        else:
            r += 1

    return {
        "title": title,
        "group": group_name,
        "updated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "lessons": lessons,
    }


def main() -> None:
    file_name, download_url = get_latest_xlsx_download_url(PUBLIC_URL)
    xlsx_bytes = requests.get(download_url, timeout=30).content
    schedule = parse_group_schedule(xlsx_bytes, GROUP_NAME)
    schedule["source_file"] = file_name

    with open("es41_schedule.json", "w", encoding="utf-8") as f:
        json.dump(schedule, f, ensure_ascii=False, indent=2)

    print(f"Обновлено из файла: {file_name}")


if __name__ == "__main__":
    main()

