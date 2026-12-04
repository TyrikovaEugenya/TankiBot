import sys
import os
import time
import ctypes
import datetime
from typing import List, Dict, Any

# ----------------------------------------------------------------------
# Проверка версии Python (минимальная — 3.11)
# ----------------------------------------------------------------------
if sys.version_info < (3, 11):
    print(
        f"Требуется Python 3.11 или выше. У вас установлена версия "
        f"{sys.version_info.major}.{sys.version_info.minor}."
    )
    sys.exit(1)

# ----------------------------------------------------------------------
# Проверка импорта всех обязательных библиотек
# ----------------------------------------------------------------------
missing_libs = []
try:
    import cv2
except ImportError:
    missing_libs.append("opencv-python")
try:
    import numpy as np
except ImportError:
    missing_libs.append("numpy")
try:
    import mss
except ImportError:
    missing_libs.append("mss")

if missing_libs:
    print("Отсутствуют следующие обязательные библиотеки:")
    for lib in missing_libs:
        print(f"  - {lib}")
    print("\nДля установки выполните команду:")
    print(f"  pip install {' '.join(missing_libs)}")
    sys.exit(1)

# ----------------------------------------------------------------------
# Проверка работоспособности ключевых компонентов
# ----------------------------------------------------------------------
def check_opencv() -> bool:
    try:
        test_img = np.zeros((10, 10, 3), dtype=np.uint8)
        gray = cv2.cvtColor(test_img, cv2.COLOR_BGR2GRAY)
        return True
    except Exception as e:
        print(f"Ошибка при проверке OpenCV: {e}")
        return False

def check_mss() -> bool:
    try:
        sct = mss.MSS()
        sct.close()
        return True
    except Exception as e:
        print(f"Ошибка при создании экземпляра MSS: {e}")
        return False

def check_numpy() -> bool:
    try:
        _ = np.array([1, 2, 3])
        return True
    except Exception as e:
        print(f"Ошибка при проверке NumPy: {e}")
        return False

def check_winapi() -> bool:
    try:
        ctypes.windll.user32.SendInput
        return True
    except AttributeError:
        print("Ошибка: не удалось найти функцию SendInput в user32.dll.")
        return False
    except Exception as e:
        print(f"Ошибка при проверке WinAPI: {e}")
        return False


# ----------------------------------------------------------------------
# Конфигурация – шаблоны кнопки "That Right"
# ----------------------------------------------------------------------
# Пути строятся относительно папки где лежит этот скрипт
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_IMAGES_DIR = os.path.join(_SCRIPT_DIR, "картинки_обучение")

# Общая папка логов (фиксированный путь)
_LOGS_DIR = r"C:\!code\обучение\logs_education"

TEMPLATE_PATHS: List[str] = [
    os.path.join(_IMAGES_DIR, "button_ThatRight_var1.png"),
    os.path.join(_IMAGES_DIR, "button_ThatRight_var2.png"),
    os.path.join(_IMAGES_DIR, "button_ThatRight_var3.png"),
    os.path.join(_IMAGES_DIR, "button_ThatRight_var4.png"),
    os.path.join(_IMAGES_DIR, "button_ThatRight_var5.png"),
    os.path.join(_IMAGES_DIR, "button_ThatRight_var6.png"),
    os.path.join(_IMAGES_DIR, "button_ThatRight_var7.png"),
    os.path.join(_IMAGES_DIR, "button_ThatRight_var8.png"),
    os.path.join(_IMAGES_DIR, "button_ThatRight_var9.png"),
    os.path.join(_IMAGES_DIR, "button_ThatRight_var10.png"),
]

MATCH_THRESHOLD: float = 0.88
ROI_PADDING: int = 150
CLICK_BURST_SIZE: int = 3
VERIFY_TIMEOUT: float = 3.0
MAX_IDLE_SLEEP_MS: float = 2.0 / 1000.0
USE_GRAYSCALE: bool = True
ENABLE_ROI: bool = True
ENABLE_CLICK_LOG: bool = True
VERBOSE_LOG: bool = True


# ----------------------------------------------------------------------
# Логгер (пишет в общую папку логов)
# ----------------------------------------------------------------------
class HelperLogger:
    def __init__(self, name: str):
        os.makedirs(_LOGS_DIR, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self._path = os.path.join(_LOGS_DIR, f"{name}_{ts}.log")
        self._fh = open(self._path, "w", encoding="utf-8")

    def log(self, msg: str):
        ts = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        line = f"[{ts}] {msg}"
        print(line)
        self._fh.write(line + "\n")
        self._fh.flush()

    def close(self):
        try:
            self._fh.close()
        except Exception:
            pass


_LOGGER = None


def log(msg: str):
    if _LOGGER:
        _LOGGER.log(msg)


# ----------------------------------------------------------------------
# Загрузка изображений с полной поддержкой Unicode
# ----------------------------------------------------------------------
def load_image_grayscale(path: str) -> np.ndarray:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Не найден файл: {path}")
    try:
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise ValueError(f"Не удалось декодировать изображение: {path}")
        return img
    except Exception as e:
        raise IOError(f"Ошибка загрузки изображения {path}: {e}")


# ----------------------------------------------------------------------
# WinAPI (SendInput)
# ----------------------------------------------------------------------
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_ABSOLUTE = 0x8000

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]

