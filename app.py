from __future__ import annotations

import socket
import sys

try:
    import psutil
except Exception:
    psutil = None

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.services import ComboService, SubscriptionService
from core.http_service import ComboHttpService
from core.storage import JsonStore


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Clash Subscription Manager (MVP)")
        self.resize(1100, 700)

        self.store = JsonStore()
        self.sub_service = SubscriptionService(self.store)
        self.combo_service = ComboService(self.store)
        self.http_service: ComboHttpService | None = None
        self.current_edit_sub_id: str | None = None
        self.current_edit_combo_id: str | None = None

        root = QWidget(self)
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_subscription_tab(), "单条订阅")
        self.tabs.addTab(self._build_combo_tab(), "组合订阅")
        self.tabs.addTab(self._build_config_tab(), "网络设置")
        layout.addWidget(self.tabs)

        self.refresh_all()

    def _build_subscription_tab(self) -> QWidget:
        w = QWidget()
        grid = QGridLayout(w)

        list_box = QGroupBox("订阅列表")
        list_layout = QVBoxLayout(list_box)
        self.sub_list = QListWidget()
        self.sub_list.itemSelectionChanged.connect(self.on_sub_selected)
        list_layout.addWidget(self.sub_list)

        action_row = QHBoxLayout()
        self.sub_new_btn = QPushButton("新建")
        self.sub_new_btn.clicked.connect(self.new_subscription_form)
        self.sub_delete_btn = QPushButton("删除")
        self.sub_delete_btn.clicked.connect(self.delete_selected_subscription)
        self.sub_fetch_btn = QPushButton("刷新当前")
        self.sub_fetch_btn.clicked.connect(self.fetch_selected_subscription)
        self.sub_fetch_all_btn = QPushButton("刷新全部")
        self.sub_fetch_all_btn.clicked.connect(self.fetch_all_subscriptions)
        action_row.addWidget(self.sub_new_btn)
        action_row.addWidget(self.sub_delete_btn)
        action_row.addWidget(self.sub_fetch_btn)
        action_row.addWidget(self.sub_fetch_all_btn)
        list_layout.addLayout(action_row)

        edit_box = QGroupBox("订阅编辑")
        edit_layout = QVBoxLayout(edit_box)
        form = QFormLayout()
        self.sub_name = QLineEdit()
        self.sub_url = QLineEdit()
        self.sub_prefix = QLineEdit()
        self.sub_prefix.setPlaceholderText("例如: HK- 或 [A] ")
        self.sub_use_proxy = QCheckBox("拉取时使用代理")
        self.sub_use_proxy.setChecked(True)
        self.sub_enabled = QCheckBox("启用")
        self.sub_enabled.setChecked(True)
        form.addRow("名称", self.sub_name)
        form.addRow("URL", self.sub_url)
        form.addRow("节点名前缀", self.sub_prefix)
        form.addRow("拉取代理", self.sub_use_proxy)
        form.addRow("状态", self.sub_enabled)
        edit_layout.addLayout(form)

        edit_btn_row = QHBoxLayout()
        self.sub_save_btn = QPushButton("保存")
        self.sub_save_btn.clicked.connect(self.save_subscription)
        edit_btn_row.addWidget(self.sub_save_btn)
        edit_layout.addLayout(edit_btn_row)

        self.sub_detail = QLabel("请选择或新建订阅")
        self.sub_preview = QPlainTextEdit()
        self.sub_preview.setReadOnly(True)
        edit_layout.addWidget(self.sub_detail)
        edit_layout.addWidget(self.sub_preview)

        grid.addWidget(list_box, 0, 0)
        grid.addWidget(edit_box, 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 2)
        return w

    def _build_combo_tab(self) -> QWidget:
        w = QWidget()
        grid = QGridLayout(w)

        combo_list_box = QGroupBox("组合列表")
        combo_list_layout = QVBoxLayout(combo_list_box)
        self.combo_list = QListWidget()
        self.combo_list.itemSelectionChanged.connect(self.on_combo_selected)
        combo_list_layout.addWidget(self.combo_list)

        combo_list_actions = QHBoxLayout()
        self.combo_new_btn = QPushButton("新建")
        self.combo_new_btn.clicked.connect(self.new_combo_form)
        self.combo_delete_btn = QPushButton("删除")
        self.combo_delete_btn.clicked.connect(self.delete_combo)
        combo_list_actions.addWidget(self.combo_new_btn)
        combo_list_actions.addWidget(self.combo_delete_btn)
        combo_list_layout.addLayout(combo_list_actions)

        combo_edit_box = QGroupBox("组合编辑")
        combo_edit_layout = QVBoxLayout(combo_edit_box)
        combo_form = QFormLayout()
        self.combo_name = QLineEdit()
        self.combo_dedup = QCheckBox("去重")
        self.combo_dedup.setChecked(True)
        combo_form.addRow("组合名称", self.combo_name)
        combo_form.addRow("去重选项", self.combo_dedup)
        combo_edit_layout.addLayout(combo_form)

        combo_edit_layout.addWidget(QLabel("选择包含的单条订阅（可多选）"))
        self.combo_sub_select = QListWidget()
        self.combo_sub_select.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        combo_edit_layout.addWidget(self.combo_sub_select)

        combo_btn_row = QHBoxLayout()
        self.combo_save_btn = QPushButton("保存")
        self.combo_save_btn.clicked.connect(self.save_combo)
        self.combo_preview_btn = QPushButton("合并预览")
        self.combo_preview_btn.clicked.connect(self.preview_combo)
        self.combo_export_btn = QPushButton("导出 YAML")
        self.combo_export_btn.clicked.connect(self.export_combo)
        combo_btn_row.addWidget(self.combo_save_btn)
        combo_btn_row.addWidget(self.combo_preview_btn)
        combo_btn_row.addWidget(self.combo_export_btn)
        combo_edit_layout.addLayout(combo_btn_row)

        self.combo_preview = QPlainTextEdit()
        self.combo_preview.setReadOnly(True)
        combo_edit_layout.addWidget(self.combo_preview)

        grid.addWidget(combo_list_box, 0, 0)
        grid.addWidget(combo_edit_box, 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 2)
        return w

    def _build_config_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        form = QFormLayout()

        self.proxy_mode = QComboBox()
        self.proxy_mode.addItems(["direct", "http", "socks5"])
        self.proxy_url = QLineEdit()
        self.proxy_url.setPlaceholderText("例如: http://127.0.0.1:7890")
        self.timeout = QLineEdit()
        self.timeout.setPlaceholderText("15")

        form.addRow("拉取方式", self.proxy_mode)
        form.addRow("代理地址", self.proxy_url)
        form.addRow("超时(秒)", self.timeout)

        save_btn = QPushButton("保存设置")
        save_btn.clicked.connect(self.save_config)

        v.addLayout(form)
        v.addWidget(save_btn)
        http_box = QGroupBox("HTTP 组合订阅服务")
        http_layout = QVBoxLayout(http_box)
        http_form = QFormLayout()
        self.http_allow_lan = QCheckBox("允许局域网访问")
        self.http_allow_lan.setChecked(False)
        self.http_allow_lan.toggled.connect(self.on_http_allow_lan_changed)
        self.http_host = QLineEdit()
        self.http_host.setPlaceholderText("127.0.0.1 或 0.0.0.0")
        self.http_port = QLineEdit()
        self.http_port.setPlaceholderText("8765")
        self.http_ip_select = QComboBox()
        self.http_ip_select.currentIndexChanged.connect(self.refresh_http_urls)
        self.http_scan_ip_btn = QPushButton("扫描本机IP")
        self.http_scan_ip_btn.clicked.connect(self.refresh_http_ip_candidates)
        ip_row = QHBoxLayout()
        ip_row.addWidget(self.http_ip_select)
        ip_row.addWidget(self.http_scan_ip_btn)
        http_form.addRow("访问范围", self.http_allow_lan)
        http_form.addRow("监听地址", self.http_host)
        http_form.addRow("监听端口", self.http_port)
        http_form.addRow("分享IP", ip_row)
        http_layout.addLayout(http_form)

        row = QHBoxLayout()
        self.http_start_btn = QPushButton("启动服务")
        self.http_start_btn.clicked.connect(self.start_http_service)
        self.http_stop_btn = QPushButton("停止服务")
        self.http_stop_btn.clicked.connect(self.stop_http_service)
        self.http_refresh_btn = QPushButton("刷新URL列表")
        self.http_refresh_btn.clicked.connect(self.refresh_http_urls)
        row.addWidget(self.http_start_btn)
        row.addWidget(self.http_stop_btn)
        row.addWidget(self.http_refresh_btn)
        http_layout.addLayout(row)

        self.http_status = QLabel("状态: stopped")
        http_layout.addWidget(self.http_status)
        self.http_urls = QPlainTextEdit()
        self.http_urls.setReadOnly(True)
        http_layout.addWidget(self.http_urls)
        v.addWidget(http_box)
        v.addStretch(1)
        return w

    def refresh_all(self) -> None:
        self.refresh_sub_list()
        self.refresh_combo_list()
        self.refresh_combo_sub_candidates()
        self.load_config()
        self.refresh_http_urls()
        self.new_subscription_form()
        self.new_combo_form()

    def refresh_sub_list(self) -> None:
        self.sub_list.clear()
        valid_ids: set[str] = set()
        for sub in self.sub_service.list():
            p = "proxy" if sub.use_proxy else "direct"
            text = f"{sub.name} [{'on' if sub.enabled else 'off'}|{p}|{sub.last_status}]"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, sub.id)
            self.sub_list.addItem(item)
            valid_ids.add(sub.id)
        if self.current_edit_sub_id and self.current_edit_sub_id not in valid_ids:
            self.current_edit_sub_id = None

    def refresh_combo_list(self) -> None:
        self.combo_list.clear()
        valid_ids: set[str] = set()
        for combo in self.combo_service.list():
            text = f"{combo.name} ({len(combo.sub_ids)}条订阅)"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, combo.id)
            self.combo_list.addItem(item)
            valid_ids.add(combo.id)
        if self.current_edit_combo_id and self.current_edit_combo_id not in valid_ids:
            self.current_edit_combo_id = None
        self.refresh_http_urls()

    def refresh_combo_sub_candidates(self) -> None:
        selected_ids = self._selected_combo_sub_ids()
        self.combo_sub_select.clear()
        for sub in self.sub_service.list():
            text = f"{sub.name}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, sub.id)
            self.combo_sub_select.addItem(item)
            if sub.id in selected_ids:
                item.setSelected(True)

    def _selected_sub_id(self) -> str | None:
        return self.current_edit_sub_id

    def _selected_combo_id(self) -> str | None:
        return self.current_edit_combo_id

    def _selected_combo_sub_ids(self) -> list[str]:
        ids: list[str] = []
        for item in self.combo_sub_select.selectedItems():
            sub_id = item.data(Qt.ItemDataRole.UserRole)
            if sub_id:
                ids.append(sub_id)
        return ids

    def new_subscription_form(self) -> None:
        self.current_edit_sub_id = None
        self.sub_list.clearSelection()
        self.sub_list.setCurrentRow(-1)
        self.sub_name.clear()
        self.sub_url.clear()
        self.sub_prefix.clear()
        self.sub_use_proxy.setChecked(True)
        self.sub_enabled.setChecked(True)
        self.sub_detail.setText("新建订阅")
        self.sub_preview.clear()

    def save_subscription(self) -> None:
        name = self.sub_name.text().strip()
        url = self.sub_url.text().strip()
        prefix = self.sub_prefix.text()
        use_proxy = self.sub_use_proxy.isChecked()
        enabled = self.sub_enabled.isChecked()

        if not name or not url:
            QMessageBox.warning(self, "提示", "请填写名称和 URL")
            return

        sub_id = self._selected_sub_id()
        if sub_id:
            ok = self.sub_service.update(
                sub_id=sub_id, name=name, url=url, prefix=prefix, use_proxy=use_proxy, enabled=enabled
            )
            if not ok:
                QMessageBox.warning(self, "提示", "更新失败，订阅不存在")
                return
        else:
            self.sub_service.add(name=name, url=url, prefix=prefix, use_proxy=use_proxy, enabled=enabled)

        self.refresh_sub_list()
        self.refresh_combo_sub_candidates()

    def delete_selected_subscription(self) -> None:
        sub_id = self._selected_sub_id()
        if not sub_id:
            return
        self.sub_service.delete(sub_id)
        self.refresh_sub_list()
        self.refresh_combo_sub_candidates()
        self.new_subscription_form()

    def fetch_selected_subscription(self) -> None:
        sub_id = self._selected_sub_id()
        if not sub_id:
            return
        result = self.sub_service.fetch_subscription(sub_id)
        if result.get("ok"):
            QMessageBox.information(self, "刷新完成", str(result.get("message", "完成")))
        else:
            QMessageBox.warning(self, "刷新失败", str(result.get("message", "未知错误")))
        self.refresh_sub_list()
        self.on_sub_selected()

    def fetch_all_subscriptions(self) -> None:
        ok_count = 0
        fail_count = 0
        lines: list[str] = []
        for sub in self.sub_service.list():
            if not sub.enabled:
                continue
            result = self.sub_service.fetch_subscription(sub.id)
            if result.get("ok"):
                ok_count += 1
            else:
                fail_count += 1
            lines.append(f"{sub.name}: {result.get('message', '')}")
        QMessageBox.information(
            self,
            "批量刷新结果",
            f"成功 {ok_count}，失败 {fail_count}\\n\\n" + "\\n".join(lines[:12]),
        )
        self.refresh_sub_list()
        self.on_sub_selected()

    def on_sub_selected(self) -> None:
        item = self.sub_list.currentItem()
        if not item:
            self.current_edit_sub_id = None
            return
        sub_id = item.data(Qt.ItemDataRole.UserRole)
        self.current_edit_sub_id = sub_id

        sub = self.sub_service.get(sub_id)
        if not sub:
            return

        self.sub_name.setText(sub.name)
        self.sub_url.setText(sub.url)
        self.sub_prefix.setText(sub.prefix)
        self.sub_use_proxy.setChecked(sub.use_proxy)
        self.sub_enabled.setChecked(sub.enabled)
        self.sub_detail.setText(f"ID: {sub.id}  更新时间: {sub.updated_at}")

        payload = self.sub_service.read_cache(sub_id)
        proxies = payload.get("proxies", [])
        lines = [f"缓存节点数: {len(proxies)}"]
        for p in proxies[:40]:
            lines.append(f"- {p.get('name', 'unnamed')} ({p.get('type', '-')})")
        self.sub_preview.setPlainText("\n".join(lines))

    def new_combo_form(self) -> None:
        self.current_edit_combo_id = None
        self.combo_list.clearSelection()
        self.combo_list.setCurrentRow(-1)
        self.combo_name.clear()
        self.combo_dedup.setChecked(True)
        self.combo_preview.clear()
        self.refresh_combo_sub_candidates()

    def save_combo(self) -> None:
        name = self.combo_name.text().strip()
        sub_ids = self._selected_combo_sub_ids()
        dedup = self.combo_dedup.isChecked()

        if not name:
            QMessageBox.warning(self, "提示", "请填写组合名称")
            return
        if not sub_ids:
            QMessageBox.warning(self, "提示", "请至少选择一条单条订阅")
            return

        combo_id = self._selected_combo_id()
        if combo_id:
            ok = self.combo_service.update(combo_id=combo_id, name=name, sub_ids=sub_ids, dedup=dedup)
            if not ok:
                QMessageBox.warning(self, "提示", "更新失败，组合不存在")
                return
        else:
            self.combo_service.add(name=name, sub_ids=sub_ids, dedup=dedup)

        self.refresh_combo_list()

    def on_combo_selected(self) -> None:
        item = self.combo_list.currentItem()
        if not item:
            self.current_edit_combo_id = None
            return
        combo_id = item.data(Qt.ItemDataRole.UserRole)
        self.current_edit_combo_id = combo_id
        combo = self.combo_service.get(combo_id)
        if not combo:
            return

        self.combo_name.setText(combo.name)
        self.combo_dedup.setChecked(combo.dedup)
        self.refresh_combo_sub_candidates()

        want = set(combo.sub_ids)
        for i in range(self.combo_sub_select.count()):
            item = self.combo_sub_select.item(i)
            sub_id = item.data(Qt.ItemDataRole.UserRole)
            item.setSelected(sub_id in want)

        self.combo_preview.clear()

    def _selected_combo(self):
        combo_id = self._selected_combo_id()
        if not combo_id:
            return None
        return self.combo_service.get(combo_id)

    def preview_combo(self) -> None:
        combo_id = self._selected_combo_id()
        if combo_id:
            combo = self.combo_service.get(combo_id)
            if not combo:
                return
            proxies = self.combo_service.merge_proxies(combo.sub_ids, dedup=combo.dedup)
            title = combo.name
        else:
            name = self.combo_name.text().strip() or "未命名组合"
            sub_ids = self._selected_combo_sub_ids()
            if not sub_ids:
                QMessageBox.warning(self, "提示", "请先选择单条订阅")
                return
            proxies = self.combo_service.merge_proxies(sub_ids, dedup=self.combo_dedup.isChecked())
            title = name

        lines = [f"组合: {title}", f"合并后节点数: {len(proxies)}"]
        for p in proxies[:80]:
            lines.append(f"- {p.get('name', 'unnamed')} ({p.get('type', '-')})")
        self.combo_preview.setPlainText("\n".join(lines))

    def export_combo(self) -> None:
        combo = self._selected_combo()
        if not combo:
            QMessageBox.warning(self, "提示", "请先选择一个已保存的组合")
            return
        proxies = self.combo_service.merge_proxies(combo.sub_ids, dedup=combo.dedup)
        path = self.combo_service.export_combo_yaml(combo.name, proxies)
        QMessageBox.information(self, "导出完成", f"已导出到:\n{path}")

    def delete_combo(self) -> None:
        combo = self._selected_combo()
        if not combo:
            return
        self.combo_service.delete(combo.id)
        self.refresh_combo_list()
        self.new_combo_form()

    def load_config(self) -> None:
        cfg = self.store.load_config()
        mode = cfg.get("proxy_mode", "direct")
        idx = self.proxy_mode.findText(mode)
        self.proxy_mode.setCurrentIndex(max(0, idx))
        self.proxy_url.setText(str(cfg.get("proxy_url", "")))
        self.timeout.setText(str(cfg.get("timeout", 15)))
        host = str(cfg.get("http_host", "127.0.0.1"))
        self.http_allow_lan.setChecked(host in ("0.0.0.0", "::", "[::]"))
        self.http_host.setText(host)
        self.http_port.setText(str(cfg.get("http_port", 8765)))
        self.refresh_http_ip_candidates(preferred=str(cfg.get("http_public_ip", "")))

    def save_config(self) -> None:
        timeout_text = self.timeout.text().strip() or "15"
        http_port_text = self.http_port.text().strip() or "8765"
        try:
            timeout_val = int(timeout_text)
            http_port = int(http_port_text)
        except ValueError:
            QMessageBox.warning(self, "提示", "超时和HTTP端口必须是整数")
            return
        if http_port <= 0 or http_port > 65535:
            QMessageBox.warning(self, "提示", "HTTP端口范围应为 1-65535")
            return

        cfg = {
            "proxy_mode": self.proxy_mode.currentText(),
            "proxy_url": self.proxy_url.text().strip(),
            "timeout": timeout_val,
            "http_host": ("0.0.0.0" if self.http_allow_lan.isChecked() else "127.0.0.1"),
            "http_port": http_port,
            "http_public_ip": self.http_ip_select.currentText().strip(),
        }
        self.store.save_config(cfg)
        self.http_host.setText(cfg["http_host"])
        QMessageBox.information(self, "提示", "设置已保存")

    def start_http_service(self) -> None:
        host = "0.0.0.0" if self.http_allow_lan.isChecked() else "127.0.0.1"
        self.http_host.setText(host)
        port_text = self.http_port.text().strip() or "8765"
        try:
            port = int(port_text)
        except ValueError:
            QMessageBox.warning(self, "提示", "HTTP端口必须是整数")
            return
        if port <= 0 or port > 65535:
            QMessageBox.warning(self, "提示", "HTTP端口范围应为 1-65535")
            return

        if self.http_service and self.http_service.is_running:
            self.http_service.stop()

        try:
            self.http_service = ComboHttpService(self.combo_service, host=host, port=port)
            self.http_service.start()
        except Exception as e:
            self.http_status.setText("状态: failed")
            QMessageBox.warning(self, "启动失败", str(e))
            return

        self.http_status.setText(f"状态: running @ {self.http_service.base_url}")
        self.refresh_http_urls()

    def stop_http_service(self) -> None:
        if self.http_service:
            self.http_service.stop()
        self.http_status.setText("状态: stopped")
        self.refresh_http_urls()

    def refresh_http_urls(self) -> None:
        if not hasattr(self, "http_urls"):
            return
        lines: list[str] = []
        combos = self.combo_service.list()
        if self.http_service and self.http_service.is_running:
            share_host = self.http_service.host
            if share_host == "0.0.0.0":
                share_host = self._selected_public_ip()
                lines.append(f"当前分享IP: {share_host}")
            lines.append(f"Health: http://{share_host}:{self.http_service.port}/health")
            for combo in combos:
                lines.append(f"{combo.name}: http://{share_host}:{self.http_service.port}/combo/{combo.id}.yaml")
        else:
            host = self.http_host.text().strip() or "127.0.0.1" if hasattr(self, "http_host") else "127.0.0.1"
            port = self.http_port.text().strip() or "8765" if hasattr(self, "http_port") else "8765"
            if host == "0.0.0.0":
                host = self._selected_public_ip()
                lines.append(f"当前分享IP: {host}")
            lines.append(f"服务未启动（预览地址）: http://{host}:{port}")
            for combo in combos:
                lines.append(f"{combo.name}: http://{host}:{port}/combo/{combo.id}.yaml")
        self.http_urls.setPlainText("\n".join(lines))

    def on_http_allow_lan_changed(self, checked: bool) -> None:
        self.http_host.setText("0.0.0.0" if checked else "127.0.0.1")
        self.http_ip_select.setEnabled(checked)
        self.http_scan_ip_btn.setEnabled(checked)
        if checked:
            self.refresh_http_ip_candidates()
        self.refresh_http_urls()

    def _detect_lan_ip(self) -> str:
        # UDP connect doesn't send traffic; it reveals the preferred outbound local IP.
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.connect(("8.8.8.8", 80))
                ip = sock.getsockname()[0]
                if ip and ip != "0.0.0.0":
                    return ip
            finally:
                sock.close()
        except Exception:
            pass

        try:
            ip = socket.gethostbyname(socket.gethostname())
            if ip and not ip.startswith("127."):
                return ip
        except Exception:
            pass
        return "127.0.0.1"

    def _detect_lan_ips(self) -> list[str]:
        ips: set[str] = set()
        # Prefer full interface enumeration; this captures multi-NIC hosts better.
        if psutil is not None:
            try:
                for _, addrs in psutil.net_if_addrs().items():
                    for addr in addrs:
                        family = getattr(addr, "family", None)
                        ip = getattr(addr, "address", "")
                        if family == socket.AF_INET and self._is_valid_lan_ip(ip):
                            ips.add(ip)
            except Exception:
                pass

        # Fallback heuristics for environments where psutil is unavailable.
        primary = self._detect_lan_ip()
        if self._is_valid_lan_ip(primary):
            ips.add(primary)

        try:
            host = socket.gethostname()
            for ip in socket.gethostbyname_ex(host)[2]:
                if self._is_valid_lan_ip(ip):
                    ips.add(ip)
        except Exception:
            pass

        ordered = sorted(ips, key=self._ip_sort_key)
        if not ordered:
            ordered = ["127.0.0.1"]
        return ordered

    def _is_valid_lan_ip(self, ip: str) -> bool:
        if not ip or ip == "0.0.0.0" or ip.startswith("127.") or ip.startswith("169.254."):
            return False
        parts = ip.split(".")
        if len(parts) != 4:
            return False
        for p in parts:
            if not p.isdigit():
                return False
            val = int(p)
            if val < 0 or val > 255:
                return False
        return True

    def _ip_sort_key(self, ip: str) -> tuple[int, str]:
        if ip.startswith("192.168."):
            return (0, ip)
        if ip.startswith("10."):
            return (1, ip)
        if ip.startswith("172."):
            return (2, ip)
        return (3, ip)

    def _selected_public_ip(self) -> str:
        ip = self.http_ip_select.currentText().strip() if hasattr(self, "http_ip_select") else ""
        if ip:
            return ip
        ips = self._detect_lan_ips()
        return ips[0] if ips else "127.0.0.1"

    def refresh_http_ip_candidates(self, preferred: str = "") -> None:
        if not hasattr(self, "http_ip_select"):
            return
        ips = self._detect_lan_ips()
        current = preferred or self.http_ip_select.currentText().strip()
        self.http_ip_select.blockSignals(True)
        self.http_ip_select.clear()
        self.http_ip_select.addItems(ips)
        if current:
            idx = self.http_ip_select.findText(current)
            if idx >= 0:
                self.http_ip_select.setCurrentIndex(idx)
        self.http_ip_select.blockSignals(False)
        self.http_ip_select.setEnabled(self.http_allow_lan.isChecked())
        self.http_scan_ip_btn.setEnabled(self.http_allow_lan.isChecked())
        self.refresh_http_urls()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.http_service and self.http_service.is_running:
            self.http_service.stop()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
