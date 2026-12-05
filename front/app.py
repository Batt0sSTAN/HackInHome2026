import streamlit as st
import json
import pandas as pd
import time
from backend_adapter import load_and_parse, get_tables, cancel_and_redistribute

st.set_page_config(page_title="Резерв материалов", layout="wide")

if 'reset_counter' not in st.session_state:
    st.session_state['reset_counter'] = 0

st.markdown("""
<style>
[class*="st-key-btn_distribute"] button {
    background-color: #1E90FF !important; color: white !important;
    font-size: 18px !important; font-weight: bold !important;
    height: 50px !important; border-radius: 8px !important; width: 100% !important;
}
[class*="st-key-btn_download"] button {
    background-color: #28A745 !important; color: white !important;
    font-size: 18px !important; font-weight: bold !important;
    height: 50px !important; border-radius: 8px !important; width: 100% !important;
}
</style>
""", unsafe_allow_html=True)

st.title("Резерв материалов для монтажных заявок")
st.markdown("*Диспетчерская панель управления*")
st.divider()

def update_tables_from_result(result):
    status_map = {"reserved": "Обеспечена", "pending": "Ожидает", "cancelled": "Отменена"}

    rows = []
    for res in result.orders:
        deficit_str = "-"
        if res.deficit:
            deficit_str = ", ".join([f"{m}: {q}" for m, q in res.deficit.items()])

        rows.append({
            "ID": res.order.request_id,
            "Приоритет": res.order.priority,
            "Статус": status_map.get(res.status, res.status),
            "Дефицит": deficit_str,
            "_raw_status": res.status
        })
    df_req = pd.DataFrame(rows)
    df_stock = pd.DataFrame([
        {"Материал": k, "Количество": v} for k, v in result.free_stock.items()
    ])
    return df_req, df_stock

uploaded_file = st.file_uploader("Перетащите JSON-файл или нажмите для выбора", type=["json"])

if uploaded_file is not None:
    try:
        requests, stock_obj = load_and_parse(uploaded_file)
        # Сохраняем исходные данные в память
        st.session_state['requests'] = requests
        st.session_state['stock_obj'] = stock_obj
        st.success("✅ Файл успешно загружен!")

        if st.button("Распределить материалы", key="btn_distribute"):
            result, df_req, df_stock = get_tables(requests, stock_obj)
            st.session_state['result'] = result
            st.session_state['df_req'] = df_req
            st.session_state['df_stock'] = df_stock
            st.rerun()

    except Exception as e:
        st.error(f"❌ Ошибка загрузки файла: {e}")

if 'result' in st.session_state:
    st.divider()

    # Фильтры
    col_f1, col_f2 = st.columns([1, 1])
    with col_f1:
        status_filter = st.selectbox("Фильтр по статусу:", ["Все", "Обеспечена", "Ожидает", "Отменена"])
    with col_f2:
        search_query = st.text_input("Поиск по ID:", placeholder="R101")

    df_filtered = st.session_state['df_req'].copy()
    if status_filter != "Все":
        df_filtered = df_filtered[df_filtered["Статус"] == status_filter]
    if search_query:
        df_filtered = df_filtered[df_filtered["ID"].str.contains(search_query.upper())]

    col_left, col_right = st.columns([2, 1])

    with col_left:
        st.subheader("📋 Заявки и резервы")

        df_edit = df_filtered.copy()
        df_edit["Отменить"] = False

        editor_key = f"editor_{st.session_state['reset_counter']}"

        edited_df = st.data_editor(
            df_edit,
            column_config={
                "Отменить": st.column_config.CheckboxColumn(
                    "Отменить",
                    help="Выберите заявки для отмены (только статус 'Обеспечена')",
                    default=False,
                ),
                "_raw_status": None
            },
            disabled=["ID", "Приоритет", "Статус", "Дефицит"],
            hide_index=True,
            use_container_width=True,
            key=editor_key
        )

        selected_ids = edited_df[edited_df["Отменить"] == True]["ID"].tolist()

        if selected_ids:
            if st.button(f"❌ Отменить выбранные резервы ({len(selected_ids)})"):
                new_result = st.session_state['result']
                success_count = 0
                error_msgs = []

                for req_id in selected_ids:
                    try:
                        order = next(o for o in new_result.orders if o.order.request_id == req_id)
                        if order.status != "reserved":
                            error_msgs.append(f"{req_id} (статус: {order.status})")
                            continue

                        new_result = cancel_and_redistribute(new_result, req_id)
                        success_count += 1
                    except Exception as e:
                        error_msgs.append(f"{req_id}: {e}")

                st.session_state['result'] = new_result

                new_df_req, new_df_stock = update_tables_from_result(new_result)
                st.session_state['df_req'] = new_df_req
                st.session_state['df_stock'] = new_df_stock


                st.session_state['reset_counter'] += 1

                if success_count > 0:
                    st.success(f"✅ Отменено резервов: {success_count}")
                if error_msgs:
                    st.warning(f"⚠️ Пропущены (не были обеспечены): {', '.join(error_msgs)}")

                time.sleep(1.5)
                st.rerun()

        st.write("---")
        st.markdown("**Посмотреть детали заявки:**")
        clicked_id = st.selectbox("Выберите ID", df_filtered["ID"].tolist(), label_visibility="collapsed")

        if clicked_id:
            order = next(o for o in st.session_state['result'].orders if o.order.request_id == clicked_id)

            if st.button(f"Открыть детали {clicked_id}"):
                @st.dialog(f"Детали заявки {clicked_id}")
                def show_details():
                    st.write(f"**ID:** {order.order.request_id}")
                    st.write(f"**Приоритет:** {order.order.priority}")
                    st.write(f"**Статус:** {order.status}")

                    st.markdown("**Материалы:**")
                    df_items = pd.DataFrame([{"Материал": k, "Количество": v} for k, v in order.order.items.items()])
                    st.dataframe(df_items, hide_index=True)

                    if order.status == "pending":
                        st.error("**Дефицит:**")
                        df_def = pd.DataFrame([{"Материал": k, "Не хватает": v} for k, v in order.deficit.items()])
                        st.dataframe(df_def, hide_index=True)


                show_details()

    with col_right:
        st.subheader("📦 Свободные остатки")
        st.dataframe(st.session_state['df_stock'], use_container_width=True, hide_index=True)

    st.divider()
    json_to_download = json.dumps({"status": "success"}, indent=2)
    st.download_button(
        label="📥 Экспорт в JSON",
        data=json_to_download,
        file_name="result.json",
        mime="application/json",
        key="btn_download"
    )