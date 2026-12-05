import streamlit as st
import pandas as pd
from backend_adapter import (
    get_health, get_state, cancel_request, to_tables,
    import_file, export_file,
)

st.set_page_config(page_title="Резерв материалов", layout="wide")

st.markdown("""
<style>
.header-container {
    background-color: #313948; padding: 0 20px; display: flex;
    align-items: center; justify-content: space-between;
    font-family: 'Inter', sans-serif; height: 60px; width: 100vw;
    position: relative; left: 50%; right: 50%; margin-left: -50vw; margin-right: -50vw;
}
.header-left { display: flex; align-items: center; gap: 20px; }
.logo-text { color: #F8F8F8; font-weight: bold; font-size: 40px; }
.main-title { color: #FF4F12; font-weight: bold; font-size: 24px; }
.sub-title { color: #F1EBF8; font-size: 20px; font-weight: normal; }
.stApp { background-color: #F3F3F3; }
[class*="st-key-btn_cancel"] button {
    background-color: #FF4B4B !important; color: white !important;
    font-size: 18px !important; font-weight: bold !important;
    height: 50px !important; border-radius: 8px !important; width: 100% !important;
}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="header-container">
    <div class="header-left">
        <div class="logo-text">RTK</div>
        <div class="main-title">Резерв материалов для монтажных заявок</div>
    </div>
    <div class="sub-title">Диспетчерская панель управления</div>
</div>
""", unsafe_allow_html=True)
st.write("")

health = get_health()
if health is None:
    st.error("❌ Бэкенд недоступен. Пожалуйста, запустите сервер FastAPI на порту 8000.")
    st.stop()
else:
    st.success("✅ Соединение с бэкендом установлено")

import_notice = st.session_state.pop("import_notice", None)
if import_notice:
    st.success(import_notice)

st.subheader("Загрузка данных")
uploaded_file = st.file_uploader(
    "Выберите JSON-файл с остатками и заявками",
    type=["json"],
    key="import_json",
)
if st.button(
        "Загрузить и распределить",
        disabled=uploaded_file is None,
        key="btn_import",
):
    result = import_file(uploaded_file)
    if isinstance(result, dict) and "error" in result:
        st.error(result["error"])
    else:
        st.session_state["import_notice"] = "Файл загружен"
        st.rerun()

api_state = get_state()

if isinstance(api_state, dict) and "error" in api_state:
    st.error(api_state["error"])
    st.stop()

if api_state is None:
    st.warning("Набор данных не загружен. Выберите JSON-файл выше.")
else:
    df_req, df_stock = to_tables(api_state)

    st.divider()

    cancel_result = st.session_state.pop("cancel_result", None)
    if cancel_result:
        if cancel_result["success_ids"]:
            st.success("Отменено: " + ", ".join(cancel_result["success_ids"]))
        if cancel_result["errors"]:
            st.warning("Не удалось отменить: " + "; ".join(cancel_result["errors"]))

    col_f1, col_f2 = st.columns([1, 1])
    with col_f1:
        status_filter = st.selectbox("Фильтр по статусу:", ["Все", "Обеспечена", "Ожидает", "Отменена"])
    with col_f2:
        search_query = st.text_input("Поиск по ID:", placeholder="R101")

    df_filtered = df_req.copy()
    if status_filter != "Все":
        df_filtered = df_filtered[df_filtered["Статус"] == status_filter]
    if search_query:
        df_filtered = df_filtered[df_filtered["ID"].str.contains(search_query.upper(), regex=False)]

    col_left, col_right = st.columns([2, 1])
    with col_left:
        st.subheader("Заявки и резервы")

        st.dataframe(
            df_filtered.drop(columns=["_raw_status"]),
            use_container_width=True,
            hide_index=True
        )

        st.write("---")
        st.markdown("**Отмена резервов:**")

        reserved_ids = df_req[df_req["_raw_status"] == "reserved"]["ID"].tolist()

        if reserved_ids:
            selected_ids = st.multiselect("Какие резервы отменить?", reserved_ids)

            if selected_ids:
                if st.button(f"❌ Отменить выбранные ({len(selected_ids)})", key="btn_cancel"):
                    success_ids = []
                    errors = []
                    for req_id in selected_ids:
                        res = cancel_request(req_id)
                        if "error" in res:
                            errors.append(f"{req_id}: {res['error']}")
                        else:
                            success_ids.append(req_id)
                    st.session_state["cancel_result"] = {
                        "success_ids": success_ids,
                        "errors": errors,
                    }
                    st.rerun()
        else:
            st.info("Нет заявок со статусом 'Обеспечена' для отмены.")

        st.write("---")
        st.markdown("**Посмотреть детали заявки:**")

        visible_ids = df_filtered["ID"].tolist()
        if not visible_ids:
            st.info("По выбранному фильтру заявок нет.")
        else:
            clicked_id = st.selectbox("Выберите ID", visible_ids, label_visibility="collapsed")

            if clicked_id:
                req_data = next((r for r in api_state["requests"] if r["id"] == clicked_id), None)

                if req_data and st.button(f"Открыть детали {clicked_id}"):
                    @st.dialog(f"Детали заявки {clicked_id}")
                    def show_details():
                        st.write(f"**ID:** {req_data['id']}")
                        st.write(f"**Приоритет:** {req_data['priority']}")

                        status_rus = {"reserved": "Обеспечена", "pending": "Ожидает", "cancelled": "Отменена"}.get(
                            req_data['status'], req_data['status'])
                        st.write(f"**Статус:** {status_rus}")

                        st.markdown("**Материалы:**")
                        df_items = pd.DataFrame(
                            [{"Материал": k, "Количество": v} for k, v in req_data["items"].items()])
                        st.dataframe(df_items, hide_index=True)

                        if req_data.get("deficits"):
                            st.error("**Дефицит:**")
                            df_def = pd.DataFrame(
                                [{"Материал": k, "Не хватает": v} for k, v in req_data["deficits"].items()])
                            st.dataframe(df_def, hide_index=True)


                    show_details()
    with col_right:
        st.subheader("Свободные остатки")
        st.dataframe(df_stock, use_container_width=True, hide_index=True)

    st.divider()

    st.subheader("Выгрузка результата")
    export_data = export_file()
    if isinstance(export_data, dict) and "error" in export_data:
        st.error(export_data["error"])
    else:
        st.download_button(
            label="Скачать результат JSON",
            data=export_data,
            file_name="result.json",
            mime="application/json",
            key="download_result",
        )