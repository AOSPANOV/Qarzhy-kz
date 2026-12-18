from __future__ import annotations

import html
import json
from datetime import date

from qarzhy.i18n import (
    SUPPORTED_LANGUAGES,
    category_label,
    cost_center_label,
    demo_description_labels,
    month_names,
    normalize_language,
    text,
)
from qarzhy.money import CURRENCY_MINOR_UNITS


def _category_options(categories: set[str], language: str) -> str:
    return "".join(
        f'<option value="{html.escape(category, quote=True)}">'
        f'{html.escape(category_label(category, language))}</option>'
        for category in sorted(categories)
    )


def _language_options(language: str) -> str:
    labels = {"ru": "Русский", "en": "English", "kk": "Қазақша"}
    return "".join(
        f'<option value="{code}"{" selected" if code == language else ""}>'
        f'{labels[code]}</option>'
        for code in SUPPORTED_LANGUAGES
    )


def _cost_center_options(cost_centers: list[dict], language: str) -> str:
    return "".join(
        f'<option value="{center["id"]}">'
        f'{html.escape(cost_center_label(center["name"], language))}</option>'
        for center in cost_centers
    )


def _currency_options(selected: str = "KZT") -> str:
    return "".join(
        f'<option value="{code}"{" selected" if code == selected else ""}>'
        f'{code}</option>'
        for code in CURRENCY_MINOR_UNITS
    )


