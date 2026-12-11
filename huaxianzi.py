# -*- coding: utf-8 -*-
"""
花仙子 —— 家庭花卉养护助手（单文件版）

功能：本地养护知识库 + 个人植物档案 + 到期提醒
数据：同目录下的 huaxianzi.db（首次运行自动创建）
运行：双击 huaxianzi.py，或命令行 python huaxianzi.py
依赖：pip install kivy==2.3.2 kivymd==1.2.0
"""

import os
import sys
import sqlite3
import traceback
from datetime import datetime, timedelta

# 双击运行时不要再让 Kivy 解析命令行参数，避免莫名闪退
os.environ.setdefault("KIVY_NO_ARGS", "1")

APP_DIR = os.path.dirname(os.path.abspath(globals().get("__file__") or sys.argv[0]))
DB_FILE = None      # 实际路径在 init_paths() 里按平台决定
LOG_FILE = None

from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.utils import platform as kivy_platform

from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.label import MDLabel
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import MDDialog
from kivymd.uix.button import MDFlatButton, MDIconButton, MDRaisedButton
from kivymd.uix.textfield import MDTextField
from kivymd.uix.bottomnavigation import MDBottomNavigation, MDBottomNavigationItem

# ---------------- 配色 ----------------
COLOR_PRIMARY = (0.235, 0.596, 0.353, 1)      # 主色：柔和绿
COLOR_PRIMARY_DARK = (0.153, 0.431, 0.259, 1)
COLOR_BG = (0.965, 0.976, 0.965, 1)
COLOR_HINT = (0.52, 0.56, 0.52, 1)
COLOR_WARN = (0.855, 0.427, 0.208, 1)
COLOR_OK = (0.298, 0.616, 0.400, 1)

TIME_FMT = "%Y-%m-%d %H:%M:%S"


def init_paths():
    """数据库/日志位置按平台决定：安卓上 APK 内部是只读的，必须写到应用私有目录。"""
    global DB_FILE, LOG_FILE
    base = APP_DIR
    if kivy_platform == "android":
        try:
            base = MDApp.get_running_app().user_data_dir
        except Exception:
            base = APP_DIR
    DB_FILE = os.environ.get("HXZ_DB") or os.path.join(base, "huaxianzi.db")
    LOG_FILE = os.path.join(base, "huaxianzi_error.log")


# ---------------- 中文字体（Kivy 默认字体没有汉字，必须替换） ----------------
def register_cjk_font():
    """把 Kivy 默认字体整体替换成系统中文字体，否则所有中文显示成方框。"""
    candidates = [
        r"C:\Windows\Fonts\Deng.ttf",           # Windows 等线
        r"C:\Windows\Fonts\simhei.ttf",         # Windows 黑体
        r"C:\Windows\Fonts\msyh.ttc",           # Windows 微软雅黑
        r"C:\Windows\Fonts\simsun.ttc",         # Windows 宋体
        "/system/fonts/NotoSansCJK-Regular.ttc",        # Android
        "/system/fonts/NotoSansSC-Regular.otf",
        "/system/fonts/DroidSansFallbackFull.ttf",
        "/system/fonts/DroidSansFallback.ttf",
        "/System/Library/Fonts/PingFang.ttc",   # macOS
    ]
    for path in candidates:
        if path and os.path.exists(path):
            for name in ("Roboto", "RobotoMedium", "RobotoBlack", "RobotoLight", "RobotoThin"):
                try:
                    LabelBase.register(name=name, fn_regular=path)
                except Exception:
                    pass
            return True
    return False


