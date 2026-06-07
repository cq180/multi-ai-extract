import sys
import os
import warnings
from PyQt5.QtCore import QUrl, Qt, QSettings, QPoint, QRect, QSize, QTimer
from PyQt5.QtWidgets import (QApplication, QMainWindow, QTabWidget, QWidget,
                             QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit,
                             QSplitter, QInputDialog, QMenu, QAction, QMessageBox,
                             QDoubleSpinBox, QLabel, QDialog, QFormLayout, QTextEdit, 
                             QDialogButtonBox, QLayout, QSizePolicy, QStyle, QScrollArea, QComboBox)
import json
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineProfile, QWebEnginePage

# 忽略 PyQt5 内部的 sipPyTypeDict 等废弃警告
warnings.filterwarnings("ignore", category=DeprecationWarning)

# 默认 AI 站点的配置
DEFAULT_AI_SITES = [
    {"name": "豆包", "url": "https://www.doubao.com/chat/"},
    {"name": "通义千问", "url": "https://tongyi.aliyun.com/qianwen/"}
]

DEFAULT_BUTTONS = [
    {"name": "快捷键1", "text": "你好，请把以下内容翻译为英文：\n"},
    {"name": "快捷键2", "text": "帮我总结一下这段话的核心要点：\n"},
    {"name": "快捷键3", "text": "请解释一下这段代码/文本：\n"},
    {"name": "快捷键4", "text": "继续\n"},
    {"name": "快捷键5", "text": "重新生成\n"}
]

class FlowLayout(QLayout):
    def __init__(self, parent=None, margin=-1, hSpacing=-1, vSpacing=-1):
        super(FlowLayout, self).__init__(parent)
        self._items = []
        self.m_hSpace = hSpacing
        self.m_vSpace = vSpacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item):
        self._items.append(item)

    def horizontalSpacing(self):
        if self.m_hSpace >= 0:
            return self.m_hSpace
        return self.smartSpacing(QStyle.PM_LayoutHorizontalSpacing)

    def verticalSpacing(self):
        if self.m_vSpace >= 0:
            return self.m_vSpace
        return self.smartSpacing(QStyle.PM_LayoutVerticalSpacing)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.doLayout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super(FlowLayout, self).setGeometry(rect)
        self.doLayout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        left, top, right, bottom = self.getContentsMargins()
        return size + QSize(left + right, top + bottom)

    def smartSpacing(self, pm):
        parent = self.parent()
        if not parent:
            return -1
        elif parent.isWidgetType():
            return parent.style().pixelMetric(pm, None, parent)
        else:
            return parent.spacing()

    def doLayout(self, rect, testOnly):
        x = rect.x()
        y = rect.y()
        lineHeight = 0
        left, top, right, bottom = self.getContentsMargins()

        spaceX = self.horizontalSpacing()
        if spaceX < 0: spaceX = 5
        spaceY = self.verticalSpacing()
        if spaceY < 0: spaceY = 5

        for item in self._items:
            spaceX_eff = spaceX
            spaceY_eff = spaceY
            
            nextX = x + item.sizeHint().width() + spaceX_eff
            if nextX - spaceX_eff > rect.right() and lineHeight > 0:
                x = rect.x()
                y = y + lineHeight + spaceY_eff
                nextX = x + item.sizeHint().width() + spaceX_eff
                lineHeight = 0

            if not testOnly:
                item.setGeometry(QRect(QPoint(x, y), item.sizeHint()))

            x = nextX
            lineHeight = max(lineHeight, item.sizeHint().height())

        return y + lineHeight - rect.y() + bottom

