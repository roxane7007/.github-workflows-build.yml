import flet as ft
import json
import os
import datetime
import re

def main(page: ft.Page):
    # --- 画面全体の設定（iOS風クリーンデザイン・日本語ロケール） ---
    page.title = "マイToDoリスト"
    page.window_width = 480
    page.window_height = 760
    page.scroll = ft.ScrollMode.AUTO
    page.bgcolor = "#F2F2F7"
    page.padding = ft.Padding.only(left=20, right=20, top=24, bottom=90)

    page.locale_configuration = ft.LocaleConfiguration(
        supported_locales=[ft.Locale("ja", "JP")],
        current_locale=ft.Locale("ja", "JP")
    )

    default_categories = ["やることリスト", "買うものリスト", "行きたいところ"]
    weekdays_jp = ["月", "火", "水", "木", "金", "土", "日"]

    # リストごとのアイコンとテーマカラー
    category_styles = {
        "やることリスト": (ft.Icons.CHECK_CIRCLE_OUTLINE, "#007AFF"),
        "買うものリスト": (ft.Icons.SHOPPING_BAG_OUTLINED, "#FF9500"),
        "行きたいところ": (ft.Icons.PLACE_OUTLINED, "#34C759"),
    }
    extra_colors = ["#AF52DE", "#FF2D55", "#5856D6", "#00C7BE"]

    def get_category_style(cat_name, index=0):
        if cat_name in category_styles:
            return category_styles[cat_name]
        return (ft.Icons.LIST_ALT_ROUNDED, extra_colors[index % len(extra_colors)])

    # --- Android・Mac両対応の安全な保存先決定処理 ---
    def get_data_file_path():
        app_data_dir = os.environ.get("FLET_APP_STORAGE_DATA")
        if app_data_dir and os.path.exists(app_data_dir):
            return os.path.join(app_data_dir, "my_todo_data.json")
        home_dir = os.path.expanduser("~")
        if home_dir and home_dir != "/" and os.access(home_dir, os.W_OK):
            return os.path.join(home_dir, "my_todo_data.json")
        return "my_todo_data.json"

    data_file = get_data_file_path()

    def load_tasks():
        if os.path.exists(data_file):
            try:
                with open(data_file, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    for i, item in enumerate(loaded):
                        item.setdefault("date", "")
                        item.setdefault("note", "")
                        item.setdefault("order", i)
                    return loaded
            except Exception:
                return []
        return []

    def save_tasks():
        try:
            with open(data_file, "w", encoding="utf-8") as f:
                json.dump(tasks, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存エラー: {e}")

    tasks = load_tasks()
    completed_expanded = True

    tasks_view = ft.Column(spacing=16)
    completed_view = ft.Column(spacing=10)
    total_badge_text = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color="#FFFFFF")

    # --- 日付順ソート＆手動順序の整理ロジック ---
    def parse_date_sort_key(date_str):
        s = (date_str or "").strip()
        if not s:
            # 日程なしは後ろに配置
            return (2, 9999, 12, 31, "")
        m = re.search(r"(\d{4})[/\-](\d{1,2})[/\-](\d{1,2})", s)
        if m:
            return (0, int(m.group(1)), int(m.group(2)), int(m.group(3)), s)
        m2 = re.search(r"(\d{1,2})[/\-](\d{1,2})", s)
        if m2:
            return (0, datetime.datetime.now().year, int(m2.group(1)), int(m2.group(2)), s)
        # 手入力テキストの日程（例：「来週月曜」など）は日付ありと日付なしの中間に配置
        return (1, 9999, 12, 31, s)

    def get_sorted_category_tasks(cat):
        cat_tasks = [t for t in tasks if t["category"] == cat and not t["completed"]]
        # 日付順（昇順）を優先し、同じ日付グループ内では order 順を維持
        cat_tasks.sort(key=lambda t: (parse_date_sort_key(t.get("date", "")), t.get("order", 0)))
        for idx, t in enumerate(cat_tasks):
            t["order"] = idx
        return cat_tasks

    def move_task_in_category(cat, target_task, direction):
        # direction: -1 (上へ), +1 (下へ)
        cat_tasks = get_sorted_category_tasks(cat)
        if target_task not in cat_tasks:
            return
        idx = cat_tasks.index(target_task)
        swap_idx = idx + direction
        if swap_idx < 0 or swap_idx >= len(cat_tasks):
            return

        neighbor = cat_tasks[swap_idx]
        # 同じ日付グループ同士なら order を入れ替えて位置を交換
        if parse_date_sort_key(target_task.get("date", "")) == parse_date_sort_key(neighbor.get("date", "")):
            target_task["order"], neighbor["order"] = neighbor["order"], target_task["order"]
            save_tasks()
            update_ui()

    # --- カレンダー選択ダイアログ（日本語＆日本時間補正） ---
    active_date_field = None
    active_clear_btn = None
    jst = datetime.timezone(datetime.timedelta(hours=9))

    def handle_date_change(e):
        if e.control.value and active_date_field is not None:
            raw_dt = e.control.value
            if raw_dt.tzinfo is not None:
                dt = raw_dt.astimezone(jst)
            else:
                dt = raw_dt + datetime.timedelta(hours=9)

            w = weekdays_jp[dt.weekday()]
            active_date_field.value = f"{dt.year}/{dt.month:02d}/{dt.day:02d} ({w})"
            if active_clear_btn is not None:
                active_clear_btn.visible = True
            page.update()

    date_picker = ft.DatePicker(
        first_date=datetime.datetime(2024, 1, 1),
        last_date=datetime.datetime(2035, 12, 31),
        help_text="日付を選択",
        cancel_text="キャンセル",
        confirm_text="決定",
        field_label_text="日付を入力",
        on_change=handle_date_change,
    )
    page.overlay.append(date_picker)

    # --- タスクの追加・編集用ダイアログを開く関数 ---
    def open_task_dialog(edit_task=None):
        nonlocal active_date_field, active_clear_btn
        is_edit = edit_task is not None

        current_categories = list(default_categories)
        for t in tasks:
            if t["category"] not in current_categories:
                current_categories.append(t["category"])

        title_field = ft.TextField(
            label="タスク名",
            hint_text="例：牛乳を買う",
            value=edit_task["name"] if is_edit else "",
            bgcolor="#FFFFFF",
            border_radius=12,
            border_color="#E5E5EA",
            text_size=16,
            autofocus=True
        )

        category_dropdown = ft.Dropdown(
            label="リストの種類",
            options=[ft.dropdown.Option(key=c, text=c) for c in current_categories],
            value=edit_task["category"] if is_edit else current_categories[0],
            bgcolor="#FFFFFF",
            border_radius=12,
            border_color="#E5E5EA",
            text_size=15,
            expand=True
        )

        new_category_input = ft.TextField(
            label="新しいリスト名を作成",
            hint_text="例：仕事、旅行（空欄なら上の種類を使用）",
            bgcolor="#FFFFFF",
            border_radius=12,
            border_color="#E5E5EA",
            text_size=15,
            visible=False
        )

        def toggle_new_cat_clicked(e):
            new_category_input.visible = not new_category_input.visible
            if new_category_input.visible:
                new_category_input.focus()
            else:
                new_category_input.value = ""
            page.update()

        add_cat_btn = ft.IconButton(
            icon=ft.Icons.ADD_CIRCLE_OUTLINE,
            icon_color="#007AFF",
            icon_size=26,
            tooltip="新しいリストの種類を追加",
            on_click=toggle_new_cat_clicked
        )

        initial_date = edit_task.get("date", "") if is_edit else ""

        date_field = ft.TextField(
            label="日程（任意）",
            hint_text="カレンダーから選択",
            value=initial_date,
            bgcolor="#FFFFFF",
            border_radius=12,
            border_color="#E5E5EA",
            text_size=15,
            expand=True
        )

        def clear_date_clicked(e):
            date_field.value = ""
            clear_date_btn.visible = False
            page.update()

        clear_date_btn = ft.IconButton(
            icon=ft.Icons.CLOSE,
            icon_color="#8E8E93",
            icon_size=20,
            tooltip="日程をクリア",
            visible=bool(initial_date),
            on_click=clear_date_clicked
        )

        def open_calendar_clicked(e):
            nonlocal active_date_field, active_clear_btn
            active_date_field = date_field
            active_clear_btn = clear_date_btn
            date_picker.open = True
            page.update()

        calendar_btn = ft.IconButton(
            icon=ft.Icons.CALENDAR_MONTH,
            icon_color="#007AFF",
            icon_size=26,
            tooltip="カレンダーから選択",
            on_click=open_calendar_clicked
        )

        note_field = ft.TextField(
            label="内容・メモ（任意）",
            hint_text="詳細や場所、持ち物など",
            value=edit_task.get("note", "") if is_edit else "",
            bgcolor="#FFFFFF",
            border_radius=12,
            border_color="#E5E5EA",
            text_size=15,
            multiline=True,
            min_lines=2,
            max_lines=4
        )

        def close_dialog(e):
            dialog.open = False
            page.update()

        def save_dialog(e):
            task_name = (title_field.value or "").strip()
            if not task_name:
                title_field.error_text = "タスク名を入力してください"
                page.update()
                return

            custom_cat = (new_category_input.value or "").strip()
            if new_category_input.visible and custom_cat:
                selected_cat = custom_cat
            else:
                selected_cat = category_dropdown.value or current_categories[0]

            if is_edit:
                edit_task["name"] = task_name
                edit_task["category"] = selected_cat
                edit_task["date"] = (date_field.value or "").strip()
                edit_task["note"] = (note_field.value or "").strip()
            else:
                max_order = max([t.get("order", 0) for t in tasks], default=-1) + 1
                tasks.append({
                    "name": task_name,
                    "category": selected_cat,
                    "date": (date_field.value or "").strip(),
                    "note": (note_field.value or "").strip(),
                    "completed": False,
                    "order": max_order
                })

            save_tasks()
            dialog.open = False
            update_ui()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(
                "タスクの詳細・編集" if is_edit else "新しいタスク",
                weight=ft.FontWeight.BOLD,
                size=19,
                color="#1C1C1E"
            ),
            bgcolor="#F9F9FB",
            shape=ft.RoundedRectangleBorder(radius=18),
            content=ft.Column(
                [
                    title_field,
                    ft.Row([category_dropdown, add_cat_btn], spacing=4),
                    new_category_input,
                    ft.Row([date_field, clear_date_btn, calendar_btn], spacing=4),
                    note_field,
                ],
                tight=True,
                spacing=12,
                width=340,
            ),
            actions=[
                ft.TextButton(
                    content=ft.Text("キャンセル", color="#8E8E93", size=15),
                    on_click=close_dialog
                ),
                ft.Button(
                    content=ft.Text("保存", color="#FFFFFF", weight=ft.FontWeight.BOLD, size=15),
                    bgcolor="#007AFF",
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                    on_click=save_dialog
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )

        page.overlay[:] = [item for item in page.overlay if not isinstance(item, ft.AlertDialog)]
        page.overlay.append(dialog)
        dialog.open = True
        page.update()

    # --- UIの再描画 ---
    def update_ui():
        tasks_view.controls.clear()
        completed_view.controls.clear()

        current_categories = list(default_categories)
        for t in tasks:
            if t["category"] not in current_categories:
                current_categories.append(t["category"])

        active_total = len([t for t in tasks if not t["completed"]])
        total_badge_text.value = str(active_total)

        # 【未完了リスト】
        has_active_card = False
        for idx, cat in enumerate(current_categories):
            cat_tasks = get_sorted_category_tasks(cat)
            if len(cat_tasks) > 0:
                has_active_card = True
                icon_data, theme_color = get_category_style(cat, idx)

                header_row = ft.Row(
                    [
                        ft.Row(
                            [
                                ft.Container(
                                    content=ft.Icon(icon_data, size=18, color="#FFFFFF"),
                                    bgcolor=theme_color,
                                    padding=6,
                                    border_radius=8
                                ),
                                ft.Text(cat, weight=ft.FontWeight.BOLD, size=18, color="#1C1C1E"),
                            ],
                            spacing=10
                        ),
                        ft.Container(
                            content=ft.Text(
                                f"{len(cat_tasks)}件",
                                size=13,
                                weight=ft.FontWeight.W_600,
                                color=theme_color
                            ),
                            bgcolor="#F2F2F7",
                            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                            border_radius=12
                        )
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                )

                card_items = [header_row, ft.Container(height=2)]
                for i, task in enumerate(cat_tasks):
                    if i > 0:
                        card_items.append(ft.Divider(height=1, color="#F2F2F7"))

                    # 同じ日付グループ内で上・下に移動できるかを判定
                    my_key = parse_date_sort_key(task.get("date", ""))
                    can_up = (i > 0) and (parse_date_sort_key(cat_tasks[i - 1].get("date", "")) == my_key)
                    can_down = (i < len(cat_tasks) - 1) and (parse_date_sort_key(cat_tasks[i + 1].get("date", "")) == my_key)

                    card_items.append(create_task_row(task, theme_color, cat, can_up, can_down))

                tasks_view.controls.append(
                    ft.Container(
                        content=ft.Column(card_items, spacing=6),
                        bgcolor="#FFFFFF",
                        padding=ft.Padding.symmetric(horizontal=16, vertical=14),
                        border_radius=18,
                        border=ft.Border.all(1, "#E5E5EA"),
                        shadow=ft.BoxShadow(
                            spread_radius=0,
                            blur_radius=8,
                            color="#0D000000",
                            offset=ft.Offset(0, 2)
                        )
                    )
                )

        # タスクが1件もない場合の案内表示
        if not has_active_card and len(tasks) == 0:
            tasks_view.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=48, color="#C7C7CC"),
                            ft.Text("タスクはまだありません", size=16, weight=ft.FontWeight.W_600, color="#8E8E93"),
                            ft.Text("右下の「＋」ボタンから追加できます", size=13, color="#AEAEB2")
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=6
                    ),
                    padding=40,
                    alignment=ft.Alignment.CENTER
                )
            )

        # 【完了リスト（折りたたみ対応）】
        completed_tasks = [t for t in tasks if t["completed"]]
        if len(completed_tasks) > 0:
            def toggle_completed(e):
                nonlocal completed_expanded
                completed_expanded = not completed_expanded
                update_ui()

            completed_header = ft.Container(
                content=ft.Row(
                    [
                        ft.Row(
                            [
                                ft.Icon(ft.Icons.TASK_ALT, size=20, color="#8E8E93"),
                                ft.Text(
                                    f"完了済み ({len(completed_tasks)}件)",
                                    weight=ft.FontWeight.BOLD,
                                    size=16,
                                    color="#8E8E93"
                                )
                            ],
                            spacing=8
                        ),
                        ft.Icon(
                            ft.Icons.EXPAND_LESS if completed_expanded else ft.Icons.EXPAND_MORE,
                            color="#8E8E93"
                        )
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN
                ),
                on_click=toggle_completed,
                padding=ft.Padding.symmetric(vertical=2)
            )

            completed_items = [completed_header]
            if completed_expanded:
                completed_items.append(ft.Divider(height=8, color="#E5E5EA"))
                for i, task in enumerate(completed_tasks):
                    if i > 0:
                        completed_items.append(ft.Divider(height=1, color="#F2F2F7"))
                    completed_items.append(create_completed_row(task))

            completed_view.controls.append(
                ft.Container(
                    content=ft.Column(completed_items, spacing=6),
                    bgcolor="#FFFFFF",
                    padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                    border_radius=18,
                    border=ft.Border.all(1, "#E5E5EA"),
                    margin=ft.Margin.only(top=6)
                )
            )

        page.update()

    def delete_task(task):
        tasks.remove(task)
        save_tasks()
        update_ui()

    def create_task_row(task, accent_color="#007AFF", cat="", can_up=False, can_down=False):
        def checkbox_changed(e):
            task["completed"] = e.control.value
            save_tasks()
            update_ui()

        def delete_clicked(e):
            delete_task(task)

        def edit_clicked(e):
            open_task_dialog(task)

        def move_up_clicked(e):
            move_task_in_category(cat, task, -1)

        def move_down_clicked(e):
            move_task_in_category(cat, task, +1)

        detail_controls = [
            ft.Text(
                task["name"],
                size=16,
                weight=ft.FontWeight.W_600,
                color="#1C1C1E"
            )
        ]

        if task.get("date"):
            detail_controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.EVENT, size=13, color="#007AFF"),
                            ft.Text(
                                task["date"],
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color="#007AFF"
                            )
                        ],
                        spacing=4,
                        tight=True
                    ),
                    bgcolor="#EEF6FF",
                    padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                    border_radius=6,
                    margin=ft.Margin.only(top=2)
                )
            )

        if task.get("note"):
            detail_controls.append(
                ft.Text(
                    task["note"],
                    size=13,
                    color="#636366",
                    max_lines=2,
                    overflow=ft.TextOverflow.ELLIPSIS
                )
            )

        # 順番入れ替え用の上下ボタン（移動可能な時だけ有効化）
        reorder_controls = ft.Column(
            [
                ft.Container(
                    content=ft.Icon(
                        ft.Icons.KEYBOARD_ARROW_UP,
                        size=19,
                        color="#8E8E93" if can_up else "#E5E5EA"
                    ),
                    on_click=move_up_clicked if can_up else None,
                    padding=ft.Padding.symmetric(horizontal=2, vertical=0),
                    border_radius=4,
                    tooltip="上へ移動" if can_up else None
                ),
                ft.Container(
                    content=ft.Icon(
                        ft.Icons.KEYBOARD_ARROW_DOWN,
                        size=19,
                        color="#8E8E93" if can_down else "#E5E5EA"
                    ),
                    on_click=move_down_clicked if can_down else None,
                    padding=ft.Padding.symmetric(horizontal=2, vertical=0),
                    border_radius=4,
                    tooltip="下へ移動" if can_down else None
                ),
            ],
            spacing=0,
            alignment=ft.MainAxisAlignment.CENTER
        )

        return ft.Row(
            [
                ft.Checkbox(
                    value=task["completed"],
                    active_color=accent_color,
                    on_change=checkbox_changed
                ),
                ft.Container(
                    content=ft.Column(detail_controls, spacing=4),
                    expand=True,
                    on_click=edit_clicked,
                    ink=True,
                    border_radius=8,
                    padding=ft.Padding.symmetric(vertical=6, horizontal=4)
                ),
                reorder_controls,
                ft.IconButton(
                    icon=ft.Icons.DELETE_OUTLINE,
                    icon_color="#FF3B30",
                    icon_size=21,
                    tooltip="削除",
                    on_click=delete_clicked
                )
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=2
        )

    def create_completed_row(task):
        def checkbox_changed(e):
            task["completed"] = e.control.value
            save_tasks()
            update_ui()

        def delete_clicked(e):
            delete_task(task)

        def edit_clicked(e):
            open_task_dialog(task)

        badge = ft.Container(
            content=ft.Text(task["category"], size=11, color="#636366"),
            bgcolor="#F2F2F7",
            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
            border_radius=8
        )

        return ft.Row(
            [
                ft.Checkbox(value=True, active_color="#8E8E93", on_change=checkbox_changed),
                ft.Container(
                    content=ft.Text(
                        task["name"],
                        size=15,
                        style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH, color="#8E8E93")
                    ),
                    expand=True,
                    on_click=edit_clicked,
                    padding=ft.Padding.symmetric(vertical=4)
                ),
                badge,
                ft.IconButton(
                    icon=ft.Icons.DELETE_OUTLINE,
                    icon_color="#FF3B30",
                    icon_size=21,
                    tooltip="削除",
                    on_click=delete_clicked
                )
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER
        )

    # --- 右下の「＋」フローティングボタン ---
    page.floating_action_button = ft.FloatingActionButton(
        icon=ft.Icons.ADD,
        bgcolor="#007AFF",
        foreground_color="#FFFFFF",
        shape=ft.CircleBorder(),
        on_click=lambda e: open_task_dialog()
    )

    # --- ヘッダー＆画面へのパーツ配置 ---
    header = ft.Row(
        [
            ft.Text("📝 マイToDoリスト", size=26, weight=ft.FontWeight.BOLD, color="#1C1C1E"),
            ft.Container(
                content=ft.Row(
                    [
                        ft.Text("残り", size=12, color="#FFFFFF"),
                        total_badge_text
                    ],
                    spacing=4,
                    tight=True
                ),
                bgcolor="#007AFF",
                padding=ft.Padding.symmetric(horizontal=12, vertical=5),
                border_radius=14
            )
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER
    )

    page.add(
        header,
        ft.Container(height=12),
        tasks_view,
        completed_view
    )
    update_ui()

ft.run(main)
