#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

"""
Скрипт генерации PDF-чеков из данных (CSV/JSON) и HTML-шаблонов.
Поддержка кириллицы через WeasyPrint и шрифт Roboto/DejaVu Sans.
"""

import json
import os
import sys
from pathlib import Path

# Проверка зависимостей
try:
    import pandas as pd
except ImportError:
    print("Установите pandas: pip install pandas")
    sys.exit(1)
try:
    from weasyprint import HTML, CSS
    from weasyprint.text.fonts import FontConfiguration
except ImportError:
    print("Установите weasyprint: pip install weasyprint")
    sys.exit(1)
try:
    from jinja2 import Environment, FileSystemLoader, select_autoescape
except ImportError:
    print("Установите jinja2: pip install jinja2")
    sys.exit(1)


# Директории относительно скрипта
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
TEMPLATES_DIR = BASE_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"

# Возможные имена поля с ID счёта
INVOICE_ID_KEYS = ("invoice_id", "id", "invoiceId", "invoice")


def ensure_dirs():
    """Создаёт нужные директории, если их нет."""
    DATA_DIR.mkdir(exist_ok=True)
    TEMPLATES_DIR.mkdir(exist_ok=True)
    OUTPUT_DIR.mkdir(exist_ok=True)


def get_data_files():
    """Возвращает списки путей к CSV и JSON в /data."""
    if not DATA_DIR.exists():
        return [], []
    csv_files = sorted(DATA_DIR.glob("*.csv"))
    json_files = sorted(DATA_DIR.glob("*.json"))
    return csv_files, json_files


def get_templates():
    """Возвращает список путей к HTML-шаблонам в /templates."""
    if not TEMPLATES_DIR.exists():
        return []
    return sorted(TEMPLATES_DIR.glob("*.html"))


def load_csv(path: Path) -> list[dict]:
    """Загружает CSV через pandas, возвращает список словарей."""
    df = pd.read_csv(path, encoding="utf-8")
    return df.to_dict(orient="records")


def load_json(path: Path) -> list[dict]:
    """Загружает JSON (массив объектов или объект с массивом)."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("invoices", "data", "items", "records"):
            if key in data and isinstance(data[key], list):
                return data[key]
        return [data]
    return []


def load_data(path: Path) -> list[dict]:
    """Загружает данные из CSV или JSON."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return load_csv(path)
    if suffix == ".json":
        return load_json(path)
    return []


def find_invoice_id_key(record: dict) -> str | None:
    """Находит ключ, по которому хранится invoice id в записи."""
    for key in INVOICE_ID_KEYS:
        if key in record:
            return key
    for k in record:
        if "invoice" in k.lower() or k.lower() == "id":
            return k
    return None


def get_invoice_ids(records: list[dict]) -> list[str]:
    """Извлекает уникальные invoice id из записей (строками)."""
    if not records:
        return []
    key = find_invoice_id_key(records[0])
    if not key:
        return [str(i) for i in range(len(records))]
    seen = set()
    result = []
    for r in records:
        val = r.get(key)
        if val is None:
            val = ""
        val = str(val).strip()
        if val and val not in seen:
            seen.add(val)
            result.append(val)
    if not result:
        return [str(i) for i in range(len(records))]
    return result


def get_record_by_invoice_id(records: list[dict], invoice_id: str) -> dict | None:
    """Возвращает запись по invoice id."""
    key = find_invoice_id_key(records[0]) if records else None
    if not key:
        idx = int(invoice_id) if invoice_id.isdigit() else 0
        return records[idx] if 0 <= idx < len(records) else None
    for r in records:
        if str(r.get(key, "")).strip() == str(invoice_id).strip():
            return r
    return None


def render_html(template_path: Path, context: dict) -> str:
    """Рендерит HTML из Jinja2-шаблона с контекстом."""
    env = Environment(
        loader=FileSystemLoader(str(template_path.parent)),
        autoescape=select_autoescape(("html", "htm")),
    )
    template = env.get_template(template_path.name)
    return template.render(**context)


