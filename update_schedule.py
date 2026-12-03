// Расписание группы ЭС-41 для Scriptable (iOS)
// Замените <ваш-логин> и <ваш-репозиторий> на ваши данные GitHub Pages:
const SCHEDULE_URL = "https://<ваш-логин>.github.io/<ваш-репозиторий>/es41_schedule.json";
const CACHE_FILE = "es41_schedule_cache.json";

const FALLBACK_DATA = {
  title: "04.12.2026 (пятница) · Неделя 2",
  group: "ЭС-41",
  source_file: "04.12.xlsx",
  updated_at: "кэш по умолчанию",
  lessons: [
    { pair: 1, subject: "Окно / нет пары", room: "", teacher: "" },
    { pair: 2, subject: "Окно / нет пары", room: "", teacher: "" },
    { pair: 3, subject: "Тех.диагностика и ремонт эл.оборудования", room: "2.208", teacher: "Дилигенская Н.М." },
    { pair: 4, subject: "Тех.диагностика и ремонт эл.оборудования", room: "2.208", teacher: "Дилигенская Н.М." },
    { pair: 5, subject: "Основы экономики", room: "5.104", teacher: "Баскакова Л.Н." },
    { pair: 6, subject: "Основы экономики", room: "5.104", teacher: "Баскакова Л.Н." }
  ]
};

function getCachePath() {
  const fm = FileManager.iCloud();
  return fm.joinPath(fm.documentsDirectory(), CACHE_FILE);
}

function readCache() {
  const fm = FileManager.iCloud();
  const path = getCachePath();
  if (fm.fileExists(path)) {
    try {
      return JSON.parse(fm.readString(path));
    } catch (e) {
      return null;
    }
  }
  return null;
}

function writeCache(data) {
  const fm = FileManager.iCloud();
  fm.writeString(getCachePath(), JSON.stringify(data, null, 2));
}

async function loadSchedule() {
  const hasValidUrl =
    SCHEDULE_URL &&
    !SCHEDULE_URL.includes("<ваш-логин>") &&
    !SCHEDULE_URL.includes("<ваш-репозиторий>");

  if (hasValidUrl) {
    try {
      // Добавляем параметр времени, чтобы CDN не отдавал устаревшую версию
      const bustUrl = `${SCHEDULE_URL}${SCHEDULE_URL.includes("?") ? "&" : "?"}t=${Date.now()}`;
      const req = new Request(bustUrl);
      req.timeoutInterval = 12;
      const json = await req.loadJSON();
      if (json && Array.isArray(json.lessons)) {
        writeCache(json);
        return json;
      }
    } catch (e) {
      // Если сеть недоступна или файл ещё не собрался — переходим к кэшу
    }
  }

  return readCache() || FALLBACK_DATA;
}

function isEmptyLesson(subject) {
  const s = (subject || "").trim().toLowerCase();
  return !s || s === "—" || s === "-" || s.includes("окно") || s.includes("нет пары");
}

function buildWidget(data) {
  const w = new ListWidget();
  w.backgroundColor = new Color("#111318");
  w.setPadding(12, 14, 12, 14);

  // Шапка виджета
  const top = w.addStack();
  top.layoutHorizontally();
  top.centerAlignContent();

  const grp = top.addText(`🎓 ${data.group || "ЭС-41"}`);
  grp.font = Font.boldSystemFont(14);
  grp.textColor = new Color("#64D2FF");

  top.addSpacer();

  const titleTxt = top.addText(data.title || "");
  titleTxt.font = Font.systemFont(10);
  titleTxt.textColor = new Color("#9AA0AC");
  titleTxt.lineLimit = 1;

  w.addSpacer(6);

  const allLessons = Array.isArray(data.lessons) ? data.lessons : [];
  const activeLessons = allLessons.filter(l => !isEmptyLesson(l.subject));
  const itemsToShow = activeLessons.length > 0 ? activeLessons : allLessons;

  if (itemsToShow.length === 0) {
    const empty = w.addText("Нет данных о занятиях");
    empty.font = Font.mediumSystemFont(12);
    empty.textColor = new Color("#9AA0AC");
    return w;
  }

  const maxRows = config.widgetFamily === "small" ? 3 : 6;

  for (const l of itemsToShow.slice(0, maxRows)) {
    const row = w.addStack();
    row.layoutHorizontally();
    row.centerAlignContent();

    const pairLabel = row.addText(`${l.pair} пара`);
    pairLabel.font = Font.monospacedSystemFont(10);
    pairLabel.textColor = new Color("#A5B4FC");

    row.addSpacer(6);

    const col = row.addStack();
    col.layoutVertically();

    const subjText = isEmptyLesson(l.subject) ? "Нет пары" : l.subject;
    const subj = col.addText(subjText);
    subj.font = Font.semiboldSystemFont(11);
    subj.textColor = isEmptyLesson(l.subject) ? new Color("#7B8190") : Color.white();
    subj.lineLimit = 1;

    const metaParts = [
      l.room ? `Ауд. ${l.room}` : "",
      l.teacher || ""
    ].filter(Boolean);

    if (metaParts.length > 0) {
      const meta = col.addText(metaParts.join(" · "));
      meta.font = Font.systemFont(9.5);
      meta.textColor = new Color("#9AA0AC");
      meta.lineLimit = 1;
    }

    w.addSpacer(4);
  }

  // Подвал с источником / временем обновления
  if (config.widgetFamily !== "small" && (data.source_file || data.updated_at)) {
    w.addSpacer();
    const footerParts = [
      data.source_file ? `Файл: ${data.source_file}` : "",
      data.updated_at ? `Обн.: ${data.updated_at}` : ""
    ].filter(Boolean);

    const footer = w.addText(footerParts.join(" · "));
    footer.font = Font.systemFont(8.5);
    footer.textColor = new Color("#666C7A");
    footer.lineLimit = 1;
  }

  return w;
}

const scheduleData = await loadSchedule();
const widget = buildWidget(scheduleData);

if (config.runsInWidget) {
  Script.setWidget(widget);
  Script.complete();
} else {
  if (config.widgetFamily === "small") {
    await widget.presentSmall();
  } else if (config.widgetFamily === "large") {
    await widget.presentLarge();
  } else {
    await widget.presentMedium();
  }
}