# ---------------- 本地知识库 ----------------
FLOWER_LIB = {
    "绿萝": {"water": 7, "fertilizer": 30, "light": "明亮散射光，忌直射", "temp": "15~30℃",
             "tip": "土表发白再浇；积水会烂根，盆底要能漏水。"},
    "龟背竹": {"water": 10, "fertilizer": 45, "light": "半阴散射光", "temp": "18~28℃",
               "tip": "喜欢湿润，可常给叶面喷雾；气生根别埋土。"},
    "茉莉": {"water": 3, "fertilizer": 15, "light": "全日照，每天≥6小时", "temp": "15~30℃",
             "tip": "花后及时修剪，勤施薄肥才反复开花。"},
    "君子兰": {"water": 10, "fertilizer": 60, "light": "明亮散射光", "temp": "15~25℃",
               "tip": "宁干勿湿，别把水浇进叶心，容易烂心。"},
    "虎皮兰": {"water": 15, "fertilizer": 60, "light": "耐阴也能全日照", "temp": "15~30℃",
               "tip": "极耐旱，一个月浇一两次即可，冬季断水。"},
    "文竹": {"water": 7, "fertilizer": 25, "light": "柔和散射光", "temp": "15~25℃",
             "tip": "怕干怕晒，空气干燥时喷雾；黄叶多为缺水或直晒。"},
    "吊兰": {"water": 7, "fertilizer": 20, "light": "明亮散射光", "temp": "15~25℃",
             "tip": "适应性强，走茎小苗可剪下直接水培。"},
    "多肉": {"water": 14, "fertilizer": 60, "light": "充足光照", "temp": "10~28℃",
             "tip": "少浇水、多通风，浇水后别暴晒，避免闷根。"},
    "月季": {"water": 5, "fertilizer": 20, "light": "全日照", "temp": "15~28℃",
             "tip": "花后修剪残花，注意通风预防黑斑病。"},
}


def match_flower(variety):
    """把用户输入的品种尽量匹配到知识库里的标准名。"""
    if not variety:
        return None
    text = variety.replace(" ", "")
    if text in FLOWER_LIB:
        return text
    for key in FLOWER_LIB:
        if key in text or text in key:
            return key
    return None


# ---------------- 数据库 ----------------
def connect():
    return sqlite3.connect(DB_FILE)