def get_font_css() -> str:
    """CSS для поддержки кириллицы (Roboto с Google Fonts или локальный DejaVu)."""
    return """
    @import url('https://fonts.googleapis.com/css2?family=Roboto:wght@400;700&display=swap');
    * { font-family: 'Roboto', 'DejaVu Sans', sans-serif; }
    """


def html_to_pdf(html_string: str, output_path: Path, font_css: str | None = None, base_url: str | None = None) -> None:
    """Генерирует PDF из HTML-строки через WeasyPrint."""
    font_config = FontConfiguration()
    html_doc = HTML(string=html_string, base_url=base_url)
    styles = []
    if font_css:
        styles.append(CSS(string=font_css, font_config=font_config))
    html_doc.write_pdf(
        output_path,
        stylesheets=styles,
        font_config=font_config,
    )


def open_pdf(path: Path) -> None:
    """Открывает PDF в системной программе (Windows / macOS / Linux)."""
    path = path.resolve()
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        os.system(f'open "{path}"')
    else:
        os.system(f'xdg-open "{path}"')


def print_menu(title: str, items: list, path_attr: str = "name"):
    """Печатает нумерованное меню."""
    print()
    print(f"  {title}")
    print("  " + "─" * (len(title) + 2))
    for i, item in enumerate(items, 1):
        name = getattr(item, path_attr, item) if hasattr(item, path_attr) else item
        print(f"  {i}. {name}")
    print("  " + "─" * (len(title) + 2))


def choice(prompt: str, max_num: int) -> int:
    """Запрашивает выбор номера 1..max_num."""
    while True:
        try:
            s = input(prompt).strip()
            n = int(s)
            if 1 <= n <= max_num:
                return n
        except ValueError:
            pass
        print("  Введите номер из списка.")


def main():
    ensure_dirs()
    csv_files, json_files = get_data_files()
    all_data_files = csv_files + json_files
    templates = get_templates()

    print()
    print("  ═══════════════════════════════════════")
    print("  Генератор PDF-чеков (данные + шаблон)")
    print("  ═══════════════════════════════════════")

    if not all_data_files:
        print("\n  В директории data нет CSV/JSON файлов. Добавьте файлы и запустите снова.")
        return
    if not templates:
        print("\n  В директории templates нет HTML-шаблонов. Добавьте шаблоны и запустите снова.")
        return

    print_menu("Доступные файлы с данными:", all_data_files)
    data_idx = choice("  Выберите файл данных (номер): ", len(all_data_files))
    data_path = all_data_files[data_idx - 1]
    records = load_data(data_path)
    if not records:
        print("  В выбранном файле нет записей.")
        return

    print_menu("Доступные HTML-шаблоны:", templates)
    tpl_idx = choice("  Выберите шаблон (номер): ", len(templates))
    template_path = templates[tpl_idx - 1]

    invoice_ids = get_invoice_ids(records)
    print()
    print("  Доступные чеки (invoice id):")
    print("  " + "─" * 40)
    for i, inv_id in enumerate(invoice_ids, 1):
        print(f"  {i}. {inv_id}")
    print("  " + "─" * 40)
    inv_idx = choice("  Выберите invoice id (номер): ", len(invoice_ids))
    selected_invoice_id = invoice_ids[inv_idx - 1]
    record = get_record_by_invoice_id(records, selected_invoice_id)
    if not record:
        print("  Запись не найдена.")
        return

    # Контекст для шаблона: все ключи записи + invoice_id
    context = dict(record)
    context.setdefault("invoice_id", selected_invoice_id)

    html_content = render_html(template_path, context)
    safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(selected_invoice_id))
    output_path = OUTPUT_DIR / f"invoice_{safe_id}.pdf"
    base_url = template_path.parent.as_uri() if template_path.parent else None
    html_to_pdf(html_content, output_path, font_css=get_font_css(), base_url=base_url)
    print(f"\n  PDF сохранён: {output_path}")
    open_pdf(output_path)
    print("  Документ открыт в программе просмотра по умолчанию.")


if __name__ == "__main__":
    main()
