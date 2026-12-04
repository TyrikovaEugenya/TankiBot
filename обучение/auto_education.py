import os
import sys
import time
import random
import signal
import threading
import subprocess
import traceback
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional, List, Tuple, Dict, Any

import cv2
import numpy as np
import pyautogui
import psutil
import mss
import win32gui
import win32con
import win32api

pyautogui.PAUSE = 0
pyautogui.FAILSAFE = True

# Подавляем WARN-поток OpenCV
os.environ.setdefault("OPENCV_LOG_LEVEL", "SILENT")


# ============================================================================
# БЛОК 1. КОНФИГУРАЦИЯ
# ============================================================================

class CFG:
    # --- Пути (все относительные, кроме логов) ---
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    IMAGES_DIR = os.path.join(BASE_DIR, "картинки_обучение")
    PATH_INITIAL = os.path.join(BASE_DIR, "!!!initial_education.txt")
    PATH_SUCCESS = os.path.join(BASE_DIR, "!!successfully_education.txt")
    PATH_FAILED = os.path.join(BASE_DIR, "!failed_education.txt")
    LOGS_DIR = r"C:\!code\обучение\logs_education"

    # LGC
    LGC_EXE = r"C:\ProgramData\Lesta\GameCenter\lgc.exe"
    LGC_EXE_LOWER = r"c:\programdata\lesta\gamecenter\lgc.exe"
    LGC_HINTS = ("lgc", "lesta")

    # Координаты крестика (фикс)
    CROSS_X, CROSS_Y = 1136, 252

    # Тайминги (синхронизированы с auto_education1)
    TIMEOUT_DEFAULT = 20.0
    TIMEOUT_BATTLE = 300.0          # из auto_education1
    DELAY_AFTER_CLICK = 1.0
    DELAY_AFTER_LOGIN2 = 5.0
    DELAY_KILL_MIN = 5.0
    DELAY_KILL_MAX = 7.0

    POLL_MIN = 0.20
    POLL_MAX = 0.30

    # Ожидание загрузки боя после нажатия "В бой!"
    BATTLE_WAIT_SEC = 3.0

    # Алгоритм кнопки "В бой":
    # - каждый цикл: клик + проверка в течение BATTLE_CLICK_VERIFY_WAIT секунд
    # - максимум BATTLE_CLICK_MAX_ATTEMPTS циклов
    BATTLE_CLICK_VERIFY_WAIT = 3.0
    BATTLE_CLICK_MAX_ATTEMPTS = 10

    # Таймаут поиска "В бой!" после "Играть №1" (5 минут — из auto_education1)
    BATTLE_SEARCH_TIMEOUT = TIMEOUT_BATTLE  # 300.0 сек

    # Таймаут проверки что процессы действительно завершены
    CLEAN_VERIFY_TIMEOUT = 8.0

    # Тайминги процессов
    PROCESS_WAIT_TIMEOUT = 30.0
    PROCESS_WAIT_POLL = 0.5
    GAME_DETECT_TIMEOUT = 60.0
    GAME_DETECT_POLL = 2.0
    GAME_DETECT_SETTLE = 3.0
    KILL_VERIFY_ATTEMPTS = 3
    KILL_VERIFY_DELAY = 1.0

    # CV
    CONF_DEFAULT = 0.80
    CONF_HIGH = 0.92
    CONF_LOW = 0.65
    SCALES = (1.00, 0.98, 1.02, 0.96, 1.04, 0.94, 1.06, 0.92, 1.08, 0.90, 1.10)
    ROI_PADDING = 80

    # Ввод текста
    TYPE_DELAY_MIN = 0.02
    TYPE_DELAY_MAX = 0.06

    # Логика
    LIVES = 3
    MAX_PASSES = 3
    CONSEC_FAIL_LIMIT = 10

    # Браузеры
    BROWSER_POLL = 1.0
    BROWSER_NAMES = frozenset((
        "chrome.exe", "msedge.exe", "firefox.exe",
        "opera.exe", "opera_gx.exe", "browser.exe",
        "brave.exe", "vivaldi.exe", "iexplore.exe",
        "maxthon.exe", "torch.exe", "amigo.exe",
        "centbrowser.exe", "ucbrowser.exe",
    ))

    # Заголовки окон
    WINDOW_LGC_HINTS = ("lesta game center", "lesta", "game center", "lgc")
    WINDOW_GAME_HINTS = ("tanks blitz", "tanksblitz", "wotblitz")

    # Изображения (только необходимые)
    IMG_ENTER1 = "button_entrance_num1.png"
    IMG_CONTINUE = "button_continue.png"
    IMG_EMAIL = "button_enter_email.png"
    IMG_PASSWORD = "button_enter_password.png"
    IMG_ENTER2 = "button_entrance_num2.png"
    IMG_PLAY = "button_play.png"
    IMG_BATTLE = [f"button_battle_var{i}.png" for i in range(1, 4)]

    # Изображения для режима 0 (До ангара) - ТОЛЬКО КРАСНАЯ КНОПКА
    IMG_DO_ANGARA_SKIP_RED = [
        "do_angara_skip_var3.png",
        "do_angara_skip_var4.png",
        "do_angara_skip_var5.png",
        "do_angara_skip_var6.png",
    ]

    # Обязательные шаблоны
    REQUIRED_IMAGES = [
        IMG_ENTER1, IMG_CONTINUE, IMG_EMAIL, IMG_PASSWORD,
        IMG_ENTER2, IMG_PLAY, *IMG_BATTLE,
        *IMG_DO_ANGARA_SKIP_RED,
    ]

    # Режим отладки
    DEBUG = False

    # Максимальное количество попыток нажатия для нового режима
    DO_ANGARA_MAX_ATTEMPTS = 10

    # Таймаут поиска красной кнопки в режиме 0 (180 секунд)
    DO_ANGARA_SEARCH_TIMEOUT = 180.0

    # ---- НОВЫЕ ПАРАМЕТРЫ ДЛЯ БЫСТРОГО ПОДТВЕРЖДЕНИЯ ----
    # Изменение №1: уменьшаем время подтверждения с 3.0 до 1.0 секунды
    VERIFY_TIMEOUT_SHORT = 1.0
    # Уменьшенный интервал проверки во время подтверждения
    VERIFY_POLL_SHORT = 0.05
    
    # ---- НОВЫЕ ПАРАМЕТРЫ ДЛЯ РЕЖИМА 0 (ПО ТЗ) ----
    DO_ANGARA_DISAPPEAR_TIMEOUT = 10.0  # Шаг 2: время ожидания исчезновения
    DO_ANGARA_WATCH_TIMEOUT = 10.0      # Шаг 3: время наблюдения за появлением
    DO_ANGARA_TOTAL_TIMEOUT = 300.0     # Общий таймаут сценария


# ============================================================================
# БЛОК 2. ИСКЛЮЧЕНИЯ
# ============================================================================

class AutoError(Exception):
    """Базовое исключение автоматизации."""


class AttemptFailed(AutoError):
    """Минус жизнь — начать цикл заново."""
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


class StartupError(AutoError):
    """Ошибка предварительной проверки конфигурации — завершить программу."""


class ImageNotFound(AutoError):
    """Образец не найден за отведённое время."""


class ProcessError(AutoError):
    """Ошибка работы с процессом."""


class WindowError(AutoError):
    """Ошибка работы с окном."""


# ============================================================================
# БЛОК 3. ДАННЫЕ
# ============================================================================

# Глобальный формат аккаунтов — устанавливается один раз при запуске в ask_format()
# FMT_3 = "email:mail_pass:acc_pass"   (3 части, пароль от почты сохраняется, но не используется)
# FMT_2 = "email:acc_pass"             (2 части)
ACCOUNT_FORMAT: str = "FMT_3"  # будет перезаписано в main()

# Глобальный режим работы программы: 0, 1, 2 или 3
RUN_MODE: int = 1  # будет перезаписано в main()


@dataclass
class Account:
    email: str
    mail_password: str      # пароль от почты (хранится, но не используется для авторизации)
    account_password: str   # пароль аккаунта (всегда используется для входа)
    raw_line: str           # исходная строка — записывается на выход без изменений

    def login_password(self) -> str:
        """Возвращает пароль для авторизации.
        Независимо от формата файла всегда используется пароль аккаунта.
        """
        return self.account_password

    def masked_pw(self) -> str:
        pw = self.login_password()
        return pw[:4] + "*" * max(0, len(pw) - 4)