def init_database():
    conn = connect()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS plants (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        variety TEXT NOT NULL,
        location TEXT,
        water_cycle INTEGER,
        fertilizer_cycle INTEGER,
        last_water TEXT,
        last_fertilizer TEXT,
        create_time TEXT
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS care_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        plant_id INTEGER,
        care_type TEXT,
        log_time TEXT
    )""")
    conn.commit()
    conn.close()


def query_all_plants():
    conn = connect()
    rows = conn.execute("SELECT * FROM plants ORDER BY id").fetchall()
    conn.close()
    return rows


def query_one_plant(pid):
    conn = connect()
    row = conn.execute("SELECT * FROM plants WHERE id=?", (pid,)).fetchone()
    conn.close()
    return row


def add_new_plant(name, variety, location, water_cycle, fertilizer_cycle):
    now_str = datetime.now().strftime(TIME_FMT)
    conn = connect()
    conn.execute(
        "INSERT INTO plants(name, variety, location, water_cycle, fertilizer_cycle, "
        "last_water, last_fertilizer, create_time) VALUES (?,?,?,?,?,?,?,?)",
        (name, variety, location, water_cycle, fertilizer_cycle, now_str, now_str, now_str),
    )
    conn.commit()
    conn.close()


def _mark(pid, kind):
    now_str = datetime.now().strftime(TIME_FMT)
    field = "last_water" if kind == "浇水" else "last_fertilizer"
    conn = connect()
    conn.execute("UPDATE plants SET %s=? WHERE id=?" % field, (now_str, pid))
    conn.execute(
        "INSERT INTO care_log(plant_id, care_type, log_time) VALUES (?,?,?)",
        (pid, kind, now_str),
    )
    conn.commit()
    conn.close()


def mark_water(pid):
    _mark(pid, "浇水")


def mark_fertilizer(pid):
    _mark(pid, "施肥")


def delete_plant_record(pid):
    conn = connect()
    conn.execute("DELETE FROM plants WHERE id=?", (pid,))
    conn.execute("DELETE FROM care_log WHERE plant_id=?", (pid,))
    conn.commit()
    conn.close()


def parse_time(text):
    try:
        return datetime.strptime(text, TIME_FMT)
    except Exception:
        return None


def care_status(last_text, cycle):
    """返回 (描述文字, 是否到期)。"""
    last = parse_time(last_text)
    if last is None:
        return "暂无记录", True
    passed = (datetime.now() - last).days
    left = int(cycle or 0) - passed
    prefix = "今天刚做过" if passed == 0 else "上次 %d 天前" % passed
    if left > 0:
        return "%s · 还有 %d 天" % (prefix, left), False
    if left == 0:
        return "%s · 今天该做了" % prefix, True
    return "%s · 已超 %d 天" % (prefix, -left), True


def get_todo_task_list():
    """扫一遍档案，算出今天到期（或已超期）的养护任务。"""
    tasks = []
    for row in query_all_plants():
        pid, name, variety, loc, w_cycle, f_cycle, last_w, last_f, ctime = row
        for kind, last, cycle in (("浇水", last_w, w_cycle), ("施肥", last_f, f_cycle)):
            last_dt = parse_time(last)
            if last_dt is None:
                continue
            over = (datetime.now() - last_dt).days - int(cycle or 0)
            if over >= 0:
                tasks.append({"pid": pid, "name": name, "task": kind, "over": over})
    return tasks


# ---------------- 界面 ----------------
def hint_label(text, height=80):
    lbl = MDLabel(
        text=text,
        halign="center",
        size_hint_y=None,
        height=dp(height),
        theme_text_color="Custom",
        text_color=COLOR_HINT,
    )
    lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (w - dp(16), None)))
    return lbl


def wrap_label(text, height, font_style="Body2", color=None):
    lbl = MDLabel(text=text, size_hint_y=None, height=dp(height), font_style=font_style)
    if color:
        lbl.theme_text_color = "Custom"
        lbl.text_color = color
    lbl.bind(width=lambda inst, w: setattr(inst, "text_size", (w - dp(8), None)))
    return lbl


def flat_btn(text, callback, color=None):
    btn = MDFlatButton(text=text, size_hint_y=None, height=dp(34))
    if color:
        btn.theme_text_color = "Custom"
        btn.text_color = color
    btn.bind(on_release=callback)
    return btn


class MainScreen(MDScreen):
    """整个 App 只有这一个屏幕：顶部标题 + 底部四个标签页。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.dialog = None
        self._editing_lock = False

        root = MDBoxLayout(orientation="vertical", md_bg_color=COLOR_BG)

        # ---- 顶部标题 ----
        header = MDCard(
            orientation="vertical",
            size_hint_y=None,
            height=dp(84),
            radius=[0, 0, 0, 0],
            elevation=0,
            padding=[dp(18), dp(12)],
            spacing=dp(2),
            md_bg_color=COLOR_PRIMARY,
        )
        header.add_widget(MDLabel(
            text="花仙子", bold=True, font_style="H5",
            theme_text_color="Custom", text_color=(1, 1, 1, 1),
            size_hint_y=None, height=dp(34),
        ))
        self.sub_title = MDLabel(
            text="本地养护知识库 · 植物档案 · 到期提醒",
            theme_text_color="Custom", text_color=(1, 1, 1, 0.85),
            size_hint_y=None, height=dp(22), font_style="Caption",
        )
        header.add_widget(self.sub_title)
        root.add_widget(header)

        # ---- 底部四个标签 ----
        # 注意：KivyMD 1.2.0 的 MDBottomNavigation 在 __init__ 阶段就设置
        # panel_color / text_color_* 会访问尚未生成的 ids.tab_bar 而崩溃，
        # 所以这里先建空对象，颜色等 kv 规则生效后再赋值。
        self.nav = MDBottomNavigation()
        try:
            self.nav.panel_color = (1, 1, 1, 1)
            self.nav.text_color_normal = (0.45, 0.48, 0.45, 1)
            self.nav.text_color_active = COLOR_PRIMARY_DARK
        except Exception:
            pass
        self.garden_box = self._add_tab("garden", "我的花园", "flower", top_pad=dp(12))
        self.todo_box = self._add_tab("todo", "待办提醒", "clock-outline", top_pad=dp(12))
        self.add_col, self.add_box = self._add_fixed_tab("add", "添加植物", "plus")
        self.kb_box = self._add_tab("kb", "养护知识", "book-open-variant", top_pad=dp(12))

        root.add_widget(self.nav)
        self.add_widget(root)

        self._build_add_form()
        self.refresh_kb()
        self.refresh_garden()
        self.refresh_todo()

        # 每 30 秒静默重算一次，保证"到期提醒"不会长时间滞后
        Clock.schedule_interval(self.refresh_todo, 30)

    # ---------- 标签页骨架 ----------
    def _add_tab(self, name, text, icon, top_pad=None):
        item = MDBottomNavigationItem(name=name, text=text, icon=icon)
        scroll = MDScrollView()
        box = MDBoxLayout(
            orientation="vertical",
            # 底部多留 72dp：底栏是叠加在内容之上的，不留白最后一屏会被挡住
            padding=[dp(12), top_pad or dp(12), dp(12), dp(72)],
            spacing=dp(10),
            size_hint_y=None,
        )
        box.bind(minimum_height=box.setter("height"))
        scroll.add_widget(box)
        item.add_widget(scroll)
        self.nav.add_widget(item)
        return box

    def _add_fixed_tab(self, name, text, icon):
        """内容可滚动 + 底部固定操作区的标签页，用于表单。"""
        item = MDBottomNavigationItem(name=name, text=text, icon=icon)
        col = MDBoxLayout(
            orientation="vertical",
            padding=[dp(12), dp(14), dp(12), dp(8)],
            spacing=dp(8),
        )
        scroll = MDScrollView()
        box = MDBoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))
        scroll.add_widget(box)
        col.add_widget(scroll)
        item.add_widget(col)
        self.nav.add_widget(item)
        return col, box

    def card(self, height=None):
        c = MDCard(
            orientation="vertical",
            size_hint_y=None,
            radius=[dp(16)],
            elevation=1,
            padding=[dp(14), dp(12), dp(14), dp(10)],
            spacing=dp(4),
            md_bg_color=(1, 1, 1, 1),
        )
        if height:
            c.height = dp(height)
        return c

    # ---------- 我的花园 ----------
    def refresh_garden(self):
        self.garden_box.clear_widgets()
        rows = query_all_plants()
        count = len(rows)
        self.sub_title.text = "共 %d 盆植物 · 本地档案保存在本机" % count

        if not rows:
            self.garden_box.add_widget(hint_label(
                "花园还是空的\n去「添加植物」记下第一盆花吧", height=120))
            return

        for row in rows:
            pid, name, variety, loc, w_cycle, f_cycle, last_w, last_f, ctime = row
            card = self.card(height=176)

            card.add_widget(MDLabel(
                text="%s · %s" % (name, variety), font_style="H6", bold=True,
                size_hint_y=None, height=dp(30),
            ))
            card.add_widget(MDLabel(
                text="摆放位置：%s" % (loc or "未填写"), font_style="Caption",
                theme_text_color="Custom", text_color=COLOR_HINT,
                size_hint_y=None, height=dp(20),
            ))

            w_text, w_due = care_status(last_w, w_cycle)
            f_text, f_due = care_status(last_f, f_cycle)
            card.add_widget(wrap_label(
                "浇水（每 %s 天）：%s" % (w_cycle, w_text), 24,
                "Body2", COLOR_WARN if w_due else COLOR_OK))
            card.add_widget(wrap_label(
                "施肥（每 %s 天）：%s" % (f_cycle, f_text), 24,
                "Body2", COLOR_WARN if f_due else COLOR_OK))

            ops = MDBoxLayout(
                orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(2))
            ops.add_widget(flat_btn("浇水", lambda *a, p=pid: self.do_care(p, "浇水")))
            ops.add_widget(flat_btn("施肥", lambda *a, p=pid: self.do_care(p, "施肥")))
            ops.add_widget(flat_btn("详情", lambda *a, p=pid: self.show_detail(p)))
            ops.add_widget(flat_btn("删除", lambda *a, p=pid: self.confirm_delete(p), COLOR_WARN))
            card.add_widget(ops)

            self.garden_box.add_widget(card)

    def do_care(self, pid, kind):
        if kind == "浇水":
            mark_water(pid)
        else:
            mark_fertilizer(pid)
        self.refresh_garden()
        self.refresh_todo()

    def show_detail(self, pid):
        row = query_one_plant(pid)
        if not row:
            return
        pid, name, variety, loc, w_cycle, f_cycle, last_w, last_f, ctime = row
        kb = FLOWER_LIB.get(match_flower(variety), {})
        lines = [
            "名称：%s    品种：%s" % (name, variety),
            "摆放位置：%s" % (loc or "未填写"),
            "",
            "浇水周期：每 %s 天（%s）" % (w_cycle, care_status(last_w, w_cycle)[0]),
            "施肥周期：每 %s 天（%s）" % (f_cycle, care_status(last_f, f_cycle)[0]),
            "建档时间：%s" % (ctime or "-"),
            "",
            "【养护参考】",
            "光照：%s" % kb.get("light", "暂无（可在品种里写标准名，如绿萝）"),
            "适宜温度：%s" % kb.get("temp", "暂无"),
            "小贴士：%s" % kb.get("tip", "暂无"),
        ]
        dlg = MDDialog(
            title="%s · %s" % (name, variety),
            text="\n".join(lines),
            buttons=[MDFlatButton(text="关闭")],
        )
        dlg.buttons[0].bind(on_release=lambda *a: dlg.dismiss())
        dlg.open()

    def confirm_delete(self, pid):
        row = query_one_plant(pid)
        name = row[1] if row else "该植物"

        def do_delete(*a):
            delete_plant_record(pid)
            dlg.dismiss()
            self.refresh_garden()
            self.refresh_todo()

        dlg = MDDialog(
            title="删除确认",
            text="要删除「%s」的档案和养护记录吗？删除后不可恢复。" % name,
            buttons=[
                MDFlatButton(text="取消"),
                MDFlatButton(text="删除", theme_text_color="Custom", text_color=COLOR_WARN),
            ],
        )
        dlg.buttons[0].bind(on_release=lambda *a: dlg.dismiss())
        dlg.buttons[1].bind(on_release=do_delete)
        dlg.open()

    # ---------- 待办提醒 ----------
    def refresh_todo(self, *args):
        if not hasattr(self, "todo_box"):
            return
        self.todo_box.clear_widgets()
        tasks = get_todo_task_list()

        if not tasks:
            self.todo_box.add_widget(hint_label(
                "今天没有到期任务\n植物们都挺好 🌿", height=100))
            return

        self.todo_box.add_widget(wrap_label(
            "今天有 %d 项养护要处理" % len(tasks), 30, "Subtitle1", COLOR_PRIMARY_DARK))

        for t in tasks:
            card = self.card(height=72)
            row = MDBoxLayout(orientation="horizontal", spacing=dp(8))
            over_text = "已超 %d 天" % t["over"] if t["over"] else "今天到期"
            info = MDBoxLayout(orientation="vertical", spacing=dp(2))
            info.add_widget(MDLabel(
                text="%s · %s" % (t["name"], t["task"]), font_style="Subtitle2",
                size_hint_y=None, height=dp(24)))
            info.add_widget(MDLabel(
                text=over_text, font_style="Caption", theme_text_color="Custom",
                text_color=COLOR_WARN, size_hint_y=None, height=dp(18)))
            row.add_widget(info)
            row.add_widget(flat_btn(
                "完成了", lambda *a, p=t["pid"], k=t["task"]: self.do_care(p, k)))
            card.add_widget(row)
            self.todo_box.add_widget(card)

    # ---------- 添加植物 ----------
    def _build_add_form(self):
        form_card = self.card()
        # 高度跟着内容走，否则表单会被裁掉
        form_card.bind(minimum_height=form_card.setter("height"))
        form_card.add_widget(MDLabel(
            text="登记一盆新植物", font_style="Subtitle1", bold=True,
            size_hint_y=None, height=dp(28)))

        self.inp_name = MDTextField(hint_text="给它起个名，如：客厅绿萝")
        self.inp_variety = MDTextField(hint_text="品种，如：绿萝 / 茉莉 / 多肉")
        self.inp_loc = MDTextField(hint_text="摆放位置，如：南阳台")
        for inp in (self.inp_name, self.inp_variety, self.inp_loc):
            form_card.add_widget(inp)

        # 两个周期并排，省一行高度，五项输入一屏放得下
        cycle_row = MDBoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(74), spacing=dp(8))
        self.inp_water = MDTextField(hint_text="浇水周期（天），空=默认")
        self.inp_fer = MDTextField(hint_text="施肥周期（天），空=默认")
        for inp in (self.inp_water, self.inp_fer):
            inp.size_hint = (0.5, 1)
            cycle_row.add_widget(inp)
        form_card.add_widget(cycle_row)

        self.add_box.add_widget(form_card)
        self.add_box.add_widget(wrap_label(
            "品种写知识库里的标准名（绿萝、龟背竹、茉莉、君子兰、虎皮兰、文竹、吊兰、多肉、月季），"
            "浇水/施肥周期会自动带出默认值。", 52, "Caption", COLOR_HINT))

        # 底部固定操作区：不随内容滚动，保存按钮始终可见
        footer = MDBoxLayout(
            orientation="vertical", size_hint_y=None, height=dp(84), spacing=dp(4))
        self.form_msg = wrap_label("", 22, "Caption", COLOR_WARN)
        footer.add_widget(self.form_msg)
        save_btn = MDRaisedButton(
            text="保存到我的花园",
            size_hint=(1, None),
            height=dp(46),
            md_bg_color=COLOR_PRIMARY,
            text_color=(1, 1, 1, 1),
        )
        save_btn.bind(on_release=self.save_plant)
        footer.add_widget(save_btn)
        self.add_col.add_widget(footer)

    def _int_or(self, text, default):
        text = (text or "").strip()
        if not text:
            return default, None
        try:
            value = int(float(text))
        except ValueError:
            return None, "周期只能填数字（天数），请检查再保存。"
        if value <= 0:
            return None, "周期要大于 0 天。"
        if value > 365:
            return None, "周期是不是填得太大了？请填 1~365 天。"
        return value, None

    def save_plant(self, *args):
        if self._editing_lock:
            return
        name = self.inp_name.text.strip()
        variety = self.inp_variety.text.strip()
        loc = self.inp_loc.text.strip() or "未填写"

        if not name or not variety:
            self.form_msg.text = "植物昵称和品种都要填哦。"
            return

        std = match_flower(variety)
        ref = FLOWER_LIB.get(std, {"water": 7, "fertilizer": 30})
        water, err1 = self._int_or(self.inp_water.text, ref["water"])
        fer, err2 = self._int_or(self.inp_fer.text, ref["fertilizer"])
        if err1 or err2:
            self.form_msg.text = err1 or err2
            return

        self._editing_lock = True
        try:
            add_new_plant(name, variety, loc, water, fer)
        finally:
            self._editing_lock = False

        for inp in (self.inp_name, self.inp_variety, self.inp_loc,
                    self.inp_water, self.inp_fer):
            inp.text = ""

        if std:
            self.form_msg.text = "已保存「%s」，按%s的养护节奏提醒。" % (name, std)
            self.form_msg.text_color = COLOR_OK
        else:
            self.form_msg.text = "已保存「%s」，按通用节奏（7 天浇水 / 30 天施肥）提醒。" % name
            self.form_msg.text_color = COLOR_OK

        self.refresh_garden()
        self.refresh_todo()
        self.nav.switch_tab("garden")

    # ---------- 养护知识库 ----------
    def refresh_kb(self):
        self.kb_box.clear_widgets()
        self.kb_box.add_widget(wrap_label(
            "内置 %d 种常见家庭花卉的养护要点" % len(FLOWER_LIB), 26,
            "Subtitle2", COLOR_PRIMARY_DARK))
        for name, info in FLOWER_LIB.items():
            card = self.card(height=168)
            card.add_widget(MDLabel(
                text=name, font_style="H6", bold=True,
                size_hint_y=None, height=dp(28)))
            card.add_widget(wrap_label(
                "浇水：每 %d 天    施肥：每 %d 天" % (info["water"], info["fertilizer"]),
                24, "Body2"))
            card.add_widget(wrap_label("光照：%s" % info["light"], 24, "Body2"))
            card.add_widget(wrap_label("适宜温度：%s" % info["temp"], 24, "Body2"))
            card.add_widget(wrap_label("小贴士：%s" % info["tip"], 44, "Caption", COLOR_HINT))
            self.kb_box.add_widget(card)