class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]

class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("union", _INPUT_UNION)]

SendInput = ctypes.windll.user32.SendInput
SendInput.argtypes = (ctypes.c_uint, ctypes.POINTER(INPUT), ctypes.c_int)
SendInput.restype = ctypes.c_uint

def _create_mouse_input(dx, dy, dw_flags):
    event = INPUT()
    event.type = INPUT_MOUSE
    mi = event.union.mi
    mi.dx = dx
    mi.dy = dy
    mi.mouseData = 0
    mi.dwFlags = dw_flags
    mi.time = 0
    mi.dwExtraInfo = None
    return event

def send_mouse_move(x, y, screen_w, screen_h):
    norm_x = int(x * 65535 / (screen_w - 1)) if screen_w > 1 else 0
    norm_y = int(y * 65535 / (screen_h - 1)) if screen_h > 1 else 0
    move = _create_mouse_input(norm_x, norm_y, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE)
    SendInput(1, ctypes.byref(move), ctypes.sizeof(move))

def send_mouse_click():
    down = _create_mouse_input(0, 0, MOUSEEVENTF_LEFTDOWN)
    up = _create_mouse_input(0, 0, MOUSEEVENTF_LEFTUP)
    SendInput(1, ctypes.byref(down), ctypes.sizeof(down))
    SendInput(1, ctypes.byref(up), ctypes.sizeof(up))

def perform_click_burst(x, y, count, screen_w, screen_h):
    send_mouse_move(x, y, screen_w, screen_h)
    for _ in range(count):
        send_mouse_click()


# ----------------------------------------------------------------------
# Загрузка шаблонов
# ----------------------------------------------------------------------
TemplateInfo = Dict[str, Any]

def load_templates(paths):
    templates = []
    for path in paths:
        try:
            img = load_image_grayscale(path)
        except (FileNotFoundError, IOError) as e:
            log(f"ОШИБКА: {e}")
            sys.exit(1)
        h, w = img.shape[:2]
        templates.append({"name": os.path.basename(path), "image": img, "w": w, "h": h})
    return templates


# ----------------------------------------------------------------------
# Захват экрана
# ----------------------------------------------------------------------
def capture_screen(sct):
    monitor = sct.monitors[1]
    sct_img = sct.grab(monitor)
    gray = cv2.cvtColor(np.array(sct_img), cv2.COLOR_BGRA2GRAY)
    return gray

def capture_roi(sct, roi):
    sct_img = sct.grab(roi)
    gray = cv2.cvtColor(np.array(sct_img), cv2.COLOR_BGRA2GRAY)
    return gray


# ----------------------------------------------------------------------
# Поиск шаблонов
# ----------------------------------------------------------------------
def find_best_match(gray_frame, templates, threshold, offset_x=0, offset_y=0):
    start_t = time.perf_counter()
    best_val = -1.0
    best_template = None
    best_loc = (0, 0)

    for tmpl in templates:
        result = cv2.matchTemplate(gray_frame, tmpl["image"], cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)
        if max_val > best_val:
            best_val = max_val
            best_template = tmpl
            best_loc = max_loc

    elapsed = time.perf_counter() - start_t

    if best_val < threshold or best_template is None:
        return None, 0.0, (0, 0), elapsed

    cx = best_loc[0] + best_template["w"] // 2 + offset_x
    cy = best_loc[1] + best_template["h"] // 2 + offset_y
    return best_template, best_val, (cx, cy), elapsed