@dataclass
class PassStats:
    pass_number: int
    success: int = 0
    failed: int = 0
    total_sec: float = 0.0
    processed: int = 0


@dataclass
class RunStats:
    total_accounts: int
    passes_planned: int
    pass_stats: List[PassStats] = field(default_factory=list)
    start_time: float = field(default_factory=time.time)
    last_index: Optional[int] = None
    last_result: Optional[str] = None
    consec_exhausted: int = 0

    def overall_success(self) -> int:
        return sum(p.success for p in self.pass_stats)

    def overall_failed(self) -> int:
        return sum(p.failed for p in self.pass_stats)

    def first_pass(self) -> Optional[PassStats]:
        return self.pass_stats[0] if self.pass_stats else None


# ============================================================================
# БЛОК 4. УТИЛИТЫ
# ============================================================================

def now_str() -> str:
    return datetime.now().strftime("%H:%M:%S")


def fmt_duration(seconds: float) -> str:
    s = int(round(seconds))
    days, r = divmod(s, 86400)
    hours, r = divmod(r, 3600)
    minutes, secs = divmod(r, 60)

    def ru(n: int, one: str, few: str, many: str) -> str:
        if 11 <= n % 100 <= 14:
            return many
        d = n % 10
        if d == 1:
            return one
        if 2 <= d <= 4:
            return few
        return many

    parts: List[str] = []
    if days:
        parts.append(f"{days} {ru(days,'день','дня','дней')}")
    if hours:
        parts.append(f"{hours} {ru(hours,'час','часа','часов')}")
    if minutes:
        parts.append(f"{minutes} мин")
    if days == 0 and hours == 0:
        parts.append(f"{secs} сек")
    elif secs:
        parts.append(f"{secs} сек")
    return " ".join(parts) or "0 сек"


# ============================================================================
# БЛОК 5. ЛОГГЕР
# ============================================================================

class Logger:
    def __init__(self, log_dir: str):
        os.makedirs(log_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self._path = os.path.join(log_dir, f"log_{ts}.txt")
        self._fh = open(self._path, "a", encoding="utf-8")

    @property
    def file_path(self) -> str:
        return self._path

    def _to_file(self, line: str):
        self._fh.write(line + "\n")
        self._fh.flush()

    def detail(self, msg: str):
        self._to_file(f"[{now_str()}] {msg}")

    def info(self, msg: str):
        line = f"[{now_str()}] {msg}"
        print(line)
        self._to_file(line)

    def header(self, *lines: str):
        bar = "=" * 20
        print(bar)
        self._to_file(bar)
        for line in lines:
            print(line)
            self._to_file(line)
        print(bar)
        self._to_file(bar)

    def close(self):
        try:
            self._fh.close()
        except Exception:
            pass


LOG: Optional[Logger] = None


# ============================================================================
# БЛОК 6. IMAGE RECOGNITION
# ============================================================================

class TemplateCache:
    """
    Загружает все PNG один раз через np.fromfile + cv2.imdecode —
    полная поддержка Unicode/кириллицы в путях Windows.
    Для каждого шаблона предвычисляются все масштабированные версии.
    Изменение №3: все дополнительные масштабы создаются один раз при инициализации.
    """

    def __init__(self, images_dir: str):
        self._cache: Dict[str, np.ndarray] = {}
        self._scaled: Dict[str, List[Tuple[np.ndarray, int, int]]] = {}
        self._dir = images_dir
        self._load_all()

    @staticmethod
    def _read_png(path: str) -> Optional[np.ndarray]:
        try:
            buf = np.fromfile(path, dtype=np.uint8)
            img = cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)
            return img
        except Exception:
            return None

    def _precompute_scales(self, img: np.ndarray) -> List[Tuple[np.ndarray, int, int]]:
        variants: List[Tuple[np.ndarray, int, int]] = []
        h, w = img.shape[:2]
        
        # Основные масштабы из конфигурации
        for scale in CFG.SCALES:
            if scale == 1.0:
                variants.append((img, w, h))
                continue
            nw, nh = int(w * scale), int(h * scale)
            if nw < 5 or nh < 5:
                continue
            resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
            variants.append((resized, nw, nh))
        
        # Изменение №3: дополнительные масштабы для режима 0 создаются один раз здесь
        extra_scales = (0.88, 0.86, 1.12, 1.14)
        for scale in extra_scales:
            if abs(scale - 1.0) < 0.001:
                continue
            # Проверяем, не добавлен ли уже такой масштаб (избегаем дублирования)
            exists = any(abs(tw / w - scale) < 0.01 for _, tw, _ in variants)
            if exists:
                continue
            nw, nh = int(w * scale), int(h * scale)
            if nw < 5 or nh < 5:
                continue
            resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
            variants.append((resized, nw, nh))
        
        return variants

    def _load_all(self):
        if not os.path.isdir(self._dir):
            return
        for fname in os.listdir(self._dir):
            if fname.lower().endswith(".png"):
                path = os.path.join(self._dir, fname)
                img = self._read_png(path)
                if img is not None:
                    self._cache[fname] = img
                    self._scaled[fname] = self._precompute_scales(img)
                else:
                    if LOG:
                        LOG.detail(f"⚠️ Не удалось декодировать: {fname}")

    def count(self) -> int:
        return len(self._cache)

    def get(self, name: str) -> np.ndarray:
        if name not in self._cache:
            raise ImageNotFound(f"Образец не загружен: {name}")
        return self._cache[name]

    def get_scaled_variants(self, name: str) -> List[Tuple[np.ndarray, int, int]]:
        if name not in self._scaled:
            raise ImageNotFound(f"Образец не загружен: {name}")
        return self._scaled[name]

    def has(self, name: str) -> bool:
        return name in self._cache


TCACHE: Optional[TemplateCache] = None
_last_coords: Dict[str, Tuple[int, int]] = {}
_MSS: Optional[Any] = None


def _screenshot_gray() -> np.ndarray:
    monitor = _MSS.monitors[1]
    shot = _MSS.grab(monitor)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_BGRA2GRAY)


def _match_single(screen: np.ndarray, tpl: np.ndarray,
                  tw: int, th: int) -> Tuple[float, Tuple[int, int]]:
    if tw > screen.shape[1] or th > screen.shape[0]:
        return -1.0, (0, 0)
    res = cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    return float(max_val), max_loc


def _roi_slice(screen: np.ndarray, cx: int, cy: int) -> Tuple[np.ndarray, int, int]:
    H, W = screen.shape[:2]
    pad = CFG.ROI_PADDING
    x1, y1 = max(0, cx - pad), max(0, cy - pad)
    x2, y2 = min(W, cx + pad), min(H, cy + pad)
    return screen[y1:y2, x1:x2], x1, y1


def find_on_screen(name: str, screen: np.ndarray,
                   confidence: float = CFG.CONF_DEFAULT
                   ) -> Optional[Tuple[int, int, float]]:
    variants = TCACHE.get_scaled_variants(name)

    # ROI
    if name in _last_coords:
        lcx, lcy = _last_coords[name]
        roi, rx, ry = _roi_slice(screen, lcx, lcy)
        for tpl, tw, th in variants:
            score, loc = _match_single(roi, tpl, tw, th)
            if score >= confidence:
                cx = rx + loc[0] + tw // 2
                cy = ry + loc[1] + th // 2
                _last_coords[name] = (cx, cy)
                return cx, cy, score

    # Весь экран
    for tpl, tw, th in variants:
        score, loc = _match_single(screen, tpl, tw, th)
        if score >= confidence:
            cx = loc[0] + tw // 2
            cy = loc[1] + th // 2
            _last_coords[name] = (cx, cy)
            return cx, cy, score

    return None


