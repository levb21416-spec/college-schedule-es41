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

ROOM_PATTERN = re.compile(
    r"^(?:каб\.?|ауд\.?)?\s*\d{1,2}\.\d{2,3}[а-яА-Яa-zA-Z]?$",
    re.IGNORECASE,
)


def clean_cell(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).replace("\r\n", "\n").replace("\r", "\n").strip()


def normalize_room_candidate(val) -> str:
    s = clean_cell(val)
    if not s:
        return ""
    # Склеиваем разорванные номера вида "2.20\n8" -> "2.208"
    compact = re.sub(r"\s*\n\s*", "", s)
    if ROOM_PATTERN.match(compact):
        return re.sub(r"^(?:каб\.?|ауд\.?)\s*", "", compact, flags=re.IGNORECASE)
    return ""


def extract_room_for_pair(
    df: pd.DataFrame, r: int, g_col: int, fallback_col: int | None = None
) -> tuple[str, set[tuple[int, int]]]:
    used_cells: set[tuple[int, int]] = set()
    search_cols: list[int] = []

    if fallback_col is not None and 0 <= fallback_col < df.shape[1]:
        search_cols.append(fallback_col)

    # Сканируем окрестность столбца группы на случай сдвига кабинета в другой столбец
    for c in range(max(0, g_col - 1), min(df.shape[1], g_col + 6)):
        if c not in search_cols:
            search_cols.append(c)

    for rr in (r, r + 1):
        if rr >= df.shape[0]:
            continue
        for c in search_cols:
            room_val = normalize_room_candidate(df.iat[rr, c])
            if room_val:
                used_cells.add((rr, c))
                return room_val, used_cells

    return "", used_cells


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

    title_line1 = clean_cell(df.iat[0, 0]) if df.shape[0] > 0 and df.shape[1] > 0 else ""
    title_line2 = clean_cell(df.iat[1, 0]) if df.shape[0] > 1 and df.shape[1] > 0 else ""
    title = f"{title_line2} ({title_line1})".strip(" ()")

    group_pos = None
    for r in range(df.shape[0]):
        for c in range(df.shape[1]):
            if clean_cell(df.iat[r, c]).upper() == group_name.upper():
                group_pos = (r, c)
                break
        if group_pos:
            break

    if not group_pos:
        raise ValueError(f"Группа {group_name} не найдена на листе {sheet_name}")

    g_row, g_col = group_pos
    fallback_room_col = g_col + 3 if g_col + 3 < df.shape[1] else (
        g_col + 2 if g_col + 2 < df.shape[1] else None
    )

    lessons = []
    r = g_row + 1
    while r + 1 < df.shape[0]:
        row_labels = " ".join(clean_cell(df.iat[r, c]) for c in range(min(3, df.shape[1])))
        if "группа" in row_labels.lower():
            break

        pair_raw = clean_cell(df.iat[r, 0])
        if pair_raw:
            try:
                pair_idx = int(float(pair_raw))
            except ValueError:
                r += 1
                continue

            room_str, used_cells = extract_room_for_pair(df, r, g_col, fallback_room_col)

            subj_raw = "" if (r, g_col) in used_cells else clean_cell(df.iat[r, g_col])
            teacher_raw = (
                "" if (r + 1, g_col) in used_cells else clean_cell(df.iat[r + 1, g_col])
            )

            subj_clean = re.sub(r"\s*\n\s*", " ", subj_raw).strip()
            teacher_clean = re.sub(r"\s*\n\s*", " ", teacher_raw).strip()

            lessons.append(
                {
                    "pair": pair_idx,
                    "subject": subj_clean if subj_clean else "Окно / нет пары",
                    "room": room_str,
                    "teacher": teacher_clean,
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