class ButtonEditDialog(QDialog):
    def __init__(self, name="", text="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("编辑便捷按键")
        self.resize(400, 300)
        
        layout = QFormLayout(self)
        self.name_input = QLineEdit(name)
        self.text_input = QTextEdit(text)
        
        layout.addRow("按键名称:", self.name_input)
        layout.addRow("输入文本:", self.text_input)
        
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
        
    def get_data(self):
        return self.name_input.text().strip(), self.text_input.toPlainText().strip()

class MultiAIBrowser(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("多端 AI 集成浏览器")
        
        # 统一使用 QSettings 记录应用配置
        self.settings = QSettings("MyCompany", "MultiAIBrowser")
        
        # 本地配置恢复 (窗口大小和位置)
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        else:
            self.resize(1200, 800)
            
        state = self.settings.value("windowState")
        if state:
            self.restoreState(state)

        # 核心：设置持久化的 QWebEngineProfile，以保存登录状态 (Cookie / LocalStorage)
        self.storage_path = os.path.join(os.path.expanduser("~"), ".multiai_browser_profile")
        if not os.path.exists(self.storage_path):
            os.makedirs(self.storage_path)

        # 使用一个自定义命名的 Profile
        self.profile = QWebEngineProfile("MultiAIProfile", self)
        self.profile.setPersistentStoragePath(self.storage_path)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.AllowPersistentCookies)
        
        # 伪装 User-Agent，防止被轻易识别为程序
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        self.profile.setHttpUserAgent(user_agent)

        self.init_ui()

    def init_ui(self):
        # 主布局
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        
        # 顶部分隔器，用于自定义按键栏与下方主体的高度比例
        self.top_splitter = QSplitter(Qt.Vertical)
        main_layout.addWidget(self.top_splitter)

        # 加载自定义按键
        self.buttons_file = os.path.join(os.path.expanduser("~"), ".multiai_buttons.json")
        self.custom_buttons = self.load_buttons()

        # 便捷按键栏
        self.buttons_scroll = QScrollArea()
        self.buttons_scroll.setWidgetResizable(True)
        self.buttons_scroll.setFrameShape(QScrollArea.NoFrame)
        self.buttons_container = QWidget()
        self.buttons_layout = FlowLayout(self.buttons_container, margin=2, hSpacing=5, vSpacing=5)
        self.buttons_container.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.buttons_scroll.setWidget(self.buttons_container)
        self.buttons_scroll.setMinimumHeight(35)
        self.top_splitter.addWidget(self.buttons_scroll)
        self.render_custom_buttons()

        # 下半部分（搜索栏+分屏容器）
        self.bottom_container = QWidget()
        bottom_layout = QVBoxLayout(self.bottom_container)
        bottom_layout.setContentsMargins(0, 0, 0, 0)

        # 头部工具栏（一键发送框）
        toolbar_layout = QHBoxLayout()
        toolbar_layout.setContentsMargins(5, 5, 5, 0)
        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("在此处输入问题，一键发送给所有 AI...")
        self.send_btn = QPushButton("一键发送")
        self.send_btn.clicked.connect(self.send_to_all)
        
        self.paste_send_btn = QPushButton("一键粘贴并发送")
        self.paste_send_btn.clicked.connect(self.paste_and_send)
        
        # 加载浏览器状态（分屏数、页签URL、活动页签）
        self.state_file = os.path.join(os.path.expanduser("~"), ".multiai_state.json")
        self.browser_state = self.load_browser_state()

        self.pane_count_combo = QComboBox()
        self.pane_count_combo.addItems([f"分屏: {i}" for i in range(1, 6)])
        
        saved_pane_count = self.browser_state.get("pane_count", 1)
        if saved_pane_count < 1 or saved_pane_count > 5:
            saved_pane_count = 1
        self.pane_count = saved_pane_count
        self.pane_count_combo.setCurrentIndex(self.pane_count - 1)
        
        self.pane_count_combo.currentIndexChanged.connect(self.on_pane_count_changed)

        # 缩调比例调节控件
        zoom_label = QLabel(" 网页缩放:")
        self.zoom_spinbox = QDoubleSpinBox()
        self.zoom_spinbox.setRange(0.5, 3.0)
        self.zoom_spinbox.setSingleStep(0.05)
        
        # 读取上次的缩放或默认为 1.05
        saved_zoom = self.settings.value("zoomFactor", 1.05, type=float)
        self.zoom_spinbox.setValue(saved_zoom)
        self.zoom_spinbox.valueChanged.connect(self.change_zoom_factor)

        toolbar_layout.addWidget(self.input_box, stretch=1)
        toolbar_layout.addWidget(self.send_btn)
        toolbar_layout.addWidget(self.paste_send_btn)
        toolbar_layout.addWidget(zoom_label)
        toolbar_layout.addWidget(self.zoom_spinbox)
        toolbar_layout.addWidget(self.pane_count_combo)
        
        bottom_layout.addLayout(toolbar_layout)

        # 浏览器容器
        self.views = []  # 保存所有的 QWebEngineView 实例
        
        # 多分屏模式的 Splitter (主容器)
        self.main_splitter = QSplitter(Qt.Horizontal)
        
        self.tab_groups = []
        self.pane_containers = []
        for i in range(5):
            pane_container = QWidget()
            pane_layout = QVBoxLayout(pane_container)
            pane_layout.setContentsMargins(0, 0, 0, 0)
            pane_layout.setSpacing(0)
            
            tabs = QTabWidget()
            tabs.setTabsClosable(False)
            tabs.tabBar().setMovable(True)
            tabs.tabBar().setContextMenuPolicy(Qt.CustomContextMenu)
            # 兼容带有默认参数的闭包
            tabs.tabBar().customContextMenuRequested.connect(lambda pos, idx=i: self.show_tab_menu(pos, idx))
            tabs.tabBar().tabMoved.connect(lambda from_idx, to_idx, idx=i: self.on_tab_moved(from_idx, to_idx, idx))
            tabs.currentChanged.connect(lambda tab_idx, pane_idx=i: self.on_tab_changed(tab_idx, pane_idx))
            self.tab_groups.append(tabs)
            pane_layout.addWidget(tabs)
            
            bottom_bar = QWidget()
            bottom_bar_layout = QHBoxLayout(bottom_bar)
            bottom_bar_layout.setContentsMargins(2, 2, 2, 2)
            
            paste_send_btn = QPushButton("粘贴并发送")
            paste_send_btn.clicked.connect(lambda checked, idx=i: self.paste_and_send_to_pane(idx))
            bottom_bar_layout.addWidget(paste_send_btn)
            
            pane_layout.addWidget(bottom_bar)
            
            self.pane_containers.append(pane_container)
            self.main_splitter.addWidget(pane_container)
            
            if i >= self.pane_count:
                pane_container.hide()

        # 站点配置加载
        self.sites_file = os.path.join(os.path.expanduser("~"), ".multiai_sites.json")
        self.ai_sites = self.load_sites()

        # 初始化 WebEngineView
        self.render_all_tabs()
        
        # 恢复 active_tabs
        saved_active_tabs = self.browser_state.get("active_tabs", [])
        for i, idx in enumerate(saved_active_tabs):
            if i < 5 and 0 <= idx < self.tab_groups[i].count():
                self.tab_groups[i].setCurrentIndex(idx)

        # 将 Splitter 加到下部容器
        bottom_layout.addWidget(self.main_splitter)
        
        saved_main_splitter = self.settings.value("mainSplitterState")
        if saved_main_splitter:
            self.main_splitter.restoreState(saved_main_splitter)
        else:
            sizes = [self.width() // self.pane_count] * self.pane_count + [0] * (5 - self.pane_count)
            self.main_splitter.setSizes(sizes)
        
        self.top_splitter.addWidget(self.bottom_container)
        
        # 使用一个新的设置键来强制重置一次用户的默认高度分配
        saved_top_state = self.settings.value("topSplitterState_V2")
        if saved_top_state:
            self.top_splitter.restoreState(saved_top_state)
        else:
            self.top_splitter.setSizes([38, 800])

    def load_browser_state(self):
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return {}
        
    def save_browser_state(self):
        state = {
            "pane_count": getattr(self, "pane_count", 1),
            "active_tabs": [self.tab_groups[i].currentIndex() for i in range(5)] if hasattr(self, "tab_groups") else [0]*5,
            "urls": []
        }
        
        if hasattr(self, "tab_groups"):
            for i in range(5):
                pane_urls = []
                for j in range(self.tab_groups[i].count()):
                    view = self.tab_groups[i].widget(j)
                    # Use the current view URL if available
                    current_view_url = view.url().toString() if view and not view.url().isEmpty() else ""
                    
                    if current_view_url:
                        pane_urls.append(current_view_url)
                    else:
                        prev_url = self.get_saved_url(i, j, "")
                        pane_urls.append(prev_url)
                        
                state["urls"].append(pane_urls)
                
        try:
            with open(self.state_file, 'w', encoding='utf-8') as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
            
    def get_saved_url(self, pane_idx, tab_idx, default_url):
        if hasattr(self, "browser_state") and "urls" in self.browser_state:
            urls = self.browser_state["urls"]
            if pane_idx < len(urls) and tab_idx < len(urls[pane_idx]):
                saved = urls[pane_idx][tab_idx]
                if saved:
                    return saved
        return default_url

    def load_sites(self):
        if os.path.exists(self.sites_file):
            try:
                with open(self.sites_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return json.loads(json.dumps(DEFAULT_AI_SITES))

    def save_sites(self):
        with open(self.sites_file, 'w', encoding='utf-8') as f:
            json.dump(self.ai_sites, f, ensure_ascii=False, indent=2)

    def render_all_tabs(self):
        # 清理旧的
        for item in self.views:
            item["view"].setParent(None)
            item["view"].deleteLater()
        self.views.clear()
        for group in self.tab_groups:
            group.clear()
        
        # 只创建可见分屏的标签
        for site in self.ai_sites:
            self.create_tabs_for_site(site)
            
    def on_tab_changed(self, tab_idx, pane_idx):
        """切换标签时，如果该标签未加载则加载"""
        if tab_idx < 0 or pane_idx >= self.pane_count:
            return
        view = self.tab_groups[pane_idx].widget(tab_idx)
        if view and view.url().isEmpty():
            for item in self.views:
                if item["view"] == view:
                    url_to_load = self.get_saved_url(pane_idx, tab_idx, item["site"]["url"])
                    view.load(QUrl(url_to_load))
                    break
            
    def create_tabs_for_site(self, site):
        tab_idx = self.tab_groups[0].count()
        for i in range(5):
            view = QWebEngineView()
            # 绑定指定的 Profile
            page = QWebEnginePage(self.profile, view)
            view.setPage(page)
            
            # 只加载当前可见分屏的第一个标签
            if i < getattr(self, "pane_count", 1) and tab_idx == 0:
                url_to_load = self.get_saved_url(i, tab_idx, site["url"])
                view.load(QUrl(url_to_load))
            
            self.views.append({"site": site, "view": view, "pane_idx": i})
            self.tab_groups[i].addTab(view, site["name"])
            
            # 为新页面应用当前的缩放
            view.setZoomFactor(self.zoom_spinbox.value())
        
    def change_zoom_factor(self, value):
        for item in self.views:
            item["view"].setZoomFactor(value)

    def closeEvent(self, event):
        # 窗口关闭时保存状态
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("windowState", self.saveState())
        self.settings.setValue("zoomFactor", self.zoom_spinbox.value())
        self.settings.setValue("topSplitterState_V2", self.top_splitter.saveState())
        self.settings.setValue("mainSplitterState", self.main_splitter.saveState())
        
        # 保存分屏和页面URL等详细数据
        self.save_browser_state()
        
        # 同时确保站点的变化被持久化
        self.save_sites()
        # 清理 WebEngine 相关的对象以避免 Release of profile requested but WebEnginePage still not deleted
        for item in self.views:
            if item.get("view"):
                page = item["view"].page()
                if page:
                    page.deleteLater()
                item["view"].setPage(None)
                
        super().closeEvent(event)

    def get_view_item(self, view):
        for i, item in enumerate(self.views):
            if item["view"] == view:
                return i, item
        return -1, None

    def show_tab_menu(self, pos, pane_idx=0):
        tab_widget = self.tab_groups[pane_idx]
        index = tab_widget.tabBar().tabAt(pos)
        
        menu = QMenu()
        add_action = QAction("➕ 收藏当前页为新标签", self)
        replace_action = QAction("🔄 将当前网页替换为此标签主页", self)
        rename_action = QAction("✏️ 重命名此标签", self)
        delete_action = QAction("❌ 删除此标签", self)
        
        menu.addSeparator()
        reset_action = QAction("⚠️ 恢复默认标签列表", self)
        
        menu.addAction(add_action)
        
        if index >= 0:
            menu.addAction(replace_action)
            menu.addAction(rename_action)
            menu.addAction(delete_action)
            
        menu.addSeparator()
        menu.addAction(reset_action)
        
        action = menu.exec_(tab_widget.tabBar().mapToGlobal(pos))
        
        if action == add_action:
            current_view = tab_widget.currentWidget()
            if current_view:
                url = current_view.url().toString()
                title = current_view.title() or "新标签"
                name, ok = QInputDialog.getText(self, '添加新标签', '请输入标签名称:', text=title)
                if ok and name:
                    new_site = {"name": name, "url": url}
                    self.ai_sites.append(new_site)
                    self.save_sites()
                    self.create_tabs_for_site(new_site)
                    
        elif action == replace_action and index >= 0:
            current_view = tab_widget.widget(index)
            url = current_view.url().toString()
            reply = QMessageBox.question(self, '替换', f'确定要把当前停留页面 ({url}) 作为该标签的默认主页吗？', QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.Yes:
                self.ai_sites[index]["url"] = url
                self.save_sites()
                
        elif action == rename_action and index >= 0:
            old_name = self.ai_sites[index]['name']
            new_name, ok = QInputDialog.getText(self, '重命名标签', '新名称:', text=old_name)
            if ok and new_name:
                self.ai_sites[index]['name'] = new_name
                self.save_sites()
                for i in range(5):
                    self.tab_groups[i].setTabText(index, new_name)
                
        elif action == delete_action and index >= 0:
            reply = QMessageBox.question(self, '删除', '确定要删除此标签吗？', QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.Yes:
                self.ai_sites.pop(index)
                self.save_sites()
                
                if hasattr(self, "browser_state") and "urls" in self.browser_state:
                    for i in range(len(self.browser_state["urls"])):
                        if index < len(self.browser_state["urls"][i]):
                            self.browser_state["urls"][i].pop(index)
                
                to_remove_views = []
                for i in range(5):
                    view = self.tab_groups[i].widget(index)
                    self.tab_groups[i].removeTab(index)
                    to_remove_views.append(view)
                    
                self.views = [it for it in self.views if it["view"] not in to_remove_views]
                
                for v in to_remove_views:
                    page = v.page()
                    if page:
                        page.deleteLater()
                    v.setPage(None)
                    v.setParent(None)
                    v.deleteLater()

        elif action == reset_action:
            reply = QMessageBox.question(self, '恢复默认', '这会清除所有自定义标签，恢复到初始的状态，确定吗？', QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.Yes:
                self.ai_sites = json.loads(json.dumps(DEFAULT_AI_SITES))
                self.save_sites()
                if hasattr(self, "browser_state"):
                    self.browser_state["urls"] = [] # Clear saved URLs to force loading defaults
                self.render_all_tabs()

    def load_buttons(self):
        if os.path.exists(self.buttons_file):
            try:
                with open(self.buttons_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return json.loads(json.dumps(DEFAULT_BUTTONS))

    def save_buttons(self):
        with open(self.buttons_file, 'w', encoding='utf-8') as f:
            json.dump(self.custom_buttons, f, ensure_ascii=False, indent=2)

    def render_custom_buttons(self):
        while self.buttons_layout.count():
            item = self.buttons_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
                
        for i, btn_data in enumerate(self.custom_buttons):
            btn = QPushButton(btn_data["name"])
            btn.setContextMenuPolicy(Qt.CustomContextMenu)
            # 兼容带有默认参数的闭包
            btn.clicked.connect(lambda checked, idx=i: self.on_custom_button_clicked(idx))
            btn.customContextMenuRequested.connect(lambda pos, idx=i, b=btn: self.on_custom_button_right_clicked(pos, idx, b))
            self.buttons_layout.addWidget(btn)

    def on_custom_button_clicked(self, idx):
        btn_data = self.custom_buttons[idx]
        text = btn_data.get("text", "")
        if not text:
            return
            
        print(f"快捷键被点击: {btn_data['name']} - {text}")
        
        active_views = []
        for i in range(self.pane_count):
            view = self.tab_groups[i].currentWidget()
            if view:
                active_views.append(view)
                
        for view in active_views:
            view_idx, view_item = self.get_view_item(view)
            if view_item:
                self.inject_text_to_view(text, view_item["view"], view_item["site"]["name"])

    def on_custom_button_right_clicked(self, pos, idx, btn):
        menu = QMenu()
        edit_action = QAction("✏️ 编辑按键", self)
        menu.addAction(edit_action)
        
        action = menu.exec_(btn.mapToGlobal(pos))
        if action == edit_action:
            btn_data = self.custom_buttons[idx]
            dlg = ButtonEditDialog(btn_data["name"], btn_data.get("text", ""), self)
            if dlg.exec_() == QDialog.Accepted:
                new_name, new_text = dlg.get_data()
                self.custom_buttons[idx]["name"] = new_name
                self.custom_buttons[idx]["text"] = new_text
                self.save_buttons()
                self.render_custom_buttons()

    def on_tab_moved(self, from_idx, to_idx, source_pane_idx):
        """当标签被拖动移动时，同步所有分屏的标签顺序"""
        # 更新 ai_sites 顺序
        site = self.ai_sites.pop(from_idx)
        self.ai_sites.insert(to_idx, site)
        self.save_sites()
        
        # 同步所有其他分屏的标签顺序
        for i in range(5):
            if i == source_pane_idx:
                continue
            tab_widget = self.tab_groups[i]
            # 获取对应的 view
            view = tab_widget.widget(from_idx)
            if view:
                tab_widget.removeTab(from_idx)
                tab_widget.insertTab(to_idx, view, self.ai_sites[to_idx]["name"])

    def on_pane_count_changed(self, index):
        new_count = index + 1
        self.pane_count = new_count
        
        for i in range(5):
            if i < new_count:
                self.pane_containers[i].show()
                for j in range(self.tab_groups[i].count()):
                    view = self.tab_groups[i].widget(j)
                    if view.url().isEmpty():
                        url_to_load = self.get_saved_url(i, j, self.ai_sites[j]["url"])
                        view.load(QUrl(url_to_load))
            else:
                self.pane_containers[i].hide()
        
        # 平均分配比例
        sizes = [self.width() // new_count] * new_count + [0] * (5 - new_count)
        self.main_splitter.setSizes(sizes)

    def paste_and_send(self):
        """一键粘贴剪切板内容并发送"""
        clipboard = QApplication.clipboard()
        text = clipboard.text()
        if text:
            self.input_box.setText(text)
            self.send_to_all()

    def paste_and_send_to_pane(self, pane_idx):
        """将剪切板内容粘贴到指定分屏并发送"""
        clipboard = QApplication.clipboard()
        text = clipboard.text()
        if text:
            view = self.tab_groups[pane_idx].currentWidget()
            if view:
                view_idx, view_item = self.get_view_item(view)
                if view_item:
                    self.inject_text_to_view(text, view_item["view"], view_item["site"]["name"])

    def inject_text_to_view(self, text, view, site_name):
        js_template = """
        (function() {{
            let text = `{text}`;
            let inputEl = {input_selector};
            if (!inputEl) {{ return "未找到输入框"; }}
            
            inputEl.focus();
            if (inputEl.contentEditable === "true") {{
                try {{
                    if (!document.execCommand('insertText', false, text)) {{
                        inputEl.innerText = text;
                    }}
                }} catch (e) {{
                    inputEl.innerText = text;
                }}
            }} else {{
                let nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value");
                if (nativeInputValueSetter) {{
                    nativeInputValueSetter.set.call(inputEl, text);
                }} else {{
                    inputEl.value = text;
                }}
            }}
            
            // 触发输入事件，让框架（React/Vue/Slate.js）识别到变化
            let inputEvent = new InputEvent('input', {{
                bubbles: true,
                cancelable: true,
                inputType: 'insertText',
                data: text
            }});
            inputEl.dispatchEvent(inputEvent);
            
            // 补充触发 Composition 相关的事件 (对于 Slate.js 特别有效)
            inputEl.dispatchEvent(new CompositionEvent('compositionend', {{ bubbles: true, data: text }}));
            
            // 重要：补上 change 并通过 blur/focus 强制触发状态同步
            inputEl.dispatchEvent(new Event('change', {{ bubbles: true }}));
            inputEl.dispatchEvent(new KeyboardEvent('keyup', {{ bubbles: true, key: ' ' }}));
            
            // 某些框架检测 blur 后才会提交当前 buffer，所以尝试微小的焦点转换
            inputEl.blur();
            inputEl.focus();

            setTimeout(() => {{
                let sendBtn = {btn_selector};
                if (sendBtn && !sendBtn.disabled) {{
                    sendBtn.click();
                }} else {{
                    // 如果按钮检测不到启用，尝试通过 Enter 提交（对很多 AI 站通用）
                    let enterEvent = new KeyboardEvent('keydown', {{
                        bubbles: true, cancelable: true, keyCode: 13, which: 13, key: 'Enter'
                    }});
                    inputEl.dispatchEvent(enterEvent);
                }}
            }}, 400);
            return "发送成功";
        }})();
        """

        input_sel = "null"
        btn_sel = "null"
        
        if "豆包" in site_name or "doubao" in site_name.lower():
            input_sel = 'document.querySelector("#chat-input") || document.querySelector("textarea")'
            btn_sel = 'document.querySelector("#send-button") || document.querySelector("button[type=\'primary\']") || document.querySelector(".send-button")'
        elif "通义" in site_name or "qianwen" in site_name.lower():
            input_sel = 'document.querySelector("div[data-slate-editor=\'true\'][role=\'textbox\']") || document.querySelector("div[role=\'textbox\']") || document.querySelector("textarea")'
            btn_sel = 'document.querySelector("button[aria-label=\'发送消息\']") || document.querySelector("div[class*=\'sendBtn\']") || document.querySelector(".apply-primary-btn") || document.querySelector("button[aria-label=\'发送\']") || document.querySelector("button[type=\'submit\']")'
        elif "kimi" in site_name.lower():
            input_sel = 'document.querySelector("div[contenteditable=\'true\']")'
            btn_sel = 'document.querySelector("#send-button") || document.querySelector("div[class*=\'MuiIconButton-root\']") || document.querySelector("button[aria-label=\'Send\']")'
        elif "gemini" in site_name.lower():
            input_sel = 'document.querySelector("div.ql-editor[contenteditable=\'true\']")'
            btn_sel = 'document.querySelector("button.send-button") || document.querySelector("button[aria-label*=\'Send\']") || document.querySelector("button[aria-label*=\'发送\']")'
        else:
            input_sel = 'document.querySelector("div[contenteditable=\'true\']") || document.querySelector("textarea") || document.querySelector("input[type=\'text\']")'
            btn_sel = 'document.querySelector("button[aria-label*=\'Send\']") || document.querySelector("button[aria-label*=\'发送\']") || document.querySelector("button[type=\'submit\']")'

        final_js = js_template.format(
            text=text.replace('`', '\\`'),
            input_selector=input_sel,
            btn_selector=btn_sel
        )
        view.page().runJavaScript(final_js, lambda res, name=site_name: print(f"[{name}] 注入结果: {res}"))

    def send_to_all(self):
        """一键打包发送文本到所有浏览器输入框"""
        text = self.input_box.text().strip()
        if not text:
            return
            
        print(f"准备发送文字: {text}")
        active_views = []
        for i in range(self.pane_count):
            view = self.tab_groups[i].currentWidget()
            if view:
                active_views.append(view)
                
        for view in active_views:
            view_idx, view_item = self.get_view_item(view)
            if view_item:
                self.inject_text_to_view(text, view_item["view"], view_item["site"]["name"])

if __name__ == "__main__":
    # 支持高分屏 (必须在创建 QApplication 实例前调用)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    # 也尝试利用环境变量来强制缩放适应 Windows
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"
    
    # (已移除所有代理和直连白名单配置)

    
    app = QApplication(sys.argv)
    
    # 调整软件整体基础字号
    font = app.font()
    font.setPointSize(9) # 从 10 改为 9
    app.setFont(font)
    
    window = MultiAIBrowser()
    window.show()
    sys.exit(app.exec_())