def find_best_of(names: List[str], screen: np.ndarray,
                 confidence: float = CFG.CONF_LOW
                 ) -> Optional[Tuple[str, int, int, float]]:
    # Определяем группы кнопок режима 0 (только красная)
    skip_red_set = set(CFG.IMG_DO_ANGARA_SKIP_RED)
    target_sets = (skip_red_set,)

    is_target = any(set(names).issubset(s) for s in target_sets) and len(names) <= 6

    if is_target:
        effective_confidence = max(confidence, 0.70)
    else:
        effective_confidence = confidence

    best_score = -1.0
    best_result = None

    for name in names:
        if not TCACHE.has(name):
            continue

        # Изменение №3: используем уже готовые масштабированные шаблоны из кэша
        variants = TCACHE.get_scaled_variants(name)

        # Поиск с ROI если есть предыдущие координаты
        if name in _last_coords:
            lcx, lcy = _last_coords[name]
            roi, rx, ry = _roi_slice(screen, lcx, lcy)
            for tpl, tw, th in variants:
                score, loc = _match_single(roi, tpl, tw, th)
                if score >= effective_confidence and score > best_score:
                    best_score = score
                    cx = rx + loc[0] + tw // 2
                    cy = ry + loc[1] + th // 2
                    best_result = (name, cx, cy, score)

        # Поиск по всему экрану (если не нашли в ROI или ROI не было)
        if best_result is None or best_score < effective_confidence:
            for tpl, tw, th in variants:
                score, loc = _match_single(screen, tpl, tw, th)
                if score >= effective_confidence and score > best_score:
                    best_score = score
                    cx = loc[0] + tw // 2
                    cy = loc[1] + th // 2
                    best_result = (name, cx, cy, score)

        # Если нашли достаточно хороший результат, можно прервать
        if best_result and best_score >= 0.85:
            break

    if best_result:
        name, cx, cy, score = best_result
        _last_coords[name] = (cx, cy)
        return best_result

    return None


# ============================================================================
# БЛОК 7. PROCESS MANAGER
# ============================================================================

def _is_lgc(proc: psutil.Process) -> bool:
    try:
        exe = (proc.exe() or "").lower()
        name = (proc.name() or "").lower()
    except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
        return False
    if exe == CFG.LGC_EXE_LOWER:
        return True
    return any(h in exe or h in name for h in CFG.LGC_HINTS)


def _kill_proc(proc: psutil.Process) -> bool:
    try:
        proc.kill()
        return True
    except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
        return False


def _safe_pred(pred, proc: psutil.Process) -> bool:
    try:
        return pred(proc)
    except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
        return False


def kill_tree(pid: int):
    try:
        parent = psutil.Process(pid)
        children = parent.children(recursive=True)
        for child in children:
            _kill_proc(child)
        _kill_proc(parent)
    except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
        pass


def kill_by_predicate(pred, label: str = "") -> int:
    killed = 0
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            if pred(proc):
                _kill_proc(proc)
                killed += 1
        except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
            pass
    if LOG and label:
        LOG.detail(f"🛑 kill [{label}]: убито {killed} процессов")
    return killed


def verify_killed(pred, attempts: int = CFG.KILL_VERIFY_ATTEMPTS,
                  delay: float = CFG.KILL_VERIFY_DELAY,
                  label: str = ""):
    for i in range(attempts):
        still = [p for p in psutil.process_iter(["pid", "name", "exe"])
                 if _safe_pred(pred, p)]
        if not still:
            if LOG and label:
                LOG.detail(f"✅ verify_killed [{label}]: процессы не обнаружены")
            return
        for p in still:
            _kill_proc(p)
        if LOG and label:
            LOG.detail(f"🔄 verify_killed [{label}]: попытка {i+1}, осталось {len(still)}")
        time.sleep(delay)


def wait_process_appears(pred, timeout: float = CFG.PROCESS_WAIT_TIMEOUT,
                         poll: float = CFG.PROCESS_WAIT_POLL) -> Optional[psutil.Process]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for p in psutil.process_iter(["pid", "name", "exe"]):
            if _safe_pred(pred, p):
                return p
        time.sleep(poll)
    return None


def snapshot_pids() -> frozenset:
    return frozenset(psutil.pids())


def detect_new_pid(pids_before: frozenset,
                   timeout: float = CFG.GAME_DETECT_TIMEOUT) -> Optional[int]:
    deadline = time.time() + timeout
    accumulated: set = set()
    settle_until: Optional[float] = None

    while time.time() < deadline:
        accumulated |= (frozenset(psutil.pids()) - pids_before)

        if accumulated and settle_until is None:
            settle_until = time.time() + CFG.GAME_DETECT_SETTLE
            if LOG:
                LOG.detail(f"🔍 Новые процессы появились, стабилизация {CFG.GAME_DETECT_SETTLE:.0f}с...")

        if settle_until is not None and time.time() >= settle_until:
            candidates = []
            for pid in accumulated:
                try:
                    p = psutil.Process(pid)
                    mem = p.memory_info().rss
                    candidates.append((mem, pid, p.name()))
                except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
                    continue
            if candidates:
                candidates.sort(reverse=True)
                mem, pid, name = candidates[0]
                if LOG:
                    LOG.detail(f"✅ Процесс игры: PID={pid} name={name} mem={mem // 1024 // 1024}MB")
                return pid
            if LOG:
                LOG.detail("⚠️ Кандидаты оказались временными процессами — продолжаем поиск")
            accumulated = set()
            settle_until = None

        time.sleep(CFG.GAME_DETECT_POLL)

    if LOG:
        LOG.detail("⚠️ Новый процесс игры не обнаружен")
    return None


def launch_lgc() -> psutil.Process:
    if LOG:
        LOG.detail(f"👆 Запуск LGC: {CFG.LGC_EXE}")
    subprocess.Popen([CFG.LGC_EXE], cwd=os.path.dirname(CFG.LGC_EXE))
    proc = wait_process_appears(_is_lgc)
    if proc is None:
        raise AttemptFailed("LGC процесс не появился после запуска")
    if LOG:
        LOG.detail(f"✅ LGC процесс PID={proc.pid}")
    return proc


def kill_lgc():
    verify_killed(_is_lgc, label="LGC")


def kill_game(game_pid: Optional[int]):
    if game_pid is None:
        return
    kill_tree(game_pid)
    if LOG:
        LOG.detail(f"🛑 Игра PID={game_pid} завершена")


def kill_browsers_once():
    names = CFG.BROWSER_NAMES
    kill_by_predicate(
        lambda p: (p.info.get("name") or "").lower() in names,
        label="browsers",
    )


# ============================================================================
# БЛОК 8. WINDOW MANAGER
# ============================================================================

def _list_all_windows() -> List[str]:
    titles: List[str] = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            t = win32gui.GetWindowText(hwnd).strip()
            if t:
                titles.append(t)
    win32gui.EnumWindows(cb, None)
    return titles


def _find_hwnd_any(hints: Tuple[str, ...]) -> Optional[int]:
    found: Dict[str, int] = {}

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd).lower()
            for hint in hints:
                if hint in title and hint not in found:
                    found[hint] = hwnd
    win32gui.EnumWindows(cb, None)
    for hint in hints:
        if hint in found:
            return found[hint]
    return None


def _is_maximized(hwnd: int) -> bool:
    sw_x = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
    sw_y = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    tol = 5
    return (abs(r - l - sw_x) <= tol and abs(b - t - sw_y) <= tol
            and abs(l) <= tol and abs(t) <= tol)