# ----------------------------------------------------------------------
# ROI
# ----------------------------------------------------------------------
def create_roi(cx, cy, tpl_w, tpl_h, padding, screen_w, screen_h):
    left = max(0, cx - tpl_w // 2 - padding)
    top = max(0, cy - tpl_h // 2 - padding)
    width = tpl_w + 2 * padding
    height = tpl_h + 2 * padding
    if left + width > screen_w:
        width = screen_w - left
    if top + height > screen_h:
        height = screen_h - top
    return {"left": left, "top": top, "width": width, "height": height}


# ----------------------------------------------------------------------
# Статистика
# ----------------------------------------------------------------------
def initialize_statistics():
    return {
        "start_time": time.perf_counter(),
        "detection_count": 0,
        "successful_disappearances": 0,
        "total_clicks": 0,
        "click_series_counter": 1,
        "search_times": [],
        "reaction_times": [],
        "disappear_times": [],
        "click_counts": [],
        "confidence_sum": 0.0,
        "confidence_max": 0.0,
    }

def print_statistics(stats):
    elapsed = time.perf_counter() - stats["start_time"]
    h = int(elapsed // 3600)
    m = int((elapsed % 3600) // 60)
    s = int(elapsed % 60)
    log("========================")
    log(f"Время работы:          {h:02d}:{m:02d}:{s:02d}")
    log(f"Количество обнаружений: {stats['detection_count']}")
    log(f"Успешных исчезновений:  {stats['successful_disappearances']}")
    log(f"Всего кликов:           {stats['total_clicks']}")

    if stats["click_counts"]:
        avg = sum(stats["click_counts"]) / len(stats["click_counts"])
        log(f"Среднее число кликов до исчезновения: {avg:.2f}")

    if stats["search_times"]:
        arr = np.array(stats["search_times"]) * 1000.0
        log(f"Среднее время поиска:         {np.mean(arr):.1f} мс")
        log(f"Минимальное время поиска:     {np.min(arr):.1f} мс")
        log(f"Максимальное время поиска:    {np.max(arr):.1f} мс")
        log(f"95-й процентиль времени поиска: {np.percentile(arr, 95):.1f} мс")

    if stats["reaction_times"]:
        log(f"Среднее время реакции:        {np.mean(stats['reaction_times']):.1f} мс")

    log(f"Максимальная уверенность совпадения: {stats['confidence_max']:.3f}")
    if stats["detection_count"] > 0:
        log(f"Средняя уверенность совпадений:       {stats['confidence_sum'] / stats['detection_count']:.3f}")
    log("========================")


# ----------------------------------------------------------------------
# Главная функция
# ----------------------------------------------------------------------
def main():
    global _LOGGER
    _LOGGER = HelperLogger("button_tt_click")

    # Проверка окружения
    for check_fn in (check_opencv, check_mss, check_numpy, check_winapi):
        if not check_fn():
            _LOGGER.close()
            sys.exit(1)

    templates = load_templates(TEMPLATE_PATHS)

    try:
        sct = mss.MSS()
    except Exception as e:
        log(f"ОШИБКА: Не удалось инициализировать MSS: {e}")
        _LOGGER.close()
        sys.exit(1)

    monitor_info = sct.monitors[1]
    screen_w = monitor_info["width"]
    screen_h = monitor_info["height"]

    log("================================")
    log("Автоматический поиск кнопки That Right")
    log(f"Разрешение: {screen_w}x{screen_h}")
    log(f"Шаблонов: {len(templates)}")
    log(f"Порог: {MATCH_THRESHOLD}")
    log("================================")

    stats = initialize_statistics()
    idle_frames = 0
    max_idle_sleep = 100.0 / 1000.0

    try:
        while True:
            try:
                full_gray = capture_screen(sct)
            except Exception as e:
                log(f"ОШИБКА: Не удалось получить снимок экрана: {e}")
                time.sleep(0.1)
                continue

            capture_time = time.perf_counter()
            best_tmpl, max_val, (cx, cy), search_time = find_best_match(
                full_gray, templates, MATCH_THRESHOLD
            )
            stats["search_times"].append(search_time)
            if len(stats["search_times"]) > 1000:
                stats["search_times"] = stats["search_times"][-500:]

            if best_tmpl is not None:
                idle_frames = 0

                stats["detection_count"] += 1
                stats["confidence_sum"] += max_val
                if max_val > stats["confidence_max"]:
                    stats["confidence_max"] = max_val

                log(f'Кнопка "That Right" найдена | Шаблон: {best_tmpl["name"]} | Совпадение: {max_val:.3f} | Координаты: ({cx},{cy})')

                reaction = (time.perf_counter() - capture_time) * 1000.0
                stats["reaction_times"].append(reaction)

                perform_click_burst(cx, cy, CLICK_BURST_SIZE, screen_w, screen_h)
                stats["total_clicks"] += CLICK_BURST_SIZE

                if ENABLE_CLICK_LOG:
                    log(f"Серия кликов №{stats['click_series_counter']} | Всего кликов: {stats['total_clicks']}")
                stats["click_series_counter"] += 1
                continue
            else:
                idle_frames += 1
                if idle_frames < 5:
                    current_sleep = MAX_IDLE_SLEEP_MS
                else:
                    factor = min(1.0, (idle_frames - 5) / 50.0)
                    current_sleep = MAX_IDLE_SLEEP_MS + (max_idle_sleep - MAX_IDLE_SLEEP_MS) * factor

                time.sleep(current_sleep)

    except KeyboardInterrupt:
        log("Программа прервана пользователем (Ctrl+C)")
    finally:
        sct.close()
        print_statistics(stats)
        _LOGGER.close()

if __name__ == "__main__":
    main()