class HuaXianZiApp(MDApp):
    def build(self):
        self.theme_cls.primary_palette = "Green"
        self.theme_cls.accent_palette = "Pink"
        self.theme_cls.theme_style = "Light"
        self.title = "花仙子"
        init_paths()
        init_database()
        self.root_screen = MainScreen()
        return self.root_screen

    def on_start(self):
        if os.environ.get("HXZ_SMOKE") == "1":
            Clock.schedule_once(self._smoke_steps, 1.0)
            Clock.schedule_once(lambda *a: self.stop(), 8.0)

    def _smoke_steps(self, *args):
        """自检：走一遍保存档案、浇水、详情、删除的流程。"""
        try:
            scr = self.root_screen
            scr.inp_name.text = "测试绿萝"
            scr.inp_variety.text = "绿萝"
            scr.inp_loc.text = "南阳台"
            scr.save_plant()
            scr.do_care(query_all_plants()[-1][0], "浇水")
            scr.show_detail(query_all_plants()[-1][0])
            scr.refresh_todo()
            print("SMOKE OK: plants=%d todo=%d" % (
                len(query_all_plants()), len(get_todo_task_list())))
        except Exception:
            traceback.print_exc()


def main():
    register_cjk_font()
    if kivy_platform == "win":
        Window.size = (430, 780)          # 桌面上按手机竖屏比例显示
    if kivy_platform == "android":
        # 弹出软键盘时把输入框顶到键盘上方，避免被遮住
        Window.softinput_mode = "below_target"
    try:
        HuaXianZiApp().run()
    except Exception:
        detail = traceback.format_exc()
        try:
            if LOG_FILE:
                with open(LOG_FILE, "a", encoding="utf-8") as f:
                    f.write("\n[%s]\n%s\n" % (datetime.now().strftime(TIME_FMT), detail))
        except Exception:
            pass
        print(detail)
        raise


if __name__ == "__main__":
    main()