def ensure_maximized(hints: Tuple[str, ...], label: str, timeout: float = 15.0):
    deadline = time.time() + timeout
    hwnd = None
    while time.time() < deadline:
        hwnd = _find_hwnd_any(hints)
        if hwnd:
            break
        time.sleep(0.3)

    if not hwnd:
        all_wins = _list_all_windows()
        msg = (f"Окно '{label}' не найдено. "
               f"Видимые окна: {', '.join(all_wins[:20]) or 'нет'}")
        if LOG:
            LOG.detail(f"🛑 {msg}")
            LOG.detail("Полный список окон:\n" + "\n".join(f"  - {w}" for w in all_wins))
        raise AttemptFailed(msg)

    if not _is_maximized(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        time.sleep(0.5)
        if LOG:
            LOG.detail(f"✅ Окно '{label}' развёрнуто на весь экран")
    else:
        if LOG:
            LOG.detail(f"✅ Окно '{label}' уже на весь экран")


# ============================================================================
# БЛОК 9. INPUT
# ============================================================================

def type_human(text: str):
    hwnd = win32gui.GetForegroundWindow()
    for ch in text:
        win32api.PostMessage(hwnd, win32con.WM_CHAR, ord(ch), 0)
        time.sleep(random.uniform(CFG.TYPE_DELAY_MIN, CFG.TYPE_DELAY_MAX))


# ============================================================================
# БЛОК 10. AUTOMATION HELPERS
# ============================================================================

def click(x: int, y: int):
    pyautogui.click(x, y)


def wait_and_click(name: str, timeout: float = CFG.TIMEOUT_DEFAULT,
                   confidence: float = CFG.CONF_DEFAULT,
                   label: str = "") -> Tuple[int, int]:
    lbl = label or name
    t0 = time.time()
    if LOG:
        LOG.detail(f"🔍 Ожидание: '{lbl}' (таймаут {timeout:.0f}с, conf={confidence})")
    deadline = time.time() + timeout
    while time.time() < deadline:
        screen = _screenshot_gray()
        res = find_on_screen(name, screen, confidence)
        if res:
            cx, cy, score = res
            waited = fmt_duration(time.time() - t0)
            if LOG:
                LOG.detail(f"✅ '{lbl}' score={score:.3f} за {waited} → клик ({cx},{cy})")
            click(cx, cy)
            return cx, cy
        time.sleep(random.uniform(CFG.POLL_MIN, CFG.POLL_MAX))
    raise AttemptFailed(f"Не найден элемент: {lbl} (таймаут {timeout:.0f}с)")


def wait_best_of(names: List[str], timeout: float = CFG.TIMEOUT_DEFAULT,
                 confidence: float = CFG.CONF_LOW,
                 label: str = "") -> Optional[Tuple[str, int, int, float]]:
    lbl = label or str(names)
    deadline = time.time() + timeout
    while time.time() < deadline:
        screen = _screenshot_gray()
        res = find_best_of(names, screen, confidence)
        if res:
            return res
        time.sleep(random.uniform(CFG.POLL_MIN, CFG.POLL_MAX))
    return None


# ============================================================================
# БЛОК 11. BROWSER WATCHDOG
# ============================================================================

_watchdog_stop = threading.Event()


def _watchdog_loop():
    names = CFG.BROWSER_NAMES
    while not _watchdog_stop.is_set():
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if (proc.info["name"] or "").lower() in names:
                    proc.kill()
                    if LOG:
                        LOG.detail(
                            f"🛑 Watchdog: {proc.info['name']} PID={proc.info['pid']}"
                        )
            except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
                pass
        _watchdog_stop.wait(CFG.BROWSER_POLL)


def start_watchdog() -> threading.Thread:
    t = threading.Thread(target=_watchdog_loop, daemon=True, name="BrowserWatchdog")
    t.start()
    return t


def stop_watchdog():
    _watchdog_stop.set()


# ============================================================================
# БЛОК 12. ВСПОМОГАТЕЛЬНЫЕ ПРОЦЕССЫ
# ============================================================================

_HELPERS_DIR = os.path.dirname(os.path.abspath(__file__))
_helper_procs: List[subprocess.Popen] = []


def start_helper_processes() -> bool:
    global RUN_MODE

    # Определяем список скриптов в зависимости от режима
    if RUN_MODE == 0:
        scripts = ["button_do_angara_click.py", "button_play_click.py", "button_tt_click.py", "button_do_angara_click2.py"]
    else:
        scripts = ["button_play_click.py", "button_tt_click.py"]

    if not os.path.isdir(_HELPERS_DIR):
        if LOG:
            LOG.detail(f"❌ Папка со скриптами не найдена: {_HELPERS_DIR}")
        return True

    for script in scripts:
        script_path = os.path.join(_HELPERS_DIR, script)
        log_name = script.replace(".py", "_output.log")
        log_path = os.path.join(CFG.LOGS_DIR, log_name)

        if LOG:
            LOG.detail(f"🔍 Запуск {script} → {log_path}")

        if not os.path.isfile(script_path):
            if LOG:
                LOG.detail(f"❌ {script} — файл не найден: {script_path}")
            continue

        cmd = [sys.executable, script_path]
        log_fh = None
        try:
            os.makedirs(CFG.LOGS_DIR, exist_ok=True)
            log_fh = open(log_path, "w", encoding="utf-8")
            proc = subprocess.Popen(
                cmd,
                cwd=_HELPERS_DIR,
                stdout=log_fh,
                stderr=log_fh,
                stdin=subprocess.DEVNULL,
            )
        except Exception as exc:
            if log_fh is not None:
                try:
                    log_fh.close()
                except Exception:
                    pass
            if LOG:
                LOG.detail(f"❌ {script}: {type(exc).__name__}: {exc}")
            continue

        time.sleep(1.0)
        retcode = proc.poll()
        if retcode is not None:
            if LOG:
                LOG.detail(f"❌ {script} завершился (код={retcode}) — см. {log_path}")
            continue

        _helper_procs.append(proc)
        if LOG:
            LOG.info(f"▶ {script} запущен (PID={proc.pid})")

    if LOG:
        LOG.info(f"✓ Запущено хелперов: {len(_helper_procs)}")

    return True


def stop_helper_processes():
    if not _helper_procs:
        return

    for proc in _helper_procs:
        if proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass

    deadline = time.time() + 3.0
    for proc in _helper_procs:
        remaining = max(0.0, deadline - time.time())
        try:
            proc.wait(timeout=remaining)
        except Exception:
            pass

    for proc in _helper_procs:
        if proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass

    if LOG:
        LOG.info("✓ Все дочерние процессы остановлены")
    _helper_procs.clear()


# ============================================================================
# БЛОК 13. ПРЕДВАРИТЕЛЬНАЯ ПРОВЕРКА КОНФИГУРАЦИИ
# ============================================================================

def preflight_check():
    for label, path in [
        ("Папка проекта", CFG.BASE_DIR),
        ("Папка картинок", CFG.IMAGES_DIR),
    ]:
        if not os.path.isdir(path):
            raise StartupError(f"Не найдена директория ({label}):\n  {path}")

    if not os.path.isfile(CFG.PATH_INITIAL):
        raise StartupError(f"Не найден файл аккаунтов:\n  {CFG.PATH_INITIAL}")

    if not os.path.isfile(CFG.LGC_EXE):
        raise StartupError(f"Не найден LGC:\n  {CFG.LGC_EXE}")

    missing = [
        img for img in CFG.REQUIRED_IMAGES
        if not os.path.isfile(os.path.join(CFG.IMAGES_DIR, img))
    ]
    if missing:
        files_list = "\n  ".join(missing)
        raise StartupError(f"Не найдены обязательные шаблоны:\n  {files_list}")


# ============================================================================
# БЛОК 14. AUTOMATION LOGIC — Шаги 1-4 (обновлённые)
# ============================================================================

def step1_launch_lgc():
    if LOG:
        LOG.info("👆 Открываем LGC...")
    launch_lgc()
    time.sleep(1.5)
    ensure_maximized(CFG.WINDOW_LGC_HINTS, "LGC")
    if LOG:
        LOG.info("✅ LGC открыт и развёрнут")


def step1_click_enter1_first():
    wait_and_click(CFG.IMG_ENTER1, CFG.TIMEOUT_DEFAULT, CFG.CONF_DEFAULT, "Войти н1 (1й)")
    time.sleep(CFG.DELAY_AFTER_CLICK)


def step1_click_cross():
    click(CFG.CROSS_X, CFG.CROSS_Y)
    if LOG:
        LOG.detail(f"✅ Крестик ({CFG.CROSS_X},{CFG.CROSS_Y})")
    time.sleep(CFG.DELAY_AFTER_CLICK)


def step1_click_continue():
    t0 = time.time()
    deadline = time.time() + CFG.TIMEOUT_DEFAULT
    found = False
    while time.time() < deadline:
        screen = _screenshot_gray()
        res = find_on_screen(CFG.IMG_CONTINUE, screen, CFG.CONF_DEFAULT)
        if res:
            cx, cy, score = res
            if LOG:
                LOG.detail(f"✅ 'Продолжить' найдена score={score:.3f} → клик")
            click(cx, cy)
            time.sleep(CFG.DELAY_AFTER_CLICK)
            found = True
            break
        time.sleep(random.uniform(CFG.POLL_MIN, CFG.POLL_MAX))
    if not found:
        waited = fmt_duration(time.time() - t0)
        if LOG:
            LOG.detail(f"ℹ️ 'Продолжить' не найдена за {waited} — продолжаем без неё (не ошибка)")


def step1_click_enter1_twice():
    cx, cy = wait_and_click(CFG.IMG_ENTER1, CFG.TIMEOUT_DEFAULT, CFG.CONF_DEFAULT, "Войти н1 (2й)")
    time.sleep(CFG.DELAY_AFTER_CLICK)
    click(cx, cy)
    if LOG:
        LOG.detail("✅ Войти н1 — повторный клик")
    time.sleep(CFG.DELAY_AFTER_CLICK)


def step2_enter_email(account: Account):
    wait_and_click(CFG.IMG_EMAIL, CFG.TIMEOUT_DEFAULT, CFG.CONF_DEFAULT, "поле Email")
    time.sleep(0.3)
    type_human(account.email)
    if LOG:
        LOG.info(f"✅ Введена почта: {account.email}")
    time.sleep(CFG.DELAY_AFTER_CLICK)


def step2_enter_password(account: Account):
    """Вводит пароль для входа в LGC.
    Независимо от формата файла всегда вводится пароль аккаунта.
    """
    wait_and_click(CFG.IMG_PASSWORD, CFG.TIMEOUT_DEFAULT, CFG.CONF_DEFAULT, "поле Пароль")
    time.sleep(0.3)
    type_human(account.login_password())
    if LOG:
        LOG.detail(f"✅ Пароль: {account.masked_pw()}")
    time.sleep(CFG.DELAY_AFTER_CLICK)


def step2_click_enter2():
    wait_and_click(CFG.IMG_ENTER2, CFG.TIMEOUT_DEFAULT, CFG.CONF_HIGH, "Войти н2")
    if LOG:
        LOG.info("✅ Входим в аккаунт...")
    time.sleep(CFG.DELAY_AFTER_LOGIN2)


def step2_click_play() -> frozenset:
    pids_before = snapshot_pids()
    wait_and_click(CFG.IMG_PLAY, CFG.TIMEOUT_DEFAULT, CFG.CONF_DEFAULT, "Играть")
    if LOG:
        LOG.info("👆 Запускаем игру... ⏱️")
    time.sleep(CFG.DELAY_AFTER_CLICK)
    return pids_before


def step3_wait_for_game_process(pids_before: frozenset) -> Optional[int]:
    game_pid = detect_new_pid(pids_before)
    if game_pid:
        if LOG:
            LOG.info(f"✅ Игра запущена, PID={game_pid}")
    else:
        if LOG:
            LOG.info("⚠️ Процесс игры не обнаружен")
    return game_pid


def step3_ensure_game_window():
    ensure_maximized(CFG.WINDOW_GAME_HINTS, "Tanks Blitz")
    if LOG:
        LOG.detail("✅ Окно игры на весь экран")


# ============================================================================
# БЛОК 14A. ЛОГИКА РЕЖИМА 0 (ДО АНГАРА) - НОВАЯ ЛОГИКА ПО ТЗ
# ============================================================================

def _find_skip_red_on_screen() -> Optional[Tuple[str, int, int, float]]:
    """Вспомогательная функция: поиск красной кнопки на текущем экране."""
    screen = _screenshot_gray()
    return find_best_of(CFG.IMG_DO_ANGARA_SKIP_RED, screen, CFG.CONF_LOW)


def _click_skip_red_and_wait_disappear(bx: int, by: int, name: str) -> bool:
    """
    Шаг 2: нажать кнопку и ждать её исчезновения до 10 секунд.
    Возвращает True если кнопка исчезла, False если не исчезла за 10 секунд.
    """
    if LOG:
        LOG.detail(f"👆 Нажатие кнопки 'Пропустить (красная)'")
    click(bx, by)
    
    if LOG:
        LOG.detail(f"⏳ Проверка исчезновения кнопки (макс. {CFG.DO_ANGARA_DISAPPEAR_TIMEOUT:.0f} сек)")
    
    deadline = time.time() + CFG.DO_ANGARA_DISAPPEAR_TIMEOUT
    while time.time() < deadline:
        screen = _screenshot_gray()
        still = find_best_of(CFG.IMG_DO_ANGARA_SKIP_RED, screen, CFG.CONF_LOW)
        if still is None:
            if LOG:
                LOG.detail(f"✅ Кнопка исчезла с экрана")
            return True
        time.sleep(random.uniform(CFG.POLL_MIN, CFG.POLL_MAX))
    
    if LOG:
        LOG.detail(f"⚠️ Кнопка не исчезла за {CFG.DO_ANGARA_DISAPPEAR_TIMEOUT:.0f} секунд")
    return False


def _watch_for_skip_red_appearance() -> Optional[Tuple[str, int, int, float]]:
    """
    Шаг 3: наблюдение за появлением кнопки в течение 10 секунд.
    Возвращает найденную кнопку или None, если за 10 секунд кнопка не появилась.
    """
    if LOG:
        LOG.detail(f"🔍 Наблюдение за появлением кнопки (10 сек)")
    
    deadline = time.time() + CFG.DO_ANGARA_WATCH_TIMEOUT
    while time.time() < deadline:
        screen = _screenshot_gray()
        found = find_best_of(CFG.IMG_DO_ANGARA_SKIP_RED, screen, CFG.CONF_LOW)
        if found:
            if LOG:
                LOG.detail(f"🔄 Кнопка появилась снова")
            return found
        time.sleep(random.uniform(CFG.POLL_MIN, CFG.POLL_MAX))
    
    if LOG:
        LOG.detail(f"✅ Кнопка не появлялась 10 секунд — сценарий завершён")
    return None


def step_do_angara() -> bool:
    """
    Полный сценарий режима 0 "До ангара" по новому ТЗ.
    Возвращает True при успешном завершении.
    """
    if LOG:
        LOG.info("🎯 Режим 0: До ангара")

    # ---- НОВАЯ ЛОГИКА ПО ТЗ ----
    # Переменная для контроля основного цикла
    success = False
    
    # Основной цикл продолжается до успешного завершения
    while not success:
        if LOG:
            LOG.detail("Ищем кнопку \"пропустить красная\"")
        
        # Шаг 1: поиск кнопки на экране
        found = _find_skip_red_on_screen()
        
        if found is None:
            # Кнопки нет на экране — продолжаем поиск
            time.sleep(random.uniform(CFG.POLL_MIN, CFG.POLL_MAX))
            continue
        
        # Кнопка найдена
        name, bx, by, score = found
        if LOG:
            LOG.detail(f"Найдена кнопка \"пропустить красная\"")
        
        # Шаг 2: ожидание 5 секунд
        if LOG:
            LOG.detail("Ожидание 5 секунд перед проверкой...")
        time.sleep(5.0)
        
        # Шаг 3: проверка, видна ли кнопка через 5 секунд
        screen = _screenshot_gray()
        still_visible = find_best_of(CFG.IMG_DO_ANGARA_SKIP_RED, screen, CFG.CONF_LOW)
        
        if still_visible is None:
            # Кнопка исчезла за 5 секунд — начинаем поиск заново
            if LOG:
                LOG.detail("Через 5 секунд кнопка исчезла. Начинаем поиск заново.")
            continue
        
        # Кнопка всё ещё на экране — нажимаем
        if LOG:
            LOG.detail("Прошло 5 секунд. Кнопка всё ещё на экране. Нажимаем.")
        
        # Нажатие кнопки
        click(bx, by)
        if LOG:
            LOG.detail("Нажали кнопку \"пропустить красная\"")
        
        # Шаг 4: проверка успешности нажатия (цикл до исчезновения)
        while True:
            if LOG:
                LOG.detail("Ожидание 5 секунд после нажатия...")
            time.sleep(5.0)
            
            # Проверяем, исчезла ли кнопка
            screen_after = _screenshot_gray()
            still_after = find_best_of(CFG.IMG_DO_ANGARA_SKIP_RED, screen_after, CFG.CONF_LOW)
            
            if still_after is None:
                # Кнопка исчезла — успех
                if LOG:
                    LOG.detail("Кнопка исчезла.")
                    LOG.detail("Подтверждаем успешное нажатие.")
                success = True
                break
            else:
                # Кнопка всё ещё на экране — повторяем нажатие
                if LOG:
                    LOG.detail("Через 5 секунд кнопка всё ещё на экране.")
                    LOG.detail("Повторяем нажатие.")
                
                # Повторное нажатие
                click(bx, by)
                if LOG:
                    LOG.detail("Нажали кнопку \"пропустить красная\"")
                # Цикл повторяется
    
    if LOG:
        LOG.info("✅ Режим 0: До ангара — успешно завершён")
    return True


# ============================================================================
# БЛОК 14B. ЛОГИКА РЕЖИМОВ 1-3
# ============================================================================

def step4_search_battle() -> bool:
    """
    Поиск кнопки "В бой!" с таймаутом BATTLE_SEARCH_TIMEOUT (300 сек).
    После нахождения — клик с упрощённой логикой подтверждения:
    - до 10 циклов
    - каждый цикл: клик + проверка исчезновения в течение 3 сек
    """
    if LOG:
        LOG.detail(f"🔍 Поиск 'В бой!' (таймаут {CFG.BATTLE_SEARCH_TIMEOUT:.0f}с)")

    deadline = time.time() + CFG.BATTLE_SEARCH_TIMEOUT

    while time.time() < deadline:
        screen = _screenshot_gray()
        battle = find_best_of(CFG.IMG_BATTLE, screen, CFG.CONF_LOW)
        if battle:
            name, bx, by, bscore = battle
            if LOG:
                LOG.detail(f"✅ 'В бой!' найдена score={bscore:.3f}")

            confirmed = _click_battle_with_retries_simple(name, bx, by)
            if confirmed:
                return True

            if LOG:
                LOG.detail("⚠️ Запуск боя не подтверждён — продолжаем поиск")
            continue

        time.sleep(random.uniform(CFG.POLL_MIN, CFG.POLL_MAX))

    if LOG:
        LOG.detail(f"🛑 'В бой!' не найдена за {CFG.BATTLE_SEARCH_TIMEOUT:.0f}с")
    return False


def _click_battle_with_retries_simple(name: str, x: int, y: int) -> bool:
    """
    Упрощённая логика подтверждения нажатия "В бой!".
    До 10 циклов. Каждый цикл:
    1. Клик по кнопке
    2. Проверка исчезновения в течение BATTLE_CLICK_VERIFY_WAIT секунд
    """
    for attempt in range(1, CFG.BATTLE_CLICK_MAX_ATTEMPTS + 1):
        if LOG:
            LOG.detail(
                f"🎯 Запуск боя, попытка {attempt}/{CFG.BATTLE_CLICK_MAX_ATTEMPTS}: "
                f"клик 'В бой!' ({name})"
            )

        click(x, y)
        if LOG:
            LOG.detail(f"✅ Клик 'В бой!' выполнен (попытка {attempt})")

        if _wait_for_battle_disappear(name):
            if LOG:
                LOG.info(f"✅ Запуск боя подтверждён (попытка {attempt}/{CFG.BATTLE_CLICK_MAX_ATTEMPTS})")
            return True

        if LOG:
            LOG.detail(
                f"⚠️ Попытка {attempt}/{CFG.BATTLE_CLICK_MAX_ATTEMPTS}: "
                f"запуск боя НЕ подтверждён (кнопка не исчезла за {CFG.BATTLE_CLICK_VERIFY_WAIT:.0f}с)"
            )

    if LOG:
        LOG.detail(f"🛑 Исчерпаны все {CFG.BATTLE_CLICK_MAX_ATTEMPTS} попытки запуска боя")
    return False


def _wait_for_battle_disappear(name: str) -> bool:
    """
    Ожидает исчезновения кнопки "В бой!" в течение BATTLE_CLICK_VERIFY_WAIT секунд.
    ОПТИМИЗИРОВАННАЯ ВЕРСИЯ: максимальная скорость проверки, без искусственных задержек.
    Возвращает True если кнопка исчезла, False если по-прежнему видна.
    """
    deadline = time.time() + CFG.BATTLE_CLICK_VERIFY_WAIT

    # Бесконечный цикл без sleep — максимальная частота проверок
    while time.time() < deadline:
        # Захват и поиск выполняются с максимальной скоростью
        screen = _screenshot_gray()
        still = find_on_screen(name, screen, CFG.CONF_LOW)

        if still is None:
            # Кнопка исчезла — немедленно переходим к следующему этапу
            if LOG:
                LOG.detail(f"✅ Бой подтверждён — ожидаем загрузки {CFG.BATTLE_WAIT_SEC:.0f} сек")
            time.sleep(CFG.BATTLE_WAIT_SEC)
            if LOG:
                LOG.info("🎮 Бой запущен")
            return True

        # Нет sleep — следующая итерация начинается немедленно
        # Задержка определяется только временем захвата + обработки (~20-40 мс)

    return False


# ============================================================================
# БЛОК 15. ЗАВЕРШЕНИЕ АККАУНТА / ОЧИСТКА СОСТОЯНИЯ
# ============================================================================

def _verify_clean(label: str = "") -> bool:
    """Проверяет что LGC и игры нет в процессах."""
    deadline = time.time() + CFG.CLEAN_VERIFY_TIMEOUT
    while time.time() < deadline:
        lgc_alive = any(_safe_pred(_is_lgc, p) for p in psutil.process_iter(["pid", "name", "exe"]))
        # Проверяем также наличие любых процессов игры (по заголовку или по имени)
        # Используем _safe_pred с кастомным предикатом для игры
        game_alive = False
        # Ищем процессы с признаками игры
        for p in psutil.process_iter(["pid", "name"]):
            try:
                name_lower = (p.name() or "").lower()
                if "tanks" in name_lower or "blitz" in name_lower or "wot" in name_lower:
                    game_alive = True
                    break
            except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
                continue

        if not lgc_alive and not game_alive:
            if LOG and label:
                LOG.detail(f"✅ Очистка [{label}]: процессы отсутствуют")
            return True
        time.sleep(0.5)
    if LOG and label:
        LOG.detail(f"⚠️ Очистка [{label}]: процессы не исчезли за {CFG.CLEAN_VERIFY_TIMEOUT:.0f}с")
    return False


def clean_state(game_pid: Optional[int], label: str = "") -> bool:
    """
    Полная очистка состояния:
    1. Завершение игры (по PID)
    2. Завершение LGC
    3. Завершение браузеров
    4. Проверка что все процессы завершены
    """
    # 1. Завершаем игру
    kill_game(game_pid)

    # 2. Завершаем LGC
    kill_lgc()

    # 3. Завершаем браузеры
    kill_browsers_once()

    # 4. Проверяем что все чисто
    return _verify_clean(label=label)


def _post_cleanup_pause(label: str = ""):
    """Случайная пауза между попытками (используется только после неудач)."""
    pause = random.uniform(CFG.DELAY_KILL_MIN, CFG.DELAY_KILL_MAX)
    if LOG:
        suffix = f" ({label})" if label else ""
        LOG.detail(f"⏱️ Пауза {pause:.1f}с перед следующим циклом{suffix}")
    time.sleep(pause)


def finish_account(game_pid: Optional[int]):
    """
    Завершение успешной попытки:
    1. Закрытие игры
    2. Закрытие клиента (LGC)
    3. Проверка завершения процессов
    4. Очистка кэша (через clean_state)
    5. Ожидание 5 секунд
    """
    if LOG:
        LOG.detail("🧹 Завершение успешной попытки...")

    # Полная очистка: игра → клиент → проверка
    clean_state(game_pid, label="finish")

    # Ожидание 5 секунд перед следующим запуском
    if LOG:
        LOG.detail("⏱️ Ожидание 5 секунд перед следующим запуском...")
    time.sleep(5.0)


def cleanup_before_attempt(game_pid: Optional[int], attempt: int) -> bool:
    """
    Вызывается ПЕРЕД каждой новой попыткой (жизнью).
    Убивает всё, проверяет чистоту, очищает кэш координат.
    Возвращает False если не удалось очистить — считать попытку сразу проваленной.
    """
    global _last_coords
    ok = clean_state(game_pid, label=f"pre-attempt-{attempt}")
    _last_coords = {}   # очищаем кэш координат — новый аккаунт, новый экран
    if not ok:
        if LOG:
            LOG.detail(f"🛑 pre-attempt-{attempt}: не удалось очистить процессы")
    return ok


# ============================================================================
# БЛОК 16. ПОЛНЫЙ ЦИКЛ АККАУНТА
# ============================================================================

def run_account_attempt(account: Account) -> Optional[int]:
    """
    ЗАДАЧА №1 ТЗ: game_pid прокидывается в исключение из ЛЮБОЙ точки функции.
    """
    game_pid = None
    try:
        step1_launch_lgc()
        step1_click_enter1_first()
        step1_click_cross()
        step1_click_continue()
        step1_click_enter1_twice()
        step2_enter_email(account)
        step2_enter_password(account)
        step2_click_enter2()
        pids_before = step2_click_play()

        # Определяем запуск игры по PID (без визуальных индикаторов)
        game_pid = step3_wait_for_game_process(pids_before)
        if game_pid is None:
            raise AttemptFailed("Игра не запустилась (процесс не обнаружен)")

        step3_ensure_game_window()

        # Выбор логики в зависимости от режима
        if RUN_MODE == 0:
            # Режим 0: До ангара - новая логика по ТЗ
            if not step_do_angara():
                raise AttemptFailed("Не удалось выполнить сценарий 'До ангара'")
        else:
            # Режимы 1-3: существующая логика
            if not step4_search_battle():
                raise AttemptFailed("Кнопка 'В бой!' не найдена за 300 секунд")
            # Успешный запуск боя → ожидание 7 сек
            if LOG:
                LOG.detail("⏱️ Ожидание 7 секунд после запуска боя...")
            time.sleep(7.0)

    except Exception as e:
        e.game_pid = game_pid
        if not isinstance(e, AttemptFailed):
            raise AttemptFailed(f"Неожиданная ошибка: {e}") from e
        raise

    return game_pid


_LIFE_EMOJI = {1: "🟢", 2: "🟡", 3: "🔴"}


def process_account(account: Account, idx: int, total: int) -> bool:
    """
    П.2 ТЗ: перед КАЖДОЙ новой попыткой выполняется гарантированная очистка.
    """
    game_pid = None
    for attempt in range(1, CFG.LIVES + 1):
        emoji = _LIFE_EMOJI[attempt]
        LOG.info(f"{'='*20}")
        LOG.info(f"🚀 АККАУНТ #{idx}/{total} | попытка {attempt}/{CFG.LIVES} {emoji}")
        LOG.info(f"📧 {account.email}")

        # Гарантированная очистка перед каждой попыткой
        ok = cleanup_before_attempt(game_pid, attempt)
        game_pid = None   # сбрасываем — старый PID уже убит
        if not ok:
            LOG.info(f"🛑 Попытка {attempt}: не удалось очистить процессы — пропускаем жизнь")
            LOG.detail(f"📋 Попытка {attempt}/{CFG.LIVES} | аккаунт #{idx} | причина: очистка процессов не удалась")
            continue

        if attempt > 1:
            # Эта очистка последовала за неудачной предыдущей попыткой
            _post_cleanup_pause(label=f"после неудачной попытки {attempt - 1}/{CFG.LIVES}")

        t_attempt = time.time()
        try:
            game_pid = run_account_attempt(account)
            # Успешное завершение — используем новую последовательность
            finish_account(game_pid)
            game_pid = None
            elapsed = fmt_duration(time.time() - t_attempt)
            LOG.info(f"✅ Аккаунт #{idx} выполнен за ⏱️ {elapsed}")
            return True
        except AttemptFailed as e:
            game_pid = getattr(e, "game_pid", None)
            elapsed = fmt_duration(time.time() - t_attempt)
            LOG.info(f"🛑 Ошибка (попытка {attempt}/{CFG.LIVES}): {e.reason}")
            LOG.detail(
                f"📋 Попытка {attempt}/{CFG.LIVES} | аккаунт #{idx} | "
                f"причина: {e.reason} | время до ошибки: {elapsed}"
                + (f" | PID игры: {game_pid}" if game_pid else "")
            )
            if CFG.DEBUG:
                LOG.detail(traceback.format_exc())
            # game_pid теперь содержит реальный PID — cleanup_before_attempt закроет её на следующей итерации

    LOG.info(f"💀 АККАУНТ #{idx} — все {CFG.LIVES} жизни исчерпаны")
    # финальная очистка если последняя попытка тоже упала
    ok_final = cleanup_before_attempt(game_pid, attempt=CFG.LIVES + 1)
    if ok_final:
        _post_cleanup_pause(label="аккаунт провален")
    return False


# ============================================================================
# БЛОК 17. ФАЙЛОВЫЙ I/O
# ============================================================================

def load_accounts(path: str) -> List[Account]:
    """Загружает аккаунты в зависимости от глобального ACCOUNT_FORMAT.

    FMT_3: email:пароль_от_почты:пароль_от_аккаунта
           → mail_password = parts[1], account_password = parts[2:]
           → для входа всегда используется account_password

    FMT_2: email:пароль_от_аккаунта
           → mail_password = "" (пусто), account_password = parts[1:]
           → для входа всегда используется account_password

    raw_line сохраняется точь-в-точь из файла — именно она пишется на выход.
    """
    accounts: List[Account] = []
    skipped = 0
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\r\n")
            if not line.strip():
                continue
            parts = line.split(":")

            if ACCOUNT_FORMAT == "FMT_2":
                # Минимум 2 части: email + пароль
                if len(parts) < 2:
                    skipped += 1
                    continue
                accounts.append(Account(
                    email=parts[0],
                    mail_password="",                    # не используется, поле для совместимости
                    account_password=":".join(parts[1:]),
                    raw_line=line,
                ))
            else:  # FMT_3
                # Минимум 3 части: email + пароль почты + пароль аккаунта
                if len(parts) < 3:
                    skipped += 1
                    continue
                accounts.append(Account(
                    email=parts[0],
                    mail_password=parts[1],              # хранится, но не используется
                    account_password=":".join(parts[2:]),
                    raw_line=line,
                ))

    if skipped and LOG:
        LOG.detail(f"⚠️ Пропущено {skipped} строк с неверным форматом в {path}")
    return accounts


def save_account(path: str, account: Account):
    with open(path, "a", encoding="utf-8") as f:
        f.write(account.raw_line + "\n")


# ============================================================================
# БЛОК 18. СТАТИСТИКА
# ============================================================================

def print_account_stats(pstat: PassStats, total: int, acc_time: float):
    LOG.info(
        f"📊 Проход {pstat.pass_number}: всего {total} | "
        f"успешно {pstat.success} | провал {pstat.failed} | "
        f"⏱️ время на акк: {fmt_duration(acc_time)}"
    )


def print_final_stats(stats: RunStats, reason: str):
    LOG.header(f"🛑 КОД ОСТАНОВЛЕН {reason} 🛑")
    if stats.last_index is not None:
        LOG.info(f"ℹ️ Последний обработанный аккаунт #{stats.last_index} ({stats.last_result}) ℹ️")
    else:
        LOG.info("ℹ️ Ни один аккаунт не был полностью обработан ℹ️")

    total_time = time.time() - stats.start_time
    total_proc = stats.overall_success() + stats.overall_failed()
    avg = (total_time / total_proc) if total_proc else 0.0

    LOG.header("📊 ИТОГОВАЯ СТАТИСТИКА 📊")
    LOG.info(
        f"📊 Всего: {stats.total_accounts} | "
        f"Успешно: {stats.overall_success()} | "
        f"Провал: {stats.overall_failed()}"
    )
    LOG.info(f"⏱️ Общее время: {fmt_duration(total_time)}")
    LOG.info(f"⏱️ Среднее на аккаунт: {fmt_duration(avg)}")

    fp = stats.first_pass()
    if fp:
        fp_avg = (fp.total_sec / fp.processed) if fp.processed else 0.0
        LOG.info(
            f"📊 Проход 1: всего {stats.total_accounts} | "
            f"успешно {fp.success} | провал {fp.failed} | "
            f"⏱️ {fmt_duration(fp.total_sec)} | ср: {fmt_duration(fp_avg)}"
        )


# ============================================================================
# БЛОК 19. CTRL+C / ЕДИНЫЙ ОБРАБОТЧИК ИСКЛЮЧЕНИЙ
# ============================================================================

_stats_ref: Optional[RunStats] = None


def _sig_handler(signum, frame):
    if LOG and _stats_ref:
        print_final_stats(_stats_ref, "(Ctrl+C)")
        LOG.close()
    if _MSS:
        _MSS.close()
    stop_helper_processes()
    stop_watchdog()
    sys.exit(0)


def _fatal(msg: str, exc: Optional[Exception] = None):
    print(f"\n❌ {msg}")
    if LOG:
        LOG.detail(f"❌ FATAL: {msg}")
        if exc:
            LOG.detail(traceback.format_exc())
        LOG.close()
    if _MSS:
        _MSS.close()
    if CFG.DEBUG and exc:
        traceback.print_exc()
    stop_helper_processes()
    stop_watchdog()
    sys.exit(1)


# ============================================================================
# БЛОК 20. ВВОД ЧИСЛА ПРОХОДОВ И ФОРМАТА
# ============================================================================

def ask_mode() -> int:
    """Запрашивает количество проходов (режим работы).
    Возвращает 0, 1, 2 или 3.
    """
    print()
    print("📋 Выберите количество проходов (режим работы):")
    print("  0 — До ангара")
    print("  1 — существующий режим (1 проход)")
    print("  2 — существующий режим (2 прохода)")
    print("  3 — существующий режим (3 прохода)")
    print()
    while True:
        raw = input("Введите число (0, 1, 2 или 3): ").strip()
        if raw in ("0", "1", "2", "3"):
            mode = int(raw)
            mode_names = {
                0: "До ангара",
                1: "существующий режим (1 проход)",
                2: "существующий режим (2 прохода)",
                3: "существующий режим (3 прохода)",
            }
            print(f"✅ Выбран режим: {mode_names[mode]}")
            return mode
        print("⚠️ Введите 0, 1, 2 или 3")


def ask_format() -> str:
    """Запрашивает формат входных данных перед запуском.
    Возвращает 'FMT_3' или 'FMT_2'.
    """
    print()
    print("📋 Выберите формат аккаунтов в файле:")
    print("  1 — email:пароль_от_почты:пароль_от_аккаунта")
    print("      (для входа используется пароль аккаунта)")
    print("  2 — email:пароль_от_аккаунта")
    print("      (для входа используется пароль аккаунта)")
    print()
    while True:
        raw = input("Формат (1 или 2): ").strip()
        if raw == "1":
            print("✅ Формат: email:пароль_от_почты:пароль_от_аккаунта")
            print("ℹ️ Для входа всегда используется пароль аккаунта")
            return "FMT_3"
        if raw == "2":
            print("✅ Формат: email:пароль_от_аккаунта")
            print("ℹ️ Для входа всегда используется пароль аккаунта")
            return "FMT_2"
        print("⚠️ Введите 1 или 2")


# ============================================================================
# БЛОК 21. ГЛАВНЫЙ ЦИКЛ
# ============================================================================

def main():
    global LOG, TCACHE, _MSS, _stats_ref, ACCOUNT_FORMAT, RUN_MODE

    signal.signal(signal.SIGINT, _sig_handler)

    # Логгер создаём до preflight чтобы всё записалось
    try:
        os.makedirs(CFG.LOGS_DIR, exist_ok=True)
        LOG = Logger(CFG.LOGS_DIR)
    except Exception as e:
        print(f"❌ Не удалось создать папку логов: {CFG.LOGS_DIR}\n{e}")
        sys.exit(1)

    LOG.header(
        "🚀 Запуск. Авто-Обучение",
        f"📁 Папка проекта: {CFG.BASE_DIR}",
        f"📋 Логи: {LOG.file_path}",
    )

    # Предварительная проверка конфигурации
    try:
        preflight_check()
    except StartupError as e:
        _fatal(str(e), e)

    # Выбор режима (количество проходов)
    RUN_MODE = ask_mode()
    if LOG:
        LOG.detail(f"📋 Режим работы: {RUN_MODE}")

    # Выбор формата аккаунтов (до загрузки — парсер зависит от формата)
    ACCOUNT_FORMAT = ask_format()
    if LOG:
        LOG.detail(f"📋 Формат аккаунтов: {ACCOUNT_FORMAT}")

    # Инициализация захвата экрана (mss — быстрее pyautogui.screenshot)
    _MSS = mss.mss()

    # Загрузка шаблонов
    TCACHE = TemplateCache(CFG.IMAGES_DIR)
    LOG.info(f"✅ Загружено шаблонов: {TCACHE.count()}")

    # Проверка что все обязательные шаблоны загружены
    missing = [img for img in CFG.REQUIRED_IMAGES if not TCACHE.has(img)]
    if missing:
        _fatal(f"Не удалось загрузить шаблоны:\n  " + "\n  ".join(missing))

    # Загрузка аккаунтов
    try:
        accounts = load_accounts(CFG.PATH_INITIAL)
    except Exception as e:
        _fatal(f"Ошибка чтения файла аккаунтов: {e}", e)
        return

    LOG.header(f"ℹ️ Загружено аккаунтов: {len(accounts)}")

    # Определяем количество проходов в зависимости от режима
    passes = RUN_MODE if RUN_MODE > 0 else 1  # для режима 0 тоже 1 проход (как и было)
    if RUN_MODE > 0:
        # Для режимов 1-3 используем введённое значение как количество проходов
        # Для режима 0 всегда 1 проход, но логика обработки другая
        pass

    start_watchdog()

    # Автоматический запуск хелперов (с учётом режима)
    start_helper_processes()

    # Начальная очистка
    LOG.info("🧹 Начальная очистка процессов...")
    kill_lgc()
    kill_browsers_once()
    LOG.info("✅ Очистка завершена")

    stats = RunStats(total_accounts=len(accounts), passes_planned=passes)
    _stats_ref = stats

    try:
        for pass_num in range(1, passes + 1):
            LOG.header(f"{pass_num}️⃣ ПРОХОД {pass_num} из {passes} {pass_num}️⃣")
            pstat = PassStats(pass_number=pass_num)
            stats.pass_stats.append(pstat)

            for idx, account in enumerate(accounts, start=1):
                t0 = time.time()

                success = process_account(account, idx, len(accounts))

                acc_time = time.time() - t0
                pstat.total_sec += acc_time
                pstat.processed += 1

                if success:
                    pstat.success += 1
                    stats.consec_exhausted = 0
                    stats.last_result = "успешно"
                    LOG.info(f"✅ Аккаунт #{idx} — успешно")
                    if pass_num == 1:
                        save_account(CFG.PATH_SUCCESS, account)
                        LOG.info(f"💾 Сохранён: {CFG.PATH_SUCCESS}")
                else:
                    pstat.failed += 1
                    stats.consec_exhausted += 1
                    stats.last_result = "провал"
                    LOG.info(f"❌ Аккаунт #{idx} — провал")
                    if pass_num == 1:
                        save_account(CFG.PATH_FAILED, account)
                        LOG.info(f"💾 Сохранён: {CFG.PATH_FAILED}")

                stats.last_index = idx
                print_account_stats(pstat, len(accounts), acc_time)

                if stats.consec_exhausted >= CFG.CONSEC_FAIL_LIMIT:
                    print_final_stats(
                        stats,
                        f"({CFG.CONSEC_FAIL_LIMIT} провалов подряд)"
                    )
                    stop_helper_processes()
                    stop_watchdog()
                    if _MSS:
                        _MSS.close()
                    LOG.close()
                    sys.exit(1)

    except Exception as e:
        _fatal(f"Неожиданная ошибка: {e}", e)

    print_final_stats(stats, "(все проходы выполнены)")
    stop_helper_processes()
    stop_watchdog()
    if _MSS:
        _MSS.close()
    LOG.close()


if __name__ == "__main__":
    main()