def render_page(
    categories: set[str],
    income_categories: set[str],
    edition: str = "full",
    week: int = 8,
    language: str = "ru",
    cost_centers: list[dict] | None = None,
    exchange_rates: list[dict] | None = None,
    demo_url: str | None = None,
    demo_mode: bool = False,
    main_url: str | None = None,
) -> str:
    language = normalize_language(language)
    if edition == "beta" or week == 1:
        return f"""<!doctype html>
<html lang="{language}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Qarzhy KZ — {text("beta_title", language)}</title>
<style>
body{{margin:0;background:#f3f6fb;color:#14243a;font:16px/1.6 "Segoe UI",Arial,sans-serif}}
header{{background:#10233f;color:#fff;padding:22px max(calc((100% - 980px)/2),24px);font-size:23px;font-weight:700}}
em{{color:#68dfbd;font-style:normal}}main{{max-width:980px;margin:52px auto;padding:0 22px}}
article{{background:#fff;border:1px solid #e1e8f0;border-radius:20px;padding:36px;box-shadow:0 18px 48px #10233f12}}
small{{color:#087f62;font-weight:700;letter-spacing:1px}}h1{{font-size:30px}}
p{{color:#718096}}.blank{{height:120px;border:1px dashed #cbd6e4;border-radius:14px;
display:grid;place-items:center;color:#99a4b3}}.languages{{float:right}}
select{{border-radius:8px;padding:7px}}</style></head>
<body><header>Qarzhy<em> KZ</em><label class="languages">{text("language", language)}
<select id="language">{_language_options(language)}</select></label></header><main><article>
<small>QARZHY KZ · KZT · LOCAL FIRST</small>
<h1>{text("beta_title", language)}</h1><p>{text("beta_text", language)}</p>
<div class="blank">{text("beta_blank", language)}</div>
</article></main><script>
document.getElementById('language').addEventListener('change',event=>{{
const url=new URL(location.href);url.searchParams.set('lang',event.target.value);
localStorage.setItem('qarzhy-language',event.target.value);location.href=url;
}});
</script></body></html>"""

    expense_categories = categories - income_categories
    expense_options = _category_options(expense_categories, language)
    income_options = _category_options(income_categories, language)
    center_options = _cost_center_options(cost_centers or [], language)
    currency_options = _currency_options()
    month_options = "".join(
        f'<option value="{number:02d}">{html.escape(label)}</option>'
        for number, label in enumerate(month_names(language), 1)
    )
    current_year = date.today().year
    month_year_options = "".join(
        f'<option value="{year}">{year}</option>'
        for year in range(current_year - 50, current_year + 11)
    )
    transaction_year_options = "".join(
        f'<option value="{year}">{year}</option>'
        for year in range(current_year - 100, current_year + 1)
    )
    day_options = "".join(
        f'<option value="{day}">{day}</option>' for day in range(1, 32)
    )
    section_options = (
        ("last", text("default_section_last", language)),
        ("overview", text("nav_overview", language)),
        ("transactions", text("nav_transactions", language)),
        ("budgets", text("nav_budgets", language)),
        ("export", text("nav_export", language)),
        ("settings", text("nav_settings", language)),
        ("import", text("nav_import", language)),
        ("guide", text("nav_guide", language)),
        ("about", text("nav_about", language)),
    )
    starting_section_options = "".join(
        f'<option value="{key}">{html.escape(label)}</option>'
        for key, label in section_options
    )
    has_transactions = week >= 2
    has_summary = week >= 3
    has_budgets = week >= 4
    has_center_analytics = week >= 4
    has_export = week >= 5
    has_delete = week >= 6
    has_edit = week >= 6
    has_repeat = has_edit
    has_trends = week >= 7
    has_backup = week >= 8
    has_currency = week >= 8
    has_import = week >= 8
    translations = {
        key: text(key, language)
        for key in (
            "saved", "budget_saved", "budget_empty", "no_transactions",
            "no_categories", "no_previous_month", "last_month", "income", "expense",
            "amount",
            "comparison_hint", "income_kind", "expense_kind",
            "delete", "confirm_delete", "budget_normal", "budget_warning",
            "budget_exceeded", "edit", "cancel", "update", "editing",
            "repeat", "repeat_transaction", "repeat_hint",
            "request_failed", "save", "add_transaction",
            "nav_overview", "nav_transactions", "nav_budgets", "nav_export",
            "export_title", "export_description", "export_xlsx", "export_csv",
            "theme_dark", "theme_light",
            "cost_center", "budget_cost_center", "cost_center_summary", "plan_fact",
            "plan", "fact", "remaining", "overrun", "variance", "no_plan",
            "plan_fact_empty", "budget_not_planned", "column_center",
            "cashflow_title", "cashflow_empty",
            "budget_copy_previous", "budget_copy_confirm", "budget_copy_done",
            "budget_copy_skipped", "budget_copy_none",
            "search_operations", "search_placeholder", "filter_type", "all_types",
            "all_centers", "all_categories", "no_matches",
            "date_day", "date_month", "date_year", "date_invalid",
            "templates", "template_select", "template_none", "template_apply",
            "template_save", "template_delete", "template_name_prompt",
            "template_saved", "template_deleted", "template_name_required",
            "template_name_duplicate", "template_name_too_long",
            "template_delete_confirm",
            "default_section", "default_section_help", "default_section_last",
            "compact_mode", "compact_mode_help", "settings_saved",
            "nav_import", "nav_settings", "currency", "source_currency",
            "display_currency", "display_currency_help", "fx_rate",
            "fx_rate_help", "save_fx_rate", "fx_rate_saved", "import_title",
            "import_help", "import_profile", "import_generic", "import_kaspi",
            "import_freedom", "import_choose_file", "import_mapping",
            "import_date", "import_type", "import_amount", "import_description",
            "import_category", "import_currency", "import_fx_rate", "import_center",
            "required_field", "import_column_fallback",
            "import_reference", "import_preview", "import_commit", "import_selected",
            "import_status", "import_row", "import_error", "import_valid",
            "import_duplicate", "import_summary", "import_results",
            "import_duplicates", "import_errors", "import_no_rows",
            "import_size_limit", "import_row_limit", "import_preset_warning",
            "import_force_duplicate", "page_report", "page_previous", "page_next",
            "page_size", "install_app", "install_hint", "select_mapping",
            "import_confirm", "import_done", "import_csv_only",
            "csv_original_amount", "csv_currency", "csv_fx_rate", "csv_amount_kzt",
            "demo_open", "demo_banner", "demo_banner_description", "demo_return",
            "demo_reset", "demo_reset_confirm", "demo_reset_done",
            "onboarding_title", "onboarding_text", "onboarding_add",
            "drawer_open", "drawer_close", "drawer_title", "nav_guide", "nav_about",
            "guide_title", "guide_intro", "guide_example_title", "guide_example",
            "guide_transaction", "guide_budget",
            "guide_import", "guide_export", "guide_currency", "guide_templates",
            "guide_settings", "guide_mobile", "about_title",
            "about_features_title", "about_technology_title",
            "about_privacy_title", "about_privacy", "about_limits_title",
            "about_purpose", "about_features", "about_technology", "about_patterns",
            "about_limits", "about_copyright",
        )
    }
    translations["categories"] = {
        category: category_label(category, language) for category in categories
    }
    translations["cost_centers"] = {
        center["name"]: cost_center_label(center["name"], language)
        for center in cost_centers or []
    }
    translations["currency_minor_units"] = CURRENCY_MINOR_UNITS
    translations["exchange_rates"] = {
        row["currency"]: row["kzt_per_unit"] for row in exchange_rates or []
    }
    translations["demo_descriptions"] = demo_description_labels(language)
    transaction_panel = (
        f"""<article class="panel"><div class="panel-title"><span class="icon">＋</span>
        <h2 id="transaction-heading">{text("add_transaction", language)}</h2></div>
        <form id="transaction-form"><div class="formgrid">
          <div class="field"><label for="kind">{text("type", language)}</label>
            <select id="kind"><option value="expense">{text("expense_kind", language)}</option>
              <option value="income">{text("income_kind", language)}</option></select></div>
          <div class="field"><label id="amount-label" for="amount">{text("amount", language)}</label>
            <input id="amount" inputmode="decimal" placeholder="{text("amount_placeholder", language)}" required></div>
          {f'<div class="field"><label for="transaction-currency">{text("source_currency", language)}</label><select id="transaction-currency">{currency_options}</select></div>' if has_currency else ''}
          {f'<div class="field" id="transaction-rate-field" hidden><label for="transaction-rate">{text("fx_rate", language)}</label><input id="transaction-rate" inputmode="decimal" placeholder="1.00"></div>' if has_currency else ''}
          <div class="field"><label for="category">{text("category", language)}</label>
            <select id="category">{expense_options}</select></div>
          <div class="field"><label>{text("date", language)}</label>
            <div class="date-selects">
              <select id="occurred-day" aria-label="{text("date_day", language)}" required>
                <option value=""></option>{day_options}</select>
              <select id="occurred-month" aria-label="{text("date_month", language)}" required>
                <option value=""></option>{month_options}</select>
              <select id="occurred-year" aria-label="{text("date_year", language)}" required>
                <option value=""></option>{transaction_year_options}</select>
            </div><input id="occurred_on" type="hidden"></div>
          <div class="field"><label for="cost-center">{text("cost_center", language)}</label>
            <select id="cost-center">{center_options}</select></div>
          <div class="field wide"><label for="description">{text("description", language)} · {text("optional", language)}</label>
            <input id="description" maxlength="120" placeholder="{text("description_placeholder", language)}"></div>
        </div><div class="buttons"><button class="btn primary" id="transaction-submit" type="submit">{text("save", language)}</button>
        <button class="btn secondary" id="cancel-edit" type="button" hidden>{text("cancel", language)}</button></div>
        <div class="msg" id="form-message" role="status" aria-live="polite"></div></form>
        <div class="template-tools section-gap">
          <div class="field"><label for="template-select">{text("templates", language)}</label>
            <select id="template-select"><option value="">{text("template_select", language)}</option></select>
            <small id="template-empty" class="chart-caption">{text("template_none", language)}</small></div>
          <div class="buttons"><button class="btn secondary" id="template-apply" type="button" disabled>{text("template_apply", language)}</button>
            <button class="btn danger" id="template-delete" type="button" disabled>{text("template_delete", language)}</button></div>
          <div class="formgrid section-gap"><div class="field wide">
            <label for="template-name">{text("template_name_prompt", language)}</label>
            <input id="template-name" maxlength="60" placeholder="{text("template_name_prompt", language)}"></div>
          </div>
          <div class="buttons"><button class="btn secondary" id="template-save" type="button">{text("template_save", language)}</button></div>
          <div id="template-message" class="msg" role="status" aria-live="polite"></div>
        </div></article>"""
        if has_transactions
        else f"""<article class="panel beta-note"><h2>{text("add_transaction", language)}</h2>
        <p>{text("beta_text", language)}</p></article>"""
    )
    budget_panel = (
        f"""<article class="panel"><div class="panel-title"><span class="icon">◉</span>
        <h2>{text("budgets", language)}</h2></div>
        <form id="budget-form"><div class="formgrid">
          <div class="field"><label for="budget-category">{text("budget_category", language)}</label>
            <select id="budget-category">{expense_options}</select></div>
          <div class="field"><label for="budget-cost-center">{text("budget_cost_center", language)}</label>
            <select id="budget-cost-center">{center_options}</select></div>
          <div class="field"><label for="budget-amount">{text("budget_amount", language)}</label>
            <input id="budget-amount" inputmode="decimal" placeholder="{text("amount_placeholder", language)}" required></div>
        </div><div class="buttons"><button class="btn secondary" type="submit">{text("save_budget", language)}</button></div>
        <div class="msg" id="budget-message" role="status" aria-live="polite"></div></form>
        <div class="buttons"><button class="btn secondary" id="copy-previous-budget" type="button">{text("budget_copy_previous", language)}</button></div>
        <div class="msg" id="budget-copy-message" role="status" aria-live="polite"></div>
        <div id="budgets" class="empty">{text("budget_empty", language)}</div>
        <section class="section-gap"><h3>{text("cost_center_summary", language)}</h3>
          <div id="budget-center-summary" class="tablewrap"></div></section>
        <section class="section-gap"><h3>{text("plan_fact", language)}</h3>
          <div class="tablewrap"><table><thead><tr>
            <th>{text("category", language)}</th><th>{text("cost_center", language)}</th>
            <th>{text("plan", language)}</th><th>{text("fact", language)}</th>
            <th>{text("remaining", language)} / {text("overrun", language)}</th>
            <th>{text("variance", language)}</th></tr></thead>
            <tbody id="plan-fact"></tbody></table></div></section></article>"""
        if has_budgets
        else f"""<article class="panel beta-note"><h2>{text("budgets", language)}</h2>
        <p>{text("beta_text", language)}</p></article>"""
    )
    summary_cards = (
        f"""<section class="cards">
      <article class="card"><small>{text("income", language)}</small><div class="money income" id="income">—</div></article>
      <article class="card"><small>{text("expense", language)}</small><div class="money expense" id="expense">—</div></article>
      <article class="card"><small>{text("balance", language)}</small><div class="money" id="balance">—</div></article>
    </section>"""
        if has_summary
        else f'<section class="panel"><div class="empty">{text("beta_text", language)}</div></section>'
    )
    category_panel = (
        f'<section class="panel section-gap"><h2>{text("categories", language)}</h2>'
        f'<div id="category-breakdown" class="empty">{text("no_categories", language)}</div></section>'
        if has_summary
        else ""
    )
    center_summary_panel = (
        f'<section class="panel section-gap"><h2>{text("cost_center_summary", language)}</h2>'
        '<div id="cost-center-summary" class="tablewrap"></div></section>'
        if has_center_analytics
        else ""
    )
    trend_panel = (
        f'<article class="card"><small>{text("trend", language)}</small>'
        '<div class="money" id="trend">—</div><small id="trend-note"></small></article>'
        if has_trends
        else ""
    )
    export_button = (
        f'<a id="export" class="btn secondary" href="/api/export.csv">{text("export_csv", language)}</a>'
        if has_export
        else ""
    )
    xlsx_button = (
        f'<a id="export-xlsx" class="btn primary" href="/api/export.xlsx">'
        f'{text("export_xlsx", language)}</a>'
        if has_export
        else ""
    )
    backup_button = (
        f'<a class="btn secondary" href="/api/backup">{text("backup", language)}</a>'
        if has_backup
        else ""
    )
    has_actions = has_delete or has_edit
    action_column = f"<th>{text('column_actions', language)}</th>" if has_actions else ""
    transaction_table = (
        f"""<section class="panel section-gap"><div class="tablehead"><h2>{text("transactions", language)}</h2></div>
        <div class="filterbar">
          <input id="transaction-search" type="search" placeholder="{text("search_placeholder", language)}"
            aria-label="{text("search_operations", language)}">
          <select id="transaction-type" aria-label="{text("filter_type", language)}">
            <option value="">{text("all_types", language)}</option>
            <option value="income">{text("income_kind", language)}</option>
            <option value="expense">{text("expense_kind", language)}</option></select>
          <select id="transaction-category" aria-label="{text("category", language)}">
            <option value="">{text("all_categories", language)}</option></select>
          <select id="transaction-center" aria-label="{text("cost_center", language)}">
            <option value="">{text("all_centers", language)}</option></select>
        </div>
        <div class="tablewrap"><table><thead><tr>
        <th>{text("date", language)}</th><th>{text("column_type", language)}</th>
        <th>{text("category", language)}</th><th>{text("column_center", language)}</th>
        <th>{text("column_comment", language)}</th>
        <th>{text("column_amount", language)}</th>{action_column}</tr></thead>
        <tbody id="transactions"><tr><td colspan="{7 if has_actions else 6}" class="empty">…</td></tr></tbody></table></div>
        <div class="pagination" id="pagination">
          <label for="page-size">{text("page_size", language)}</label>
          <select id="page-size"><option>25</option><option selected>50</option><option>100</option></select>
          <button class="btn secondary" id="page-previous" type="button">{text("page_previous", language)}</button>
          <span id="page-report" role="status" aria-live="polite"></span>
          <button class="btn secondary" id="page-next" type="button">{text("page_next", language)}</button>
        </div></section>"""
        if has_transactions
        else ""
    )
    tabs = [("overview", text("nav_overview", language))]
    if has_transactions:
        tabs.append(("transactions", text("nav_transactions", language)))
    if has_budgets:
        tabs.append(("budgets", text("nav_budgets", language)))
    if has_export:
        tabs.append(("export", text("nav_export", language)))
    if has_currency:
        tabs.append(("settings", text("nav_settings", language)))
    if has_import:
        tabs.append(("import", text("nav_import", language)))
    tabs.extend(
        (("guide", text("nav_guide", language)), ("about", text("nav_about", language)))
    )
    drawer_items = "".join(
        f'<button type="button" class="drawer-link" data-drawer-target="{key}" '
        f'aria-controls="tab-{key}"'
        + (' aria-current="page"' if index == 0 else "")
        + f'>{label}</button>'
        for index, (key, label) in enumerate(tabs)
    )
    trend_section = (
        f'<section class="cards section-gap">{trend_panel}</section>'
        if trend_panel
        else ""
    )
    cashflow_panel = (
        f'<section class="panel section-gap cashflow-panel">'
        f'<div class="panel-title"><span class="icon">↗</span><h2>{text("cashflow_title", language)}</h2></div>'
        f'<div class="chart-legend"><span><i class="legend-dot income-dot"></i>{text("income", language)}</span>'
        f'<span><i class="legend-dot expense-dot"></i>{text("expense", language)}</span></div>'
        f'<div id="cashflow-chart" class="cashflow-chart" role="img" aria-label="{text("cashflow_title", language)}"></div>'
        f'<p id="cashflow-summary" class="chart-caption" role="status" aria-live="polite">{text("cashflow_empty", language)}</p>'
        f'</section>'
        if has_summary
        else ""
    )
    demo_href = (
        html.escape(f"{demo_url}/?lang={language}", quote=True)
        if demo_url
        else ""
    )
    demo_onboarding_link = (
        f'<a class="btn secondary" href="{demo_href}">{text("demo_open", language)}</a>'
        if demo_href
        else ""
    )
    demo_header_link = (
        f'<a class="demo-open" href="{demo_href}">{text("demo_open", language)}</a>'
        if demo_href and not demo_mode
        else ""
    )
    main_href = (
        html.escape(f"{main_url.rstrip('/')}/?lang={language}", quote=True)
        if main_url
        else f"/?lang={language}"
    )
    onboarding_panel = (
        f'<section class="panel onboarding" id="onboarding-empty" hidden>'
        f'<div><span class="onboarding-kicker">{text("onboarding_title", language)}</span>'
        f'<p>{text("onboarding_text", language)}</p></div>'
        f'<div class="buttons"><button class="btn primary" id="onboarding-add" type="button">'
        f'{text("onboarding_add", language)}</button>'
        f'{demo_onboarding_link}'
        f'</div></section>'
        if has_transactions
        else ""
    )
    overview_tab = (
        f'<section class="tab-panel" id="tab-overview" data-tab-panel="overview">'
        f'{onboarding_panel}{summary_cards}{trend_section}{cashflow_panel}{category_panel}{center_summary_panel}</section>'
    )
    transactions_tab = (
        f'<section class="tab-panel" id="tab-transactions" data-tab-panel="transactions" hidden>'
        f'<section class="grid">{transaction_panel}</section>{transaction_table}</section>'
        if has_transactions
        else ""
    )
    budgets_tab = (
        f'<section class="tab-panel" id="tab-budgets" data-tab-panel="budgets" hidden>'
        f'{budget_panel}</section>'
        if has_budgets
        else ""
    )
    export_tab = (
        f'<section class="tab-panel" id="tab-export" data-tab-panel="export" hidden>'
        f'<article class="panel export-panel"><div class="panel-title"><span class="icon">⇩</span>'
        f'<h2>{text("export_title", language)}</h2></div>'
        f'<p class="export-copy">{text("export_description", language)}</p>'
        f'<div class="buttons">{xlsx_button}{export_button}{backup_button}</div></article></section>'
        if has_export
        else ""
    )
    display_rate_codes = sorted(
        {row["currency"] for row in exchange_rates or []} | {"KZT"}
    )
    display_currency_options = "".join(
        f'<option value="{code}">{code}</option>' for code in display_rate_codes
    )
    settings_tab = (
        f"""<section class="tab-panel" id="tab-settings" data-tab-panel="settings" hidden>
        <article class="panel"><div class="panel-title"><span class="icon">¤</span>
          <h2>{text("nav_settings", language)}</h2></div>
          <div class="field"><label for="display-currency">{text("display_currency", language)}</label>
            <select id="display-currency">{display_currency_options}</select></div>
          <p class="chart-caption">{text("display_currency_help", language)}</p>
          <div class="formgrid section-gap"><div class="field">
            <label for="starting-section">{text("default_section", language)}</label>
            <select id="starting-section">{starting_section_options}</select>
            <small class="chart-caption">{text("default_section_help", language)}</small></div>
            <label class="field settings-toggle" for="compact-mode">
              <span>{text("compact_mode", language)}</span>
              <input id="compact-mode" type="checkbox">
              <small class="chart-caption">{text("compact_mode_help", language)}</small>
            </label>
          </div>
          <div id="settings-message" class="msg" role="status" aria-live="polite"></div>
        </article>
        <article class="panel section-gap"><h2>{text("fx_rate", language)}</h2>
          <p class="chart-caption">{text("fx_rate_help", language)}</p>
          <form id="fx-rate-form" class="formgrid section-gap">
            <div class="field"><label for="fx-currency">{text("currency", language)}</label>
              <select id="fx-currency">{currency_options}</select></div>
            <div class="field"><label for="fx-rate-setting">{text("fx_rate", language)}</label>
              <input id="fx-rate-setting" inputmode="decimal" required></div>
            <div class="wide"><button class="btn primary" type="submit">{text("save_fx_rate", language)}</button>
              <div id="fx-rate-message" class="msg" role="status" aria-live="polite"></div></div>
          </form>
          <div id="exchange-rate-list" class="tablewrap"></div>
        </article>
        <article class="panel section-gap"><h2>{text("install_app", language)}</h2>
          <p class="chart-caption">{text("install_hint", language)}</p>
          <button id="pwa-install" class="btn secondary" type="button" hidden>{text("install_app", language)}</button>
        </article></section>"""
        if has_currency
        else ""
    )
    import_tab = (
        f"""<section class="tab-panel" id="tab-import" data-tab-panel="import" hidden>
        <article class="panel"><div class="panel-title"><span class="icon">⇧</span>
          <h2>{text("import_title", language)}</h2></div>
          <p class="export-copy">{text("import_help", language)}</p>
          <p class="chart-caption">{text("import_csv_only", language)} {text("import_preset_warning", language)}</p>
          <div class="formgrid section-gap">
            <div class="field"><label for="import-profile">{text("import_profile", language)}</label>
              <select id="import-profile"><option value="generic">{text("import_generic", language)}</option>
                <option value="kaspi">{text("import_kaspi", language)}</option>
                <option value="freedom">{text("import_freedom", language)}</option></select></div>
            <div class="field"><label for="import-file">{text("import_choose_file", language)}</label>
              <input id="import-file" type="file" accept=".csv,text/csv"></div>
          </div>
          <div id="import-mappings" class="section-gap" hidden>
            <h3>{text("import_mapping", language)}</h3>
            <div id="import-columns" class="import-mapping-grid"></div>
            <div class="buttons"><button class="btn primary" id="import-preview" type="button">{text("import_preview", language)}</button></div>
            <div id="import-preview-message" class="msg" role="status" aria-live="polite"></div>
            <div id="import-preview-summary" class="chart-caption"></div>
            <div class="tablewrap"><table><thead><tr>
              <th>{text("import_row", language)}</th><th>{text("import_status", language)}</th>
              <th>{text("import_date", language)}</th><th>{text("import_type", language)}</th>
              <th>{text("import_amount", language)}</th><th>{text("import_category", language)}</th>
              <th>{text("import_error", language)}</th></tr></thead><tbody id="import-rows"></tbody></table></div>
            <div class="buttons"><button class="btn primary" id="import-commit" type="button" disabled>{text("import_commit", language)}</button>
              <span id="import-selected-count" class="chart-caption"></span></div>
            <div id="import-result" class="msg" role="status" aria-live="polite"></div>
          </div>
        </article></section>"""
        if has_import
        else ""
    )
    guide_tab = (
        f'<section class="tab-panel info-panel" id="tab-guide" data-tab-panel="guide" hidden>'
        f'<article class="panel"><div class="panel-title"><span class="icon">?</span>'
        f'<h2>{text("guide_title", language)}</h2></div><p>{text("guide_intro", language)}</p>'
        f'<ol class="guide-list"><li>{text("guide_transaction", language)}</li>'
        f'<li>{text("guide_budget", language)}</li><li>{text("guide_import", language)}</li>'
        f'<li>{text("guide_export", language)}</li><li>{text("guide_currency", language)}</li>'
        f'<li>{text("guide_templates", language)}</li><li>{text("guide_settings", language)}</li>'
        f'<li>{text("guide_mobile", language)}</li></ol>'
        f'<h3>{text("guide_example_title", language)}</h3>'
        f'<p>{text("guide_example", language)}</p></article></section>'
    )
    about_tab = (
        f'<section class="tab-panel info-panel" id="tab-about" data-tab-panel="about" hidden>'
        f'<article class="panel"><div class="panel-title"><span class="icon">Q</span>'
        f'<h2>{text("about_title", language)}</h2></div>'
        f'<p>{text("about_purpose", language)}</p><h3>{text("about_features_title", language)}</h3>'
        f'<p>{text("about_features", language)}</p><h3>{text("about_privacy_title", language)}</h3>'
        f'<p>{text("about_privacy", language)}</p><h3>{text("about_technology_title", language)}</h3>'
        f'<p>{text("about_technology", language)}</p><p>{text("about_patterns", language)}</p>'
        f'<h3>{text("about_limits_title", language)}</h3><p>{text("about_limits", language)}</p>'
        f'<p class="copyright">{text("about_copyright", language)}</p></article></section>'
    )
    drawer = (
        f'<div class="drawer-overlay" id="drawer-overlay" aria-hidden="true" hidden></div>'
        f'<aside class="drawer" id="app-drawer" role="dialog" aria-modal="true" '
        f'aria-labelledby="drawer-heading" hidden>'
        f'<div class="drawer-head"><h2 id="drawer-heading">{text("drawer_title", language)}</h2>'
        f'<button type="button" class="drawer-close" id="drawer-close" '
        f'aria-label="{text("drawer_close", language)}">×</button></div>'
        f'<nav class="drawer-nav" aria-label="{text("drawer_title", language)}">{drawer_items}</nav>'
        f'</aside>'
    )
    demo_banner = (
        f'<section class="demo-banner" id="demo-banner" role="status">'
        f'<div><strong>{text("demo_banner", language)}</strong>'
        f'<p>{text("demo_banner_description", language)}</p></div>'
        f'<div class="buttons"><a class="btn secondary" href="'
        f'{main_href}">'
        f'{text("demo_return", language)}</a>'
        f'<button class="btn primary" type="button" id="demo-reset">{text("demo_reset", language)}</button></div>'
        f'<div class="msg" id="demo-reset-message" role="status" aria-live="polite"></div></section>'
        if demo_mode
        else ""
    )
    return f"""<!doctype html>
<html lang="{language}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#10233f">
  <link rel="manifest" href="/manifest.webmanifest">
  <link rel="icon" href="/brand.svg" type="image/svg+xml">
  <link rel="icon" href="/icons/icon-192.png" type="image/png">
  <link rel="apple-touch-icon" href="/icons/icon-192.png">
  <script>try{{if(localStorage.getItem('qarzhy-theme')==='dark')document.documentElement.dataset.theme='dark'}}catch{{}}</script>
  <title>Qarzhy KZ — {text("title", language)}</title>
  <style>
    :root{{--bg:#f3f6fb;--ink:#17243a;--muted:#566273;--panel:#fff;--line:#e4eaf2;--green:#087f62;--red:#c34252;--accent:#3978f6;--navy:#10233f;--mint:#68dfbd;--input:#fff;--soft:#edf3ff;--soft-ink:#315da8}}
    :root[data-theme="dark"]{{--bg:#0e1726;--ink:#e7edf5;--muted:#a3b0c2;--panel:#172436;--line:#2c3b50;--green:#57c7a5;--red:#ff7585;--accent:#7ea8ff;--navy:#243b5a;--input:#111e30;--soft:#21334d;--soft-ink:#c2d5ff;color-scheme:dark}}
    *{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(ellipse at 10% 0%,#e5f4f3 0,transparent 36%),var(--bg);color:var(--ink);font:15px/1.55 "Segoe UI",Arial,sans-serif}}
    :root[data-theme="dark"] body{{background:radial-gradient(ellipse at 10% 0%,#172b3b 0,transparent 36%),var(--bg)}}
    button,input,select{{font:inherit}}button{{cursor:pointer}}.top{{background:linear-gradient(112deg,#10233f,#1b3658);color:#fff;padding:17px max(calc((100% - 1160px)/2),24px);display:flex;align-items:center;justify-content:space-between;gap:20px;box-shadow:0 5px 20px #10233f18}}
    .brand-lockup{{display:flex;align-items:center;gap:10px;flex:0 0 auto}}
    .brand-mark{{display:block;width:36px;height:36px;border-radius:11px;box-shadow:0 3px 12px #07172955}}
    .brand{{font-size:23px;font-weight:760;letter-spacing:-.6px}}.brand em{{color:var(--mint);font-style:normal}}
    .tools{{display:flex;align-items:center;gap:12px}}.language-label{{font-size:12px;color:#c1cede}}.language-select{{min-height:44px;border:1px solid #ffffff2c;border-radius:9px;padding:7px 9px;background:#ffffff12;color:white}}.language-select option{{color:#14243a}}
    .top-brand{{display:flex;align-items:center;gap:12px}}.menu-toggle,.drawer-close{{min-width:44px;min-height:44px;border:1px solid #ffffff35;border-radius:9px;padding:8px 11px;background:#ffffff12;color:#fff;font-size:18px;line-height:1}}
    .drawer-overlay{{position:fixed;inset:0;z-index:9;background:#07172988;backdrop-filter:blur(2px)}}
    .drawer{{position:fixed;z-index:10;inset:0 auto 0 0;width:min(360px,88vw);overflow:auto;padding:20px;background:var(--panel);color:var(--ink);box-shadow:12px 0 40px #07172933;transform:translateX(0);animation:drawer-in .18s ease-out}}
    .drawer[hidden],.drawer-overlay[hidden]{{display:none}}@keyframes drawer-in{{from{{transform:translateX(-16px);opacity:.7}}to{{transform:translateX(0);opacity:1}}}}
    .drawer-head{{display:flex;align-items:center;justify-content:space-between;padding-bottom:14px;border-bottom:1px solid var(--line)}}.drawer-close{{border-color:var(--line);background:var(--soft);color:var(--ink);font-size:24px}}
    .drawer-nav{{display:grid;gap:5px;padding-top:12px}}.drawer-link{{width:100%;min-height:44px;border:0;border-radius:9px;padding:11px 12px;background:transparent;color:var(--ink);text-align:left;font-weight:600}}.drawer-link:hover,.drawer-link:focus-visible,.drawer-link[aria-current="page"]{{background:var(--soft);color:var(--soft-ink)}}
    .demo-open{{min-height:44px;display:inline-flex;align-items:center;border:1px solid #ffffff35;border-radius:9px;padding:7px 10px;background:#ffffff12;color:white;text-decoration:none;font-size:12px;font-weight:650}}
    .demo-banner{{max-width:1332px;margin:18px auto 0;padding:16px 20px;display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px 18px;border:1px solid #e3b960;border-radius:14px;background:#fff8e8;color:#513b11}}
    .demo-banner p{{margin:3px 0 0;font-size:13px}}.demo-banner .buttons{{margin:0}}.demo-banner .msg{{grid-column:1/-1;color:var(--green)}}
    .onboarding{{display:flex;align-items:center;justify-content:space-between;gap:18px;margin-bottom:16px;border-color:#a9c5ff;background:linear-gradient(120deg,var(--panel),var(--soft))}}
    .onboarding[hidden]{{display:none}}.onboarding-kicker{{font-size:19px;font-weight:750}}.onboarding p{{max-width:720px;margin:5px 0 0;color:var(--muted)}}.onboarding .buttons{{flex:0 0 auto;margin:0}}
    .info-panel .panel{{max-width:980px}}.guide-list{{display:grid;gap:14px;padding-left:23px}}.guide-list li{{padding-left:4px}}.copyright{{margin-top:24px;padding-top:14px;border-top:1px solid var(--line);color:var(--muted);font-size:12px}}
    .theme-toggle{{min-height:44px;border:1px solid #ffffff35;border-radius:9px;padding:7px 10px;background:#ffffff12;color:white;font-size:12px;font-weight:650}}
    main{{max-width:1380px;margin:34px auto;padding:0 24px 64px}}.welcome{{display:flex;align-items:end;justify-content:space-between;gap:18px;margin-bottom:22px;padding:25px 28px;background:linear-gradient(125deg,var(--panel),var(--soft));border:1px solid var(--line);border-radius:22px;box-shadow:0 12px 34px #17243a0a}}h1{{margin:0;font-size:32px;letter-spacing:-.9px}}.subtitle{{color:var(--muted);margin-top:6px}}
    .month-picker{{display:grid;grid-template-columns:minmax(125px,1.3fr) minmax(84px,.7fr);gap:7px;min-width:230px}}
    .month-picker select,.date-selects select{{min-width:0;border:1px solid var(--line);border-radius:10px;padding:10px 11px;background:var(--input);color:var(--ink);box-shadow:0 2px 6px #14243a08}}
    .date-selects{{display:grid;grid-template-columns:.75fr 1.35fr 1fr;gap:6px}}
    .date-selects select{{width:100%;padding:10px 7px}}
    .settings-toggle input{{width:auto;align-self:flex-start;accent-color:var(--accent)}}
    .template-tools{{padding-top:14px;border-top:1px solid var(--line)}}
    .compact .card,.compact .panel{{padding:14px}}
    .compact th,.compact td{{padding:7px 6px}}
    .cards{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}}
    .card,.panel{{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:20px;box-shadow:0 8px 26px #17243a08}}.card{{position:relative;overflow:hidden;transition:transform .18s ease,box-shadow .18s ease}}.card:hover{{transform:translateY(-2px);box-shadow:0 12px 30px #17243a12}}.card:after{{content:"";position:absolute;right:-20px;top:-35px;width:90px;height:90px;border-radius:50%;background:#3978f60b}}
    .card small,.label{{color:var(--muted);font-size:13px}}.money{{font-size:26px;font-weight:740;margin-top:5px;letter-spacing:-.5px}}.income{{color:var(--green)}}.expense{{color:var(--red)}}
    .grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px}}.panel-title{{display:flex;align-items:center;gap:9px;margin-bottom:15px}}h2{{font-size:17px;margin:0}}.icon{{display:grid;place-items:center;width:30px;height:30px;border-radius:9px;background:#eaf1ff;color:#315da8;font-weight:700}}
    .formgrid{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}.field{{display:flex;flex-direction:column;gap:5px}}.field label{{font-size:12px;color:var(--muted)}}.field input,.field select{{width:100%;border:1px solid var(--line);border-radius:9px;padding:10px 11px;background:var(--input);color:var(--ink);outline:none}}.field input:focus,.field select:focus{{border-color:var(--accent);box-shadow:0 0 0 3px #3978f61a}}.wide{{grid-column:1/-1}}
    .buttons{{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}}.btn{{min-height:44px;border:0;border-radius:9px;padding:9px 13px;font-size:13px;font-weight:650;text-decoration:none;transition:transform .15s,filter .15s}}.btn:hover{{filter:brightness(.97);transform:translateY(-1px)}}.primary{{background:var(--navy);color:white}}.secondary{{background:var(--soft);color:var(--soft-ink)}}.danger{{color:var(--red);background:#fff0f1;padding:6px 9px}}.msg{{min-height:20px;margin-top:7px;color:var(--red);font-size:13px}}
    .budgetrow{{margin:14px 0}}.budgetmeta{{display:flex;justify-content:space-between;gap:8px;font-size:13px;margin-bottom:6px}}.track{{height:8px;background:#edf0f5;border-radius:10px;overflow:hidden}}.bar{{height:100%;background:var(--green);border-radius:10px;transition:width .35s ease}}.bar.warning{{background:#e5a331}}.bar.exceeded{{background:var(--red)}}.state-label{{color:var(--muted);font-size:11px}}
    .empty{{color:var(--muted);font-size:13px;padding:7px 0}}.section-gap{{margin-top:16px}}.tablehead{{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:10px}}.tablehead .buttons{{margin:0}}
    .tablewrap{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{text-align:left;border-bottom:1px solid var(--line);padding:11px 8px;white-space:nowrap}}th{{font-weight:550;color:var(--muted)}}td.desc{{max-width:240px;overflow:hidden;text-overflow:ellipsis}}.action-cell .buttons{{margin:0;gap:5px}}.kind{{font-size:12px;padding:4px 8px;border-radius:20px;background:#f0f3f7}}.kind.income{{background:#e9f7f2}}.kind.expense{{background:#fff0f1}}.amount{{font-weight:650}}
    .tab-panel[hidden]{{display:none}}
    .filterbar{{display:grid;grid-template-columns:minmax(180px,2fr) repeat(3,minmax(130px,1fr));gap:9px;margin:0 0 13px}}
    .filterbar input,.filterbar select{{min-width:0;border:1px solid var(--line);border-radius:9px;padding:9px 10px;background:var(--input);color:var(--ink)}}
    .filterbar input:focus,.filterbar select:focus{{outline:2px solid var(--accent);outline-offset:1px}}
    .cashflow-panel{{overflow:hidden}}.chart-legend{{display:flex;gap:16px;flex-wrap:wrap;margin:-3px 0 10px;color:var(--muted);font-size:12px}}
    .chart-legend span{{display:flex;align-items:center;gap:6px}}.legend-dot{{width:9px;height:9px;border-radius:50%;display:inline-block}}
    .income-dot,.income-bar{{background:var(--green)}}.expense-dot,.expense-bar{{background:var(--red)}}
    .cashflow-chart{{display:flex;align-items:stretch;gap:4px;min-height:142px;overflow-x:auto;padding:8px 2px 3px;border-bottom:1px solid var(--line);scrollbar-color:var(--muted) transparent}}
    .cashflow-day{{flex:1 0 18px;min-width:18px;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;gap:5px}}
    .cashflow-bars{{height:112px;width:100%;display:flex;align-items:flex-end;justify-content:center;gap:2px}}
    .cashflow-bar{{display:block;flex:1 1 7px;max-width:10px;min-height:0;border-radius:4px 4px 1px 1px;opacity:.88;transition:height .25s ease}}
    .cashflow-day-label{{font-size:10px;color:var(--muted);line-height:1.2}}.chart-caption{{margin:10px 0 0;color:var(--muted);font-size:12px}}
    .btn:disabled{{cursor:wait;opacity:.6;transform:none}}.msg:empty{{min-height:0;margin:0}}
    h3{{font-size:14px;margin:0 0 9px;color:var(--ink)}}
    tbody tr:hover{{background:var(--soft)}}
    button:focus-visible,a:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
    .export-copy{{color:var(--muted);max-width:680px;margin:0}}.export-panel{{min-height:180px}}
    .pagination{{display:flex;align-items:center;justify-content:flex-end;gap:10px;flex-wrap:wrap;margin-top:14px;color:var(--muted);font-size:12px}}
    .pagination select{{border:1px solid var(--line);border-radius:8px;padding:7px;background:var(--input);color:var(--ink)}}
    .import-mapping-grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:11px;margin-top:12px}}
    .import-mapping-grid label{{display:flex;flex-direction:column;gap:5px;color:var(--muted);font-size:12px}}
    .import-mapping-grid select{{min-width:0;border:1px solid var(--line);border-radius:9px;padding:9px;background:var(--input);color:var(--ink)}}
    .import-row-error{{white-space:normal!important;min-width:160px;color:var(--red)}}
    .import-amount-cell small{{display:block;color:var(--muted);font-weight:400}}
    .force-duplicate{{display:inline-flex;align-items:center;gap:6px;margin-top:6px;color:var(--ink);font-size:11px}}
    .force-duplicate input{{accent-color:var(--accent)}}
    .currency-tools{{display:flex;align-items:center;gap:7px}}
    :root[data-theme="dark"] .icon{{background:#263957;color:#c2d5ff}}
    :root[data-theme="dark"] .track,:root[data-theme="dark"] .kind{{background:#263347}}
    :root[data-theme="dark"] .kind.income{{background:#173a35}}:root[data-theme="dark"] .kind.expense{{background:#402b37}}
    :root[data-theme="dark"] .danger{{background:#402b37}}
    :root[data-theme="dark"] .language-select option{{background:#172436;color:#e7edf5}}
    .sr-only{{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}}
    @media(prefers-reduced-motion:reduce){{*,*::before,*::after{{scroll-behavior:auto!important;transition:none!important}}}}
    @media(max-width:760px){{.cards{{grid-template-columns:1fr}}.grid{{grid-template-columns:1fr}}.top{{padding:14px 16px;flex-wrap:wrap}}main{{margin-top:22px;padding:0 15px 36px}}.welcome{{align-items:start;flex-direction:column}}.month-picker{{width:100%;min-width:0;max-width:320px}}.money{{font-size:23px}}.tablehead{{align-items:flex-start;flex-direction:column}}.filterbar{{grid-template-columns:1fr 1fr}}.import-mapping-grid{{grid-template-columns:1fr 1fr}}.demo-banner{{margin:12px 15px 0;grid-template-columns:1fr}}.onboarding{{align-items:flex-start;flex-direction:column}}.onboarding .buttons{{width:100%}}}}
    @media(max-width:760px){{.cashflow-day{{flex-basis:16px;min-width:16px}}.cashflow-bars{{height:96px}}}}
    @media(max-width:430px){{.tools{{width:100%;justify-content:space-between;flex-wrap:wrap}}.formgrid{{grid-template-columns:1fr}}.wide{{grid-column:auto}}.welcome{{padding:17px}}.cashflow-chart{{gap:3px}}.import-mapping-grid{{grid-template-columns:1fr}}.pagination{{justify-content:center}}.demo-banner{{padding:14px}}.demo-banner .buttons{{width:100%}}}}
  </style>
</head>
<body>
  {drawer}
  <header class="top"><div class="top-brand">
    <button class="menu-toggle" id="drawer-toggle" type="button" aria-controls="app-drawer" aria-expanded="false" aria-label="{text("drawer_open", language)}">☰</button>
    <div class="brand-lockup"><img class="brand-mark" src="/brand.svg" alt="" aria-hidden="true"><div class="brand">Qarzhy<em> KZ</em></div></div></div><div class="tools">
    {demo_header_link}
    <label class="language-label" for="language">{text("language", language)}</label>
    <button class="theme-toggle" id="theme-toggle" type="button" aria-pressed="false"></button>
    <select class="language-select" id="language" aria-label="{text("language", language)}">{_language_options(language)}</select>
  </div></header>
  {demo_banner}
  <main>
    <section class="welcome"><div><h1>{text("title", language)}</h1><div class="subtitle">{text("subtitle", language)}</div></div>
      <div class="month-picker" role="group" aria-label="{text("select_month", language)}">
        <label class="sr-only" for="month-number">{text("date_month", language)}</label>
        <select id="month-number" aria-label="{text("date_month", language)}">
          <option value=""></option>{month_options}</select>
        <label class="sr-only" for="month-year">{text("date_year", language)}</label>
        <select id="month-year" aria-label="{text("date_year", language)}">
          <option value=""></option>{month_year_options}</select>
      </div><input id="month" type="hidden"></section>
    <div id="global-message" class="msg" role="alert" aria-live="assertive"></div>
    {overview_tab}{transactions_tab}{budgets_tab}{export_tab}{settings_tab}{import_tab}{guide_tab}{about_tab}
  </main>
  <script>
    const incomeCategories={json.dumps(sorted(income_categories), ensure_ascii=False)};
    const expenseCategories={json.dumps(sorted(expense_categories), ensure_ascii=False)};
    const hasTransactions={json.dumps(has_transactions)};
    const hasSummary={json.dumps(has_summary)};
    const hasBudgets={json.dumps(has_budgets)};
    const hasCurrency={json.dumps(has_currency)};
    const hasImport={json.dumps(has_import)};
    const hasTemplates={json.dumps(has_import)};
    const hasCenterAnalytics={json.dumps(has_center_analytics)};
    const hasDelete={json.dumps(has_delete)};
    const hasEdit={json.dumps(has_edit)};
    const hasRepeat={json.dumps(has_repeat)};
    const hasActions=hasDelete||hasEdit||hasRepeat;
    const hasTrends={json.dumps(has_trends)};
    const demoMode={json.dumps(demo_mode)};
    const labels={json.dumps(translations, ensure_ascii=False)};
    const language={json.dumps(language)};
    const currencyMinorUnits={json.dumps(CURRENCY_MINOR_UNITS)};
    const initialRates={json.dumps(translations["exchange_rates"])};
    const allCurrencies={json.dumps(list(CURRENCY_MINOR_UNITS))};
    const $=id=>document.getElementById(id);
    function updateRequiredFieldValidity(field){{
      field.setCustomValidity(field.required&&field.validity.valueMissing?labels.required_field:'');
    }}
    function refreshRequiredFieldValidity(root=document){{
      root.querySelectorAll('input:not([type="hidden"]),select').forEach(updateRequiredFieldValidity);
    }}
    function localizeRequiredFieldValidation(root=document){{
      root.querySelectorAll('input:not([type="hidden"]),select').forEach(field=>{{
        if(field.dataset.localizedRequiredValidation)return;
        field.dataset.localizedRequiredValidation='true';
        const update=()=>updateRequiredFieldValidity(field);
        field.addEventListener('input',update);
        field.addEventListener('change',update);
      }});
      refreshRequiredFieldValidity(root);
    }}
    localizeRequiredFieldValidation();
    let editingId=null;
    let currentTransactions=[];
    let currentCostCenters=[];
    let importCsvRows=[];
    let importRows=[];
    let importPreview=[];
    let currentRates={{...initialRates}};
    let displayCurrency=localStorage.getItem('qarzhy-display-currency')||'KZT';
    if(!currentRates[displayCurrency])displayCurrency='KZT';
    let currentPage=1;let currentPages=1;let currentTotal=0;let pageSize=50;let searchTimer=null;
    const locale=language==='kk'?'kk-KZ':language==='en'?'en-KZ':'ru-KZ';
    const money=(tiyn,currency=displayCurrency)=>{{
      const rate=Number(currentRates[currency]||1);
      return new Intl.NumberFormat(locale,{{style:'currency',currency}}).format((tiyn/100)/rate);
    }};
    const originalMoney=(minor,currency)=>new Intl.NumberFormat(locale,{{style:'currency',currency}})
      .format(minor/(10**(currencyMinorUnits[currency]||2)));
    function formattedDate(value){{
      const [year,number,day]=String(value||'').split('-').map(Number);
      if(!year||!number||!day)return value||'—';
      return new Intl.DateTimeFormat(locale,{{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}})
        .format(new Date(Date.UTC(year,number-1,day)));
    }}
    const today=new Date();const localToday=new Date(today.getTime()-today.getTimezoneOffset()*60000).toISOString();
    const month=$('month');const monthNumber=$('month-number');const monthYear=$('month-year');
    function setMonth(value){{
      const [year,number]=String(value||'').split('-');
      monthYear.value=year||'';monthNumber.value=number||'';month.value=year&&number?`${{year}}-${{number}}`:'';
    }}
    function syncMonth(){{
      const number=monthNumber.value;const year=monthYear.value;
      month.value=number&&year?`${{year}}-${{number}}`:'';
    }}
    setMonth(localToday.slice(0,7));
    const occurredOn=$('occurred_on');const occurredDay=$('occurred-day');
    const occurredMonth=$('occurred-month');const occurredYear=$('occurred-year');
    function syncOccurredOn(){{
      const day=Number(occurredDay.value);const number=Number(occurredMonth.value);
      const year=Number(occurredYear.value);const complete=Boolean(occurredDay.value&&occurredMonth.value&&occurredYear.value);
      const parsed=complete?new Date(Date.UTC(year,number-1,day)):null;
      const valid=!complete||(parsed.getUTCFullYear()===year&&parsed.getUTCMonth()===number-1&&parsed.getUTCDate()===day);
      occurredDay.setCustomValidity(!occurredDay.value?labels.required_field:complete&&!valid?labels.date_invalid:'');
      occurredMonth.setCustomValidity(occurredMonth.value?'':labels.required_field);
      occurredYear.setCustomValidity(occurredYear.value?'':labels.required_field);
      occurredOn.value=valid&&complete?`${{year}}-${{String(number).padStart(2,'0')}}-${{String(day).padStart(2,'0')}}`:'';
    }}
    function setOccurredOn(value){{
      const match=/^(\\d{{4}})-(\\d{{2}})-(\\d{{2}})$/.exec(String(value||''));
      occurredYear.value=match?match[1]:'';
      occurredMonth.value=match?match[2]:'';
      occurredDay.value=match?String(Number(match[3])):'';
      syncOccurredOn();
    }}
    setOccurredOn(localToday.slice(0,10));
    const savedLanguage=localStorage.getItem('qarzhy-language');
    if(!new URLSearchParams(location.search).has('lang')&&savedLanguage&&savedLanguage!==language){{
      const url=new URL(location.href);url.searchParams.set('lang',savedLanguage);location.replace(url);
    }}
    $('language').addEventListener('change',event=>{{
      localStorage.setItem('qarzhy-language',event.target.value);
      const url=new URL(location.href);url.searchParams.set('lang',event.target.value);location.href=url;
    }});
    const themeButton=$('theme-toggle');
    function updateThemeButton(){{
      const isDark=document.documentElement.dataset.theme==='dark';
      themeButton.textContent=isDark?labels.theme_light:labels.theme_dark;
      themeButton.setAttribute('aria-pressed',String(isDark));
    }}
    const preferredTheme=localStorage.getItem('qarzhy-theme');
    if(preferredTheme==='dark'||preferredTheme==='light')document.documentElement.dataset.theme=preferredTheme;
    updateThemeButton();
    themeButton.addEventListener('click',()=>{{
      const nextTheme=document.documentElement.dataset.theme==='dark'?'light':'dark';
      document.documentElement.dataset.theme=nextTheme;
      localStorage.setItem('qarzhy-theme',nextTheme);
      updateThemeButton();
    }});
    const drawerLinks=[...document.querySelectorAll('[data-drawer-target]')];
    function activateTab(key){{
      drawerLinks.forEach(link=>{{
        if(link.dataset.drawerTarget===key)link.setAttribute('aria-current','page');
        else link.removeAttribute('aria-current');
      }});
      document.querySelectorAll('[data-tab-panel]').forEach(panel=>{{
        panel.hidden=panel.dataset.tabPanel!==key;
      }});
      localStorage.setItem('qarzhy-active-tab',key);
    }}
    const drawer=$('app-drawer');
    const drawerToggle=$('drawer-toggle');
    const drawerOverlay=$('drawer-overlay');
    const drawerBackground=[...document.querySelectorAll('body > header,body > main,body > .demo-banner')];
    let focusBeforeDrawer=null;
    function setDrawerOpen(open){{
      if(open)focusBeforeDrawer=document.activeElement;
      drawer.hidden=!open;drawerOverlay.hidden=!open;
      drawerBackground.forEach(section=>{{
        section.inert=open;
        if(open)section.setAttribute('aria-hidden','true');
        else section.removeAttribute('aria-hidden');
      }});
      drawerToggle.setAttribute('aria-expanded',String(open));
      if(open){{
        (drawer.querySelector('[aria-current="page"]')||drawer.querySelector('button'))?.focus();
      }}else if(focusBeforeDrawer)focusBeforeDrawer.focus();
    }}
    drawerToggle.addEventListener('click',()=>setDrawerOpen(drawer.hidden));
    $('drawer-close').addEventListener('click',()=>setDrawerOpen(false));
    drawerOverlay.addEventListener('click',()=>setDrawerOpen(false));
    drawer.addEventListener('click',event=>{{
      const target=event.target.closest('[data-drawer-target]');
      if(!target)return;
      activateTab(target.dataset.drawerTarget);
      setDrawerOpen(false);
    }});
    drawer.addEventListener('keydown',event=>{{
      if(event.key!=='Tab')return;
      const focusable=[...drawer.querySelectorAll('button:not([disabled]),a[href],select,input')];
      if(!focusable.length)return;
      if(event.shiftKey&&document.activeElement===focusable[0]){{
        event.preventDefault();focusable[focusable.length-1].focus();
      }}else if(!event.shiftKey&&document.activeElement===focusable[focusable.length-1]){{
        event.preventDefault();focusable[0].focus();
      }}
    }});
    document.addEventListener('keydown',event=>{{
      if(event.key==='Escape'&&!drawer.hidden)setDrawerOpen(false);
    }});
    if($('onboarding-add'))$('onboarding-add').addEventListener('click',()=>activateTab('transactions'));
    if(demoMode)$('demo-reset').addEventListener('click',async()=>{{
      if(!confirm(labels.demo_reset_confirm))return;
      const message=$('demo-reset-message');message.textContent='';
      try{{
        await request('/api/demo/reset',{{method:'POST',
          headers:{{'Content-Type':'application/json'}},body:'{{}}'}});
        message.textContent=labels.demo_reset_done;
        await refresh();
      }}catch(error){{message.textContent=error.message}}
    }});
    const savedTab=localStorage.getItem('qarzhy-active-tab')||'overview';
    let startingSection=localStorage.getItem('qarzhy-start-section')||'last';
    if(startingSection!=='last'&&!drawerLinks.some(link=>link.dataset.drawerTarget===startingSection))startingSection='last';
    if($('starting-section')){{
      $('starting-section').value=startingSection;
      $('starting-section').addEventListener('change',()=>{{
        startingSection=$('starting-section').value;
        localStorage.setItem('qarzhy-start-section',startingSection);
        $('settings-message').textContent=labels.settings_saved;
      }});
    }}
    const initialTab=startingSection==='last'?savedTab:startingSection;
    activateTab(drawerLinks.some(link=>link.dataset.drawerTarget===initialTab)?initialTab:'overview');
    if($('compact-mode')){{
      const compactEnabled=localStorage.getItem('qarzhy-compact-mode')==='true';
      $('compact-mode').checked=compactEnabled;
      document.body.classList.toggle('compact',compactEnabled);
      $('compact-mode').addEventListener('change',()=>{{
        document.body.classList.toggle('compact',$('compact-mode').checked);
        localStorage.setItem('qarzhy-compact-mode',String($('compact-mode').checked));
        $('settings-message').textContent=labels.settings_saved;
      }});
    }}
    if($('display-currency'))$('display-currency').value=displayCurrency;
    function safe(value){{const el=document.createElement('span');el.textContent=value??'';return el.innerHTML}}
    function categoryName(value){{return labels.categories[value]||value}}
    function centerName(value){{return labels.cost_centers[value]||value}}
    function transactionDescription(value){{return demoMode?(labels.demo_descriptions[value]||value):value}}
    function updateCostCenters(centers){{
      currentCostCenters=centers;
      for(const [id,includeAll] of [['cost-center',false],['budget-cost-center',false],['transaction-center',true]]){{
        const select=$(id);if(!select)continue;
        const selected=select.value;
        const first=includeAll?`<option value="">${{labels.all_centers}}</option>`:'';
        select.innerHTML=first+centers.map(center=>`<option value="${{center.id}}">${{safe(centerName(center.name))}}</option>`).join('');
        if(centers.some(center=>String(center.id)===selected))select.value=selected;
      }}
    }}
    function updateTransactionCategories(){{
      const select=$('transaction-category');if(!select)return;
      const selected=select.value;
      const categories=Object.keys(labels.categories).sort();
      select.innerHTML=`<option value="">${{labels.all_categories}}</option>`+
        categories.map(value=>`<option value="${{safe(value)}}">${{safe(categoryName(value))}}</option>`).join('');
      if(categories.includes(selected))select.value=selected;
    }}
    function renderPagination(info){{
      currentPage=info.page||1;currentPages=info.pages||1;currentTotal=info.total||0;
      pageSize=info.page_size||pageSize;
      if($('page-size'))$('page-size').value=String(pageSize);
      renderTransactions();
    }}
    function updateTransactionCurrency(loadSavedRate=true){{
      if(!$('transaction-currency'))return;
      const code=$('transaction-currency').value;
      const isBase=code==='KZT';
      $('transaction-rate-field').hidden=isBase;
      $('transaction-rate').required=!isBase;
      $('amount-label').textContent=`${{labels.amount.split(',')[0]}} (${{code}})`;
      if(isBase) $('transaction-rate').value='1';
      else if(loadSavedRate) $('transaction-rate').value=currentRates[code]||'';
      updateRequiredFieldValidity($('transaction-rate'));
    }}
    function updateExchangeRateList(){{
      if(!$('exchange-rate-list'))return;
      const rows=Object.entries(currentRates).sort(([a],[b])=>a==='KZT'?-1:b==='KZT'?1:a.localeCompare(b));
      $('exchange-rate-list').innerHTML=`<table><thead><tr><th>${{labels.currency}}</th><th>${{labels.fx_rate}}</th></tr></thead>
        <tbody>${{rows.map(([code,rate])=>`<tr><td>${{safe(code)}}</td><td>${{safe(String(rate))}}</td></tr>`).join('')}}</tbody></table>`;
      const select=$('display-currency');
      if(select){{
        const selected=displayCurrency;
        select.innerHTML=rows.map(([code])=>`<option value="${{safe(code)}}">${{safe(code)}}</option>`).join('');
        select.value=rows.some(([code])=>code===selected)?selected:'KZT';
      }}
    }}
    function renderTransactions(){{
      $('transactions').innerHTML=currentTransactions.length?currentTransactions.map(row=>{{
        const description=transactionDescription(row.description);
        return `<tr>
        <td>${{safe(formattedDate(row.occurred_on))}}</td><td><span class="kind ${{row.kind}}">${{row.kind==='income'?labels.income_kind:labels.expense_kind}}</span></td>
        <td>${{safe(categoryName(row.category))}}</td><td>${{safe(centerName(row.cost_center))}}</td>
        <td class="desc" title="${{safe(description)}}">${{safe(description||'—')}}</td>
        <td class="amount ${{row.kind}} import-amount-cell">${{row.kind==='income'?'+':'−'}}${{originalMoney(row.original_amount_minor,row.original_currency)}}
          <small>${{money(row.amount_tiyn,'KZT')}} · ${{row.fx_rate}} KZT/${{row.original_currency}}</small></td>
        ${{hasActions?`<td class="action-cell"><div class="buttons">
          ${{hasRepeat?`<button class="btn secondary" data-repeat="${{row.id}}">${{labels.repeat}}</button>`:''}}
          ${{hasEdit?`<button class="btn secondary" data-edit="${{row.id}}">${{labels.edit}}</button>`:''}}
          ${{hasDelete?`<button class="btn danger" data-delete="${{row.id}}">${{labels.delete}}</button>`:''}}
        </div></td>`:''}}</tr>`;
      }}).join('')
        :`<tr><td colspan="${{hasActions?7:6}}" class="empty">${{currentTotal?labels.no_matches:labels.no_transactions}}</td></tr>`;
      const report=labels.page_report.replace('{{page}}',String(currentPage))
        .replace('{{pages}}',String(currentPages)).replace('{{total}}',String(currentTotal));
      if($('page-report'))$('page-report').textContent=report;
      if($('page-previous'))$('page-previous').disabled=currentPage<=1;
      if($('page-next'))$('page-next').disabled=currentPage>=currentPages;
    }}
    function renderCenterSummary(rows){{
      const maxFact=Math.max(1,...rows.map(row=>row.fact));
      const content=rows.length?`<table><thead><tr><th>${{labels.cost_center}}</th>
        <th>${{labels.plan}}</th><th>${{labels.fact}}</th><th>${{labels.variance}}</th></tr></thead>
        <tbody>${{rows.map(row=>`<tr><td>${{safe(centerName(row.cost_center))}}</td>
        <td>${{money(row.plan)}}</td><td><div>${{money(row.fact)}}</div><div class="track">
        <div class="bar" style="width:${{Math.max(3,Math.round(row.fact/maxFact*100))}}%"></div></div></td>
        <td class="${{row.variance>0?'expense':'income'}}">${{row.variance>0?'+':''}}${{money(row.variance)}}</td></tr>`).join('')}}</tbody></table>`
        :`<div class="empty">${{labels.plan_fact_empty}}</div>`;
      for(const id of ['cost-center-summary','budget-center-summary']){{
        if($(id))$(id).innerHTML=content;
      }}
    }}
    function renderCashflow(rows){{
      const chart=$('cashflow-chart');
      if(!chart)return;
      const caption=$('cashflow-summary');
      if(!rows.length){{
        chart.innerHTML='';
        chart.setAttribute('aria-label',labels.cashflow_empty);
        caption.textContent=labels.cashflow_empty;
        return;
      }}
      const byDate=new Map(rows.map(row=>[row.date,row]));
      const [year,monthNumber]=month.value.split('-').map(Number);
      const daysInMonth=new Date(year,monthNumber,0).getDate();
      const maxValue=Math.max(1,...rows.flatMap(row=>[row.income,row.expense]));
      const totals=rows.reduce((sum,row)=>({{
        income:sum.income+row.income,expense:sum.expense+row.expense
      }}),{{income:0,expense:0}});
      const height=value=>value?Math.max(3,Math.round(value/maxValue*100)):0;
      chart.innerHTML=Array.from({{length:daysInMonth}},(_,index)=>{{
        const day=String(index+1).padStart(2,'0');
        const date=`${{month.value}}-${{day}}`;
        const row=byDate.get(date)||{{income:0,expense:0}};
        return `<div class="cashflow-day" title="${{safe(date)}} · ${{labels.income}}: ${{money(row.income)}} · ${{labels.expense}}: ${{money(row.expense)}}">
          <div class="cashflow-bars" aria-hidden="true">
            <span class="cashflow-bar income-bar" style="height:${{height(row.income)}}%"></span>
            <span class="cashflow-bar expense-bar" style="height:${{height(row.expense)}}%"></span>
          </div><span class="cashflow-day-label">${{index+1}}</span></div>`;
      }}).join('');
      const summary=`${{labels.income}}: ${{money(totals.income)}} · ${{labels.expense}}: ${{money(totals.expense)}}`;
      chart.setAttribute('aria-label',`${{labels.cashflow_title}}, ${{month.value}}. ${{summary}}`);
      caption.textContent=summary;
    }}
    async function request(url,options={{}}){{
      const headers=new Headers(options.headers||{{}});headers.set('X-Language',language);
      const response=await fetch(url,{{...options,headers}});let body={{}};
      try{{body=await response.json()}}catch{{}}
      if(!response.ok)throw new Error(body.error||labels.request_failed);return body;
    }}
    const importFields=[
      ['occurred_on',labels.import_date,true,['date','дата','дата операции','дата и время','posting date','transaction date','operation date']],
      ['kind',labels.import_type,true,['type','тип','тип операции','вид операции','operation type','transaction type','direction','приход/расход']],
      ['amount',labels.import_amount,true,['amount','сумма','сумма операции','сумма транзакции','transaction amount','operation amount']],
      ['description',labels.import_description,false,['description','описание','назначение','назначение платежа','комментарий','детали','details','note','memo']],
      ['category',labels.import_category,false,['category','категория','статья']],
      ['currency',labels.import_currency,false,['currency','валюта','код валюты']],
      ['fx_rate',labels.import_fx_rate,false,['rate','курс','курс к тенге','kzt rate']],
      ['cost_center_id',labels.import_center,false,['cost center','центр затрат','подразделение']],
      ['external_reference',labels.import_reference,false,['reference','id','номер операции','transaction id','operation id','rrn']]
    ];
    function normalizeHeader(value){{return String(value).normalize('NFKC').toLocaleLowerCase()
      .replace(/[^a-zа-яё0-9]+/g,'')}}
    function detectDelimiter(line){{
      let quote=false;const counts={{',':0,';':0,'\\t':0}};
      for(let index=0;index<line.length;index++){{
        const char=line[index];
        if(char==='"'&&line[index+1]==='"'){{index++;continue}}
        if(char==='"'){{quote=!quote;continue}}
        if(!quote&&Object.prototype.hasOwnProperty.call(counts,char))counts[char]++;
      }}
      return Object.entries(counts).sort((a,b)=>b[1]-a[1])[0][0];
    }}
    function parseCsv(value){{
      const source=value.replace(/^\\uFEFF/,'');const firstLine=source.split(/\\r?\\n/,1)[0];
      const delimiter=detectDelimiter(firstLine);const rows=[];let row=[];let cell='';let quoted=false;
      for(let index=0;index<source.length;index++){{
        const char=source[index];
        if(quoted&&char==='"'&&source[index+1]==='"'){{cell+='"';index++;continue}}
        if(char==='"'){{quoted=!quoted;continue}}
        if(!quoted&&char===delimiter){{row.push(cell);cell='';continue}}
        if(!quoted&&(char==='\\n'||char==='\\r')){{
          if(char==='\\r'&&source[index+1]==='\\n')index++;
          row.push(cell);cell='';if(row.some(part=>part.trim()))rows.push(row);row=[];continue;
        }}
        cell+=char;
      }}
      if(quoted)throw new Error(labels.import_error+': CSV');
      if(cell.length||row.length){{row.push(cell);if(row.some(part=>part.trim()))rows.push(row)}}
      return rows;
    }}
    function buildImportMappings(headers){{
      const profile=$('import-profile').value;
      const profileAliases={{
        kaspi:{{occurred_on:['дата/время','operation date'],kind:['тип транзакции'],description:['описание операции']}},
        freedom:{{occurred_on:['дата операции'],kind:['тип операции'],description:['назначение платежа','details of operation']}}
      }}[profile]||{{}};
      const headerKeys=headers.map(normalizeHeader);
      $('import-columns').innerHTML=importFields.map(([key,label,required,aliases])=>{{
        const extended=[...aliases,...(profileAliases[key]||[])].map(normalizeHeader);
        const detected=headerKeys.findIndex(header=>extended.some(alias=>header.includes(alias)||alias.includes(header)));
        const options=`<option value="">${{safe(labels.select_mapping)}}</option>`+headers.map((header,index)=>
          `<option value="${{index}}" ${{index===detected?'selected':''}}>${{safe(header||labels.import_column_fallback.replace('{{number}}',String(index+1)))}}</option>`).join('');
        return `<label>${{safe(label)}}${{required?' · *':''}}<select data-import-field="${{key}}" ${{required?'required':''}}>${{options}}</select></label>`;
      }}).join('');
      localizeRequiredFieldValidation($('import-columns'));
    }}
    function normalizeImportKind(value,amount){{
      const normalized=String(value||'').trim().toLocaleLowerCase();
      if(/income|credit|приход|поступлен|зачислен|кіріс/.test(normalized))return 'income';
      if(/expense|debit|расход|списан|оплат|шығыс/.test(normalized))return 'expense';
      const amountText=String(amount||'').trim().replace(/[−–]/g,'-');
      if(amountText.startsWith('-'))return 'expense';
      if(amountText.startsWith('+'))return 'income';
      return '';
    }}
    function normalizeImportCategory(value){{
      const candidate=String(value||'').trim().toLocaleLowerCase();
      return Object.keys(labels.categories).find(key=>key.toLocaleLowerCase()===candidate||
        String(labels.categories[key]).toLocaleLowerCase()===candidate)||String(value||'Другое').trim();
    }}
    function buildImportRecords(csvRows){{
      const dataRows=csvRows.slice(1);
      return dataRows.map(row=>{{
        const values=Object.fromEntries([...document.querySelectorAll('[data-import-field]')].map(select=>{{
          const index=select.value===''?-1:Number(select.value);
          return [select.dataset.importField,index<0?'':String(row[index]??'').trim()];
        }}));
        const rawAmount=values.amount.replace(/[−–]/g,'-').trim();
        const amount=rawAmount.replace(/^[+-]/,'');
        let costCenterId=null;
        if(values.cost_center_id){{
          const center=currentCostCenters.find(item=>item.name.toLocaleLowerCase()===values.cost_center_id.toLocaleLowerCase()||
            centerName(item.name).toLocaleLowerCase()===values.cost_center_id.toLocaleLowerCase());
          costCenterId=center?center.id:-1;
        }}
        return {{
          occurred_on:values.occurred_on,
          kind:normalizeImportKind(values.kind,rawAmount),
          amount,
          category:normalizeImportCategory(values.category||'Другое'),
          description:values.description,
          currency:(values.currency||'KZT').toUpperCase(),
          fx_rate:values.fx_rate,
          cost_center_id:costCenterId,
          external_reference:values.external_reference,
          force_duplicate:false
        }};
      }});
    }}
    function updateImportSelection(){{
      const selected=[...document.querySelectorAll('[data-import-select]:checked')].length;
      if($('import-selected-count'))$('import-selected-count').textContent=`${{labels.import_selected}}: ${{selected}}`;
      if($('import-commit'))$('import-commit').disabled=selected===0;
    }}
    function renderImportPreview(result){{
      importPreview=result.rows||[];
      const body=$('import-rows');
      body.innerHTML=importPreview.map((row,index)=>{{
        const ready=row.valid&&!row.duplicate;const error=(row.errors||[]).join('; ');
        return `<tr><td><label><input type="checkbox" data-import-select="${{index}}" ${{ready?'checked':''}} ${{row.valid?'':'disabled'}} aria-label="${{labels.import_selected}}"> ${{row.row}}</label></td>
          <td>${{row.valid?(row.duplicate?labels.import_duplicate:labels.import_valid):labels.import_error}}</td>
          <td>${{safe(row.occurred_on?formattedDate(row.occurred_on):'—')}}</td><td>${{safe(row.kind==='income'?labels.income_kind:row.kind==='expense'?labels.expense_kind:'—')}}</td>
          <td>${{row.valid?safe(originalMoney(row.original_amount_minor,row.original_currency)):'—'}}</td>
          <td>${{safe(row.category?categoryName(row.category):'—')}}</td>
          <td class="import-row-error">${{safe(error|| (row.duplicate?labels.import_duplicate:''))}}
            ${{row.duplicate&&row.valid?`<label class="force-duplicate"><input type="checkbox" data-import-force="${{index}}">${{labels.import_force_duplicate}}</label>`:''}}</td></tr>`;
      }}).join('');
      $('import-preview-summary').textContent=`${{labels.import_valid}}: ${{result.valid}} · ${{labels.import_duplicates}}: ${{result.duplicates}} · ${{labels.import_errors}}: ${{result.errors}}`;
      $('import-result').textContent='';
      body.onchange=updateImportSelection;
      updateImportSelection();
    }}
    function showError(error){{
      const message=error&&typeof error.message==='string'?error.message:labels.request_failed;
      if($('global-message'))$('global-message').textContent=message||labels.request_failed;
    }}
    let currentTemplates=[];
    function renderTemplates(templates){{
      currentTemplates=templates||[];
      const select=$('template-select');if(!select)return;
      select.innerHTML=`<option value="">${{safe(labels.template_select)}}</option>`+
        currentTemplates.map(item=>`<option value="${{item.id}}">${{safe(item.name)}}</option>`).join('');
      $('template-empty').hidden=currentTemplates.length>0;
      $('template-apply').disabled=true;$('template-delete').disabled=true;
    }}
    async function loadTemplates(){{
      if(!hasTemplates)return;
      const result=await request('/api/templates');
      renderTemplates(result.templates||[]);
    }}
    function applyTemplate(template){{
      clearEditing();
      $('kind').value=template.kind;updateCategories();
      $('category').value=template.category;
      $('cost-center').value=String(template.cost_center_id);
      if($('transaction-currency'))$('transaction-currency').value=template.original_currency;
      if($('transaction-rate'))$('transaction-rate').value=template.fx_rate;
      updateTransactionCurrency(false);
      const digits=currencyMinorUnits[template.original_currency]||2;
      $('amount').value=(template.original_amount_minor/(10**digits)).toFixed(digits);
      updateRequiredFieldValidity($('amount'));
      $('description').value=template.description;
    }}
    if(hasTemplates){{
      $('template-select').addEventListener('change',()=>{{
        const selected=$('template-select').value!=='';
        $('template-apply').disabled=!selected;$('template-delete').disabled=!selected;
      }});
      $('template-apply').addEventListener('click',()=>{{
        const template=currentTemplates.find(item=>String(item.id)===$('template-select').value);
        if(!template)return;
        applyTemplate(template);activateTab('transactions');
        $('template-message').textContent='';
      }});
      $('template-save').addEventListener('click',async()=>{{
        const message=$('template-message');message.textContent='';
        const operation={{kind:$('kind').value,amount:$('amount').value,category:$('category').value,
          occurred_on:occurredOn.value,description:$('description').value,
          cost_center_id:Number($('cost-center').value),
          ...(hasCurrency?{{currency:$('transaction-currency').value,fx_rate:$('transaction-rate').value}}:{{}})}};
        try{{
          await request('/api/templates',{{method:'POST',headers:{{'Content-Type':'application/json'}},
            body:JSON.stringify({{name:$('template-name').value,operation}})}});
          $('template-name').value='';message.textContent=labels.template_saved;
          await loadTemplates();
        }}catch(error){{message.textContent=error.message}}
      }});
      $('template-delete').addEventListener('click',async()=>{{
        const id=$('template-select').value;if(!id||!confirm(labels.template_delete_confirm))return;
        const message=$('template-message');message.textContent='';
        try{{
          await request('/api/templates/'+id,{{method:'DELETE'}});
          message.textContent=labels.template_deleted;await loadTemplates();
        }}catch(error){{message.textContent=error.message}}
      }});
    }}
    function notifyDashboardChanged(){{currentPage=1;window.dispatchEvent(new CustomEvent('qarzhy:refresh'))}}
    async function refresh(){{
      if(!hasTransactions)return;
      const params=new URLSearchParams({{month:month.value,page:String(currentPage),page_size:String(pageSize)}});
      if($('transaction-search')&&$('transaction-search').value.trim())params.set('search',$('transaction-search').value.trim());
      if($('transaction-type')&&$('transaction-type').value)params.set('kind',$('transaction-type').value);
      if($('transaction-category')&&$('transaction-category').value)params.set('category',$('transaction-category').value);
      if($('transaction-center')&&$('transaction-center').value)params.set('cost_center_id',$('transaction-center').value);
      const data=await request('/api/dashboard?'+params.toString());
      if($('global-message'))$('global-message').textContent='';
      if($('onboarding-empty'))$('onboarding-empty').hidden=Number(data.total_transaction_count)>0;
      updateCostCenters(data.cost_centers);
      currentTransactions=data.transactions;
      currentRates=Object.fromEntries((data.exchange_rates||[]).map(row=>[row.currency,row.kzt_per_unit]));
      if(!currentRates[displayCurrency])displayCurrency='KZT';
      if($('display-currency'))$('display-currency').value=displayCurrency;
      updateExchangeRateList();
      if(data.transaction_page)renderPagination(data.transaction_page);
      updateTransactionCategories();
      if(hasSummary){{
        $('income').textContent=money(data.income);$('expense').textContent=money(data.expense);
        $('balance').textContent=money(data.balance);$('balance').className='money '+(data.balance<0?'expense':'income');
        renderCashflow(data.daily_flow||[]);
        $('category-breakdown').innerHTML=data.categories.length?data.categories.map(row=>`<div class="budgetrow">
          <div class="budgetmeta"><strong>${{safe(categoryName(row.category))}}</strong><span>${{money(row.spent)}}</span></div>
          <div class="track"><div class="bar" style="width:${{Math.max(3,Math.round(row.spent/Math.max(1,...data.categories.map(item=>item.spent))*100))}}%"></div></div>
        </div>`).join(''):'<div class="empty">'+safe(labels.no_categories)+'</div>';
      }}
      if(hasTrends){{
        const previous=data.previous_expense||0;const change=previous?((data.expense-previous)/previous*100):null;
        $('trend').textContent=change===null?labels.no_previous_month:`${{change>0?'+':''}}${{change.toFixed(1)}}%`;
        $('trend').className='money '+(change>0?'expense':'income');
        $('trend-note').textContent=previous?`${{labels.last_month}}: ${{money(previous)}}`:labels.comparison_hint;
      }}
      if(hasCenterAnalytics)renderCenterSummary(data.cost_center_summary);
      renderTransactions();
      if(hasBudgets){{
        $('budgets').innerHTML=data.budgets.length?data.budgets.map(item=>`<div class="budgetrow">
          <div class="budgetmeta"><strong>${{safe(centerName(item.cost_center))}} · ${{safe(categoryName(item.category))}}</strong>
          <span>${{money(item.spent)}} / ${{money(item.limit)}}</span></div>
          <div class="track"><div class="bar ${{item.status}}" style="width:${{item.progress}}%"></div></div>
          <div class="state-label">${{labels['budget_'+item.status]}}</div></div>`).join('')
          :'<div class="empty">'+safe(labels.budget_empty)+'</div>';
        $('plan-fact').innerHTML=data.plan_fact.length?data.plan_fact.map(item=>{{
          const balance=item.has_plan?(item.overrun?`${{labels.overrun}}: ${{money(item.overrun)}}`:money(item.remaining)):labels.no_plan;
          const variance=item.has_plan?money(item.variance):labels.no_plan;
          return `<tr><td>${{safe(categoryName(item.category))}}</td>
            <td>${{safe(centerName(item.cost_center))}}</td>
            <td>${{item.has_plan?money(item.plan):'—'}}</td><td>${{money(item.fact)}}</td>
            <td class="${{item.overrun?'expense':'income'}}">${{balance}}</td>
            <td class="${{item.variance>0?'expense':'income'}}">${{item.variance>0?'+':''}}${{variance}}</td></tr>`;
        }}).join(''):`<tr><td colspan="6" class="empty">${{labels.plan_fact_empty}}</td></tr>`;
      }}
      if($('export'))$('export').href='/api/export.csv?month='+encodeURIComponent(month.value)+'&lang='+encodeURIComponent(language);
      if($('export-xlsx'))$('export-xlsx').href='/api/export.xlsx?month='+encodeURIComponent(month.value)+'&lang='+encodeURIComponent(language);
    }}
    function updateCategories(){{
      const options=$('kind').value==='income'?incomeCategories:expenseCategories;
      $('category').innerHTML=options.map(value=>`<option value="${{safe(value)}}">${{safe(categoryName(value))}}</option>`).join('');
    }}
    function clearEditing(){{
      editingId=null;$('transaction-form').reset();$('kind').value='expense';updateCategories();
      if($('transaction-currency'))$('transaction-currency').value='KZT';
      if($('transaction-rate'))$('transaction-rate').value='1';
      updateTransactionCurrency();
      refreshRequiredFieldValidity($('transaction-form'));
      setOccurredOn(localToday.slice(0,10));$('transaction-heading').textContent=labels.add_transaction;
      $('transaction-submit').textContent=labels.save;$('cancel-edit').hidden=true;
    }}
    function startEditing(transaction){{
      editingId=transaction.id;$('kind').value=transaction.kind;updateCategories();
      $('category').value=transaction.category;
      $('cost-center').value=transaction.cost_center_id;
      if($('transaction-currency'))$('transaction-currency').value=transaction.original_currency;
      if($('transaction-rate'))$('transaction-rate').value=transaction.fx_rate;
      updateTransactionCurrency(false);
      const digits=currencyMinorUnits[transaction.original_currency]||2;
      $('amount').value=(transaction.original_amount_minor/(10**digits)).toFixed(digits);
      updateRequiredFieldValidity($('amount'));
      setOccurredOn(transaction.occurred_on);$('description').value=transaction.description;
      $('transaction-heading').textContent=labels.editing;$('transaction-submit').textContent=labels.update;
      $('cancel-edit').hidden=false;$('form-message').textContent='';
      $('transaction-form').scrollIntoView({{behavior:'smooth',block:'center'}});
    }}
    function startRepeating(transaction){{
      clearEditing();
      $('kind').value=transaction.kind;updateCategories();
      $('category').value=transaction.category;
      $('cost-center').value=transaction.cost_center_id;
      if($('transaction-currency'))$('transaction-currency').value=transaction.original_currency;
      if($('transaction-rate'))$('transaction-rate').value=transaction.fx_rate;
      updateTransactionCurrency(false);
      const digits=currencyMinorUnits[transaction.original_currency]||2;
      $('amount').value=(transaction.original_amount_minor/(10**digits)).toFixed(digits);
      updateRequiredFieldValidity($('amount'));
      $('description').value=transaction.description;
      $('transaction-heading').textContent=labels.repeat_transaction;
      $('form-message').textContent=labels.repeat_hint;
      setMonth(localToday.slice(0,7));
      activateTab('transactions');
      notifyDashboardChanged();
      $('transaction-form').scrollIntoView({{behavior:'smooth',block:'center'}});
      $('amount').focus();
    }}
    window.addEventListener('qarzhy:refresh',()=>refresh().catch(showError));
    if($('kind'))$('kind').addEventListener('change',updateCategories);
    if($('transaction-currency'))$('transaction-currency').addEventListener('change',()=>updateTransactionCurrency(true));
    for(const id of ['transaction-search','transaction-type','transaction-category','transaction-center']){{
      if($(id))$(id).addEventListener(id==='transaction-search'?'input':'change',()=>{{
        currentPage=1;
        if(id==='transaction-search'){{
          clearTimeout(searchTimer);searchTimer=setTimeout(()=>refresh().catch(showError),250);
        }}else refresh().catch(showError);
      }});
    }}
    month.addEventListener('change',()=>{{currentPage=1;notifyDashboardChanged()}});
    monthNumber.addEventListener('change',()=>{{syncMonth();month.dispatchEvent(new Event('change'))}});
    monthYear.addEventListener('change',()=>{{syncMonth();month.dispatchEvent(new Event('change'))}});
    for(const control of [occurredDay,occurredMonth,occurredYear])control.addEventListener('change',syncOccurredOn);
    if($('page-size'))$('page-size').addEventListener('change',()=>{{
      pageSize=Number($('page-size').value);currentPage=1;refresh().catch(showError);
    }});
    if($('page-previous'))$('page-previous').addEventListener('click',()=>{{
      if(currentPage>1){{currentPage-=1;refresh().catch(showError)}}
    }});
    if($('page-next'))$('page-next').addEventListener('click',()=>{{
      if(currentPage<currentPages){{currentPage+=1;refresh().catch(showError)}}
    }});
    if($('display-currency'))$('display-currency').addEventListener('change',()=>{{
      displayCurrency=$('display-currency').value;
      localStorage.setItem('qarzhy-display-currency',displayCurrency);
      refresh().catch(showError);
    }});
    if(hasTransactions){{
      $('transaction-form').addEventListener('submit',async event=>{{
        event.preventDefault();$('form-message').textContent='';
        const requestMethod=editingId?'PUT':'POST';
        const url=editingId?'/api/transactions/'+editingId:'/api/transactions';
        try{{
          await request(url,{{method:requestMethod,headers:{{'Content-Type':'application/json'}},
            body:JSON.stringify({{kind:$('kind').value,amount:$('amount').value,category:$('category').value,
              occurred_on:$('occurred_on').value,description:$('description').value,
              cost_center_id:Number($('cost-center').value),
              ...(hasCurrency?{{currency:$('transaction-currency').value,fx_rate:$('transaction-rate').value}}:{{}})}})}});
          clearEditing();notifyDashboardChanged();
        }}catch(error){{showError(error)}}
      }});
      $('cancel-edit').addEventListener('click',clearEditing);
    }}
    if(hasBudgets){{
      $('budget-form').addEventListener('submit',async event=>{{
        event.preventDefault();$('budget-message').textContent='';
        try{{
          await request('/api/budgets',{{method:'POST',headers:{{'Content-Type':'application/json'}},
            body:JSON.stringify({{month:month.value,category:$('budget-category').value,
              amount:$('budget-amount').value,cost_center_id:Number($('budget-cost-center').value)}})}});
          $('budget-message').textContent=labels.budget_saved;$('budget-amount').value='';
          updateRequiredFieldValidity($('budget-amount'));notifyDashboardChanged();
        }}catch(error){{$('budget-message').textContent=error.message}}
      }});
      $('copy-previous-budget').addEventListener('click',async()=>{{
        if(!confirm(labels.budget_copy_confirm))return;
        const button=$('copy-previous-budget');
        const message=$('budget-copy-message');
        message.textContent='';
        button.disabled=true;
        try{{
          const result=await request('/api/budgets/copy',{{method:'POST',
            headers:{{'Content-Type':'application/json'}},
            body:JSON.stringify({{month:month.value}})}});
          const parts=[];
          if(result.copied)parts.push(`${{labels.budget_copy_done}}: ${{result.copied}}`);
          if(result.skipped)parts.push(`${{result.skipped}} ${{labels.budget_copy_skipped}}`);
          message.textContent=parts.join(' · ')||labels.budget_copy_none;
          notifyDashboardChanged();
        }}catch(error){{message.textContent=error.message}}
        finally{{button.disabled=false}}
      }});
    }}
    if(hasCurrency){{
      updateTransactionCurrency();
      $('fx-currency').addEventListener('change',()=>{{
        const code=$('fx-currency').value;
        $('fx-rate-setting').value=currentRates[code]|| (code==='KZT'?'1':'');
        updateRequiredFieldValidity($('fx-rate-setting'));
      }});
      $('fx-currency').dispatchEvent(new Event('change'));
      $('fx-rate-form').addEventListener('submit',async event=>{{
        event.preventDefault();$('fx-rate-message').textContent='';
        try{{
          await request('/api/fx-rates',{{method:'POST',headers:{{'Content-Type':'application/json'}},
            body:JSON.stringify({{currency:$('fx-currency').value,rate:$('fx-rate-setting').value}})}});
          $('fx-rate-message').textContent=labels.fx_rate_saved;
          await refresh();
        }}catch(error){{$('fx-rate-message').textContent=error.message}}
      }});
    }}
    if(hasImport){{
      $('import-file').addEventListener('change',async()=>{{
        $('import-preview-message').textContent='';$('import-result').textContent='';
        const file=$('import-file').files[0];
        if(!file)return;
        if(!file.name.toLocaleLowerCase().endsWith('.csv')){{
          $('import-preview-message').textContent=labels.import_csv_only;return;
        }}
        if(file.size>1_048_576){{
          $('import-preview-message').textContent=labels.import_size_limit;return;
        }}
        try{{
          importCsvRows=parseCsv(await file.text());
          if(importCsvRows.length<2)throw new Error(labels.import_no_rows);
          if(importCsvRows.length>501)throw new Error(labels.import_row_limit);
          buildImportMappings(importCsvRows[0]);
          $('import-mappings').hidden=false;
          $('import-preview-summary').textContent='';
          $('import-rows').innerHTML='';
        }}catch(error){{$('import-preview-message').textContent=error.message}}
      }});
      $('import-profile').addEventListener('change',()=>{{
        if(importCsvRows.length)buildImportMappings(importCsvRows[0]);
      }});
      $('import-preview').addEventListener('click',async()=>{{
        $('import-preview-message').textContent='';
        const requiredMissing=[...document.querySelectorAll('[data-import-field][required]')]
          .some(select=>select.value==='');
        if(requiredMissing){{$('import-preview-message').textContent=labels.select_mapping;return}}
        try{{
          importRows=buildImportRecords(importCsvRows);
          const result=await request('/api/import/preview',{{method:'POST',
            headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{records:importRows}})}});
          renderImportPreview(result);
        }}catch(error){{$('import-preview-message').textContent=error.message}}
      }});
      $('import-commit').addEventListener('click',async()=>{{
        const selected=[...document.querySelectorAll('[data-import-select]:checked')]
          .map(input=>Number(input.dataset.importSelect));
        if(!selected.length)return;
        if(!confirm(labels.import_confirm))return;
        const records=selected.map(index=>({{
          ...importRows[index],
          force_duplicate:Boolean(document.querySelector(`[data-import-force="${{index}}"]`)?.checked)
        }}));
        $('import-commit').disabled=true;
        try{{
          const result=await request('/api/import/commit',{{method:'POST',
            headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{records}})}});
          $('import-result').textContent=`${{labels.import_done}} · ${{labels.import_results}}: ${{result.imported}} · ${{labels.import_duplicates}}: ${{result.duplicates.length}} · ${{labels.import_errors}}: ${{result.error_count}}`;
          if(result.errors.length) $('import-preview-message').textContent=result.errors.map(item=>`${{labels.import_row}} ${{item.row}}: ${{item.errors.join('; ')}}`).join(' · ');
          await refresh();
        }}catch(error){{$('import-result').textContent=error.message}}
        finally{{updateImportSelection()}}
      }});
    }}
    let installPrompt=null;
    window.addEventListener('beforeinstallprompt',event=>{{
      event.preventDefault();installPrompt=event;
      if($('pwa-install'))$('pwa-install').hidden=false;
    }});
    if($('pwa-install'))$('pwa-install').addEventListener('click',async()=>{{
      if(!installPrompt)return;
      await installPrompt.prompt();installPrompt=null;$('pwa-install').hidden=true;
    }});
    if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(showError);
    if(hasActions){{
      $('transactions').addEventListener('click',async event=>{{
        const repeatButton=event.target.closest('[data-repeat]');
        if(repeatButton){{
          const transaction=currentTransactions.find(row=>String(row.id)===repeatButton.dataset.repeat);
          if(transaction)startRepeating(transaction);
          return;
        }}
        const editButton=event.target.closest('[data-edit]');
        if(editButton){{
          const transaction=currentTransactions.find(row=>String(row.id)===editButton.dataset.edit);
          if(transaction)startEditing(transaction);
          return;
        }}
        const deleteButton=event.target.closest('[data-delete]');if(!deleteButton)return;
        if(!confirm(labels.confirm_delete))return;
        try{{await request('/api/transactions/'+deleteButton.dataset.delete,{{method:'DELETE'}});notifyDashboardChanged()}}
        catch(error){{showError(error)}}
      }});
    }}
    async function initializeApp(){{
      try{{await refresh();await loadTemplates()}}
      catch(error){{showError(error)}}
    }}
    initializeApp();
  </script>
</body></html>"""
