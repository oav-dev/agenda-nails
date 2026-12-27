import streamlit as st
import pandas as pd
import json
import os
import random
from datetime import datetime, date, timedelta

st.set_page_config(page_title="Agenda Nails Studio", page_icon="💅", layout="wide")

ARCHIVO_DATOS = "datos_nails.json"

# --- 1. PERSISTENCIA Y MIGRACIÓN DE DATOS ---
def cargar_datos():
    if os.path.exists(ARCHIVO_DATOS):
        with open(ARCHIVO_DATOS, "r", encoding="utf-8") as f:
            datos = json.load(f)
        for s in datos.get("servicios", []):
            s.setdefault("Activo", True)
        for z in datos.get("zonas", []):
            z.setdefault("Activo", True)
        datos.setdefault("clientes", [])
        datos.setdefault("bloques_liberados", {})
        datos.setdefault("politica_cancelacion_horas", 24)
        for c in datos.get("citas", []):
            c.setdefault("estado", "Activa")
            c.setdefault("codigo_reserva", f"RES-{random.randint(1000,9999)}")
            c.setdefault("codigo_cliente", "CLI-000")
            c.setdefault("fecha_hora_reserva", "-")
            c.setdefault("fecha_hora_cancelacion", "-")
            c.setdefault("cancelado_por", "-")
        return datos

    return {
        "politica_cancelacion_horas": 24,
        "servicios": [
            {"Activo": True, "Servicio": "Manos semipermanente", "Duracion_min": 60, "Costo": 20.0},
            {"Activo": True, "Servicio": "Pies completo", "Duracion_min": 120, "Costo": 30.0},
            {"Activo": True, "Servicio": "Manos y Pies", "Duracion_min": 180, "Costo": 45.0},
        ],
        "zonas": [
            {"Activo": True, "Zona": "Centro / Cercano", "Traslado_min": 15},
            {"Activo": True, "Zona": "Barrios medios", "Traslado_min": 30},
            {"Activo": True, "Zona": "Afueras", "Traslado_min": 45},
        ],
        "clientes": [],
        "bloques_habilitados": {},
        "bloques_liberados": {},
        "citas": []
    }

def guardar_datos(datos):
    with open(ARCHIVO_DATOS, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=4, ensure_ascii=False)

if "db" not in st.session_state:
    st.session_state.db = cargar_datos()

db = st.session_state.db

# --- 2. GESTIÓN DE CLIENTAS Y CÓDIGOS ---
def normalizar_whatsapp(numero):
    return "".join(ch for ch in numero if ch.isdigit())

def buscar_cliente_por_whatsapp(whatsapp):
    tel_limpio = normalizar_whatsapp(whatsapp)
    if len(tel_limpio) < 6:
        return None
    for cli in db["clientes"]:
        if normalizar_whatsapp(cli.get("contacto", "")) == tel_limpio:
            return cli
    return None

def obtener_o_crear_cliente(primer_nombre, whatsapp, direccion=""):
    existente = buscar_cliente_por_whatsapp(whatsapp)
    if existente:
        if direccion.strip():
            existente["ultima_direccion"] = direccion.strip()
        return existente["codigo_cliente"], existente["nombre"]

    nuevo_num = len(db["clientes"]) + 1
    nuevo_codigo = f"CLI-{nuevo_num:03d}"
    nombre_limpio = primer_nombre.strip().split()[0].capitalize()
    db["clientes"].append({
        "codigo_cliente": nuevo_codigo,
        "nombre": nombre_limpio,
        "contacto": whatsapp.strip(),
        "ultima_direccion": direccion.strip(),
        "fecha_alta": datetime.now().strftime("%d/%m/%Y %H:%M")
    })
    return nuevo_codigo, nombre_limpio

def generar_codigo_reserva():
    existentes = {c.get("codigo_reserva") for c in db["citas"]}
    while True:
        cod = f"RES-{random.randint(1000, 9999)}"
        if cod not in existentes:
            return cod

# --- 3. UTILIDADES DE SEMANA Y HORAS ---
DIAS_SEMANA_ES = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
DIAS_LARGOS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
FRANJAS_HORARIAS = [f"{h:02d}:{m:02d}" for h in range(8, 21) for m in (0, 30)] + ["21:00"]

def obtener_lunes_semana(fecha_base, offset_semanas=0):
    lunes_actual = fecha_base - timedelta(days=fecha_base.weekday())
    return lunes_actual + timedelta(weeks=offset_semanas)

def formatear_cabecera_dia(fecha_obj):
    nombre_dia = DIAS_SEMANA_ES[fecha_obj.weekday()]
    return f"{nombre_dia} {fecha_obj.strftime('%d/%m/%Y')}"

def formatear_fecha_hoy(fecha_obj):
    nombre_largo = DIAS_LARGOS_ES[fecha_obj.weekday()]
    return f"{nombre_largo} {fecha_obj.strftime('%d/%m/%Y')}"

def mostrar_cartel_fecha_hoy():
    texto_hoy = formatear_fecha_hoy(date.today())
    st.markdown(
        f"""
        <div style="text-align: left; margin-bottom: 10px;">
            <span style="
                background-color: #FFEB3B;
                color: #D32F2F;
                border: 1px solid #D32F2F;
                border-radius: 4px;
                padding: 3px 8px;
                font-weight: 700;
                font-size: 14px;
                display: inline-block;
            ">
                📆 Fecha de hoy: {texto_hoy}
            </span>
        </div>
        """,
        unsafe_allow_html=True
    )

def a_minutos(hora_str):
    h, m = map(int, hora_str.split(":"))
    return h * 60 + m

def a_hora_str(minutos):
    return f"{minutos // 60:02d}:{minutos % 60:02d}"

def franjas_de_cita(hora_inicio, duracion_total_min):
    ini = a_minutos(hora_inicio)
    necesarios = (duracion_total_min + 29) // 30
    return [a_hora_str(ini + i * 30) for i in range(necesarios)]

def bloques_ocupados_por_citas(fecha_iso):
    ocupados = set()
    for c in db["citas"]:
        if c["fecha"] == fecha_iso and c.get("estado", "Activa") == "Activa":
            ocupados.update(franjas_de_cita(c["inicio"], c["duracion_total_min"]))
    return ocupados

def cabe_servicio_desde(fecha_iso, hora_inicio, duracion_total_min):
    habilitados = set(db["bloques_habilitados"].get(fecha_iso, []))
    ocupados = bloques_ocupados_por_citas(fecha_iso)
    for franja in franjas_de_cita(hora_inicio, duracion_total_min):
        if franja not in habilitados or franja in ocupados:
            return False
    return True

def rango_horas_visibles_semana(dias_semana):
    horas_con_actividad = set()
    for d_obj in dias_semana:
        d_iso = d_obj.isoformat()
        horas_con_actividad.update(db["bloques_habilitados"].get(d_iso, []))
        horas_con_actividad.update(bloques_ocupados_por_citas(d_iso))

    validas = [h for h in horas_con_actividad if h in FRANJAS_HORARIAS]
    if not validas:
        return []

    hora_min = min(validas, key=a_minutos)
    hora_max = max(validas, key=a_minutos)
    return FRANJAS_HORARIAS[FRANJAS_HORARIAS.index(hora_min) : FRANJAS_HORARIAS.index(hora_max) + 1]

def obtener_lunes_semanas_habilitadas():
    lunes_set = set()
    hoy = date.today()
    lunes_esta_semana = obtener_lunes_semana(hoy, 0)

    for f_iso, horas in db["bloques_habilitados"].items():
        if horas:
            f_obj = date.fromisoformat(f_iso)
            lunes_f = obtener_lunes_semana(f_obj, 0)
            if lunes_f >= lunes_esta_semana:
                lunes_set.add(lunes_f)

    for c in db["citas"]:
        if c.get("estado", "Activa") == "Activa":
            f_obj = date.fromisoformat(c["fecha"])
            lunes_f = obtener_lunes_semana(f_obj, 0)
            if lunes_f >= lunes_esta_semana:
                lunes_set.add(lunes_f)

    return sorted(list(lunes_set))

def cancelar_cita_y_liberar(cita_obj, quien="Clienta"):
    cita_obj["estado"] = "Cancelada"
    cita_obj["fecha_hora_cancelacion"] = datetime.now().strftime("%d/%m/%Y %H:%M")
    cita_obj["cancelado_por"] = quien

    f_iso = cita_obj["fecha"]
    habilitados = set(db["bloques_habilitados"].get(f_iso, []))
    liberados = set(db["bloques_liberados"].get(f_iso, []))
    for franja in franjas_de_cita(cita_obj["inicio"], cita_obj["duracion_total_min"]):
        if franja in habilitados:
            liberados.add(franja)
    db["bloques_liberados"][f_iso] = sorted(list(liberados))

# --- 4. INTERFAZ PRINCIPAL ---
st.title("💅 Agenda Semanal a Domicilio")

tab_cliente, tab_admin = st.tabs([
    "📲 Pedir Cita",
    "🔐 Administración"
])

# ==============================================================================
# PESTAÑA 1: PEDIR CITA (CLIENTAS)
# ==============================================================================
with tab_cliente:
    servicios_activos = [s for s in db["servicios"] if s.get("Activo", True)]
    zonas_activas = [z for z in db["zonas"] if z.get("Activo", True)]
    semanas_abiertas = obtener_lunes_semanas_habilitadas()

    if not servicios_activos or not zonas_activas:
        st.warning("En este momento no hay servicios o zonas disponibles para reservar.")
    elif not semanas_abiertas:
        mostrar_cartel_fecha_hoy()
        st.info("Todavía no hay semanas abiertas para reservas. Vuelve pronto.")
    else:
        st.subheader("1. Elige servicio y zona")
        col_s, col_z = st.columns(2)
        with col_s:
            serv_sel = st.selectbox("Servicio", [s["Servicio"] for s in servicios_activos])
        with col_z:
            zona_sel = st.selectbox("Zona / Barrio", [z["Zona"] for z in zonas_activas])

        info_serv = next(s for s in servicios_activos if s["Servicio"] == serv_sel)
        info_zona = next(z for z in zonas_activas if z["Zona"] == zona_sel)

        duracion_servicio = int(info_serv["Duracion_min"])
        costo_servicio = float(info_serv["Costo"])
        traslado_min = int(info_zona["Traslado_min"])
        duracion_total = duracion_servicio + traslado_min

        st.info(
            f"✨ **{serv_sel}** | Duración: **{duracion_servicio} min** "
            f"(+{traslado_min} min traslado) | 💰 Costo: **{costo_servicio:.2f} €**"
        )

        st.subheader("2. Toca tu hora de inicio")
        # Resaltado amarillo brillante con letras rojas alineado a la izquierda
        mostrar_cartel_fecha_hoy()

        if "idx_semana_cli" not in st.session_state:
            st.session_state.idx_semana_cli = 0
        if st.session_state.idx_semana_cli >= len(semanas_abiertas):
            st.session_state.idx_semana_cli = len(semanas_abiertas) - 1

        idx_actual = st.session_state.idx_semana_cli
        lunes_cli = semanas_abiertas[idx_actual]
        dias_semana_cli = [lunes_cli + timedelta(days=i) for i in range(7)]

        nav1, nav2, nav3 = st.columns([1, 2, 1])
        with nav1:
            if st.button("⬅️ Semana anterior", key="prev_cli", disabled=(idx_actual == 0), width="stretch"):
                st.session_state.idx_semana_cli -= 1
                st.rerun()
        with nav3:
            if st.button("Semana siguiente ➡️", key="next_cli", disabled=(idx_actual >= len(semanas_abiertas) - 1), width="stretch"):
                st.session_state.idx_semana_cli += 1
                st.rerun()
        with nav2:
            st.markdown(
                f"<h4 style='text-align:center; margin:0;'>Semana del {dias_semana_cli[0].strftime('%d/%m/%Y')} al {dias_semana_cli[6].strftime('%d/%m/%Y')}</h4>",
                unsafe_allow_html=True
            )

        franjas_visibles = rango_horas_visibles_semana(dias_semana_cli)

        st.caption("🟢 **Disponible** | 🔓 **Liberado** | 🔐 **Reservado** | ⛔ **No disponible**")

        cols_header = st.columns([1] + [1.3] * 7)
        cols_header[0].markdown("**Hora**")
        for idx, d_obj in enumerate(dias_semana_cli):
            cols_header[idx + 1].markdown(f"**{formatear_cabecera_dia(d_obj)}**")

        if "seleccion_cita" not in st.session_state:
            st.session_state.seleccion_cita = None
        if "aviso_tiempo" not in st.session_state:
            st.session_state.aviso_tiempo = None
        if "mostrar_cancelar_cli" not in st.session_state:
            st.session_state.mostrar_cancelar_cli = False

        alto_cli = min(460, max(180, len(franjas_visibles) * 46))
        with st.container(height=alto_cli):
            for hora in franjas_visibles:
                fila = st.columns([1] + [1.3] * 7)
                fila[0].markdown(f"**`{hora}`**")
                for idx, d_obj in enumerate(dias_semana_cli):
                    d_iso = d_obj.isoformat()
                    habilitados_dia = set(db["bloques_habilitados"].get(d_iso, []))
                    ocupados_dia = bloques_ocupados_por_citas(d_iso)
                    liberados_dia = set(db["bloques_liberados"].get(d_iso, []))

                    with fila[idx + 1]:
                        if hora in ocupados_dia:
                            st.button("🔐", key=f"cli_occ_{d_iso}_{hora}", disabled=True, width="stretch")
                        elif hora in habilitados_dia:
                            icono = "🔓" if hora in liberados_dia else "🟢"
                            if st.button(icono, key=f"cli_{d_iso}_{hora}", width="stretch"):
                                if cabe_servicio_desde(d_iso, hora, duracion_total):
                                    st.session_state.seleccion_cita = (d_iso, formatear_cabecera_dia(d_obj), hora)
                                    st.session_state.aviso_tiempo = None
                                    st.session_state.mostrar_cancelar_cli = False
                                else:
                                    st.session_state.seleccion_cita = None
                                    st.session_state.aviso_tiempo = (
                                        f"⚠️ Empezando el **{formatear_cabecera_dia(d_obj)}** a las **{hora}**, no quedan bloques seguidos "
                                        f"suficientes para **{serv_sel} + traslado ({duracion_total} min)**. Elige una hora un poco anterior."
                                    )
                        else:
                            st.button("⛔", key=f"cli_no_{d_iso}_{hora}", disabled=True, width="stretch")

        if st.session_state.aviso_tiempo:
            st.warning(st.session_state.aviso_tiempo)

        # Botón "Cancelar mi cita" justo debajo de la cuadrícula
        st.write("")
        if st.button("❌ Cancelar mi cita", type="secondary"):
            st.session_state.mostrar_cancelar_cli = not st.session_state.mostrar_cancelar_cli
            st.session_state.seleccion_cita = None

        if st.session_state.mostrar_cancelar_cli:
            st.divider()
            st.subheader("Cancelar mi cita")
            horas_pol = db["politica_cancelacion_horas"]
            st.info(f"📜 Puedes anular online hasta **{horas_pol} h antes** con tu código y WhatsApp.")
            with st.form("form_cancelar_cliente"):
                c_can1, c_can2 = st.columns(2)
                with c_can1:
                    cod_res_input = st.text_input("Código de Reserva (ej. RES-4821)").strip().upper()
                with c_can2:
                    whatsapp_can_input = normalizar_whatsapp(st.text_input("Tu WhatsApp"))
                if st.form_submit_button("❌ Confirmar Anulación", type="primary"):
                    cita_encontrada = next(
                        (c for c in db["citas"]
                         if c.get("codigo_reserva") == cod_res_input
                         and normalizar_whatsapp(c.get("contacto", "")) == whatsapp_can_input
                         and whatsapp_can_input != ""
                         and c.get("estado") == "Activa"),
                        None
                    )
                    if not cita_encontrada:
                        st.error("No encontramos ninguna cita activa con ese código y WhatsApp.")
                    else:
                        fecha_hora_cita = datetime.strptime(f"{cita_encontrada['fecha']} {cita_encontrada['inicio']}", "%Y-%m-%d %H:%M")
                        horas_restantes = (fecha_hora_cita - datetime.now()).total_seconds() / 3600

                        if horas_restantes < horas_pol:
                            st.error(
                                f"⛔ Faltan menos de **{horas_pol} h** para tu cita ({cita_encontrada['dia_texto']} {cita_encontrada['inicio']}). "
                                f"Por favor avisa directamente por WhatsApp."
                            )
                        else:
                            cancelar_cita_y_liberar(cita_encontrada, quien="Clienta")
                            guardar_datos(db)
                            st.session_state.mostrar_cancelar_cli = False
                            st.success(f"✅ Cita **{cod_res_input}** anulada. El hueco quedó liberado (🔓).")
                            st.rerun()

        # Módulo cliente inteligente: primero pide WhatsApp; si ya existe, no vuelve a pedir nombre
        if st.session_state.get("seleccion_cita"):
            f_iso, f_texto, h_elegida = st.session_state.seleccion_cita
            if cabe_servicio_desde(f_iso, h_elegida, duracion_total):
                st.divider()
                st.subheader("3. Confirma tu reserva")
                st.caption(f"🗓️ **{f_texto}** a las **{h_elegida}** • 💅 **{serv_sel}** ({duracion_servicio} min) • 💰 **{costo_servicio:.2f} €**")

                whatsapp_cliente = st.text_input(
                    "Escribe tu número de WhatsApp *",
                    placeholder="Ej. 612345678",
                    key="wa_check_input"
                )
                cli_existente = buscar_cliente_por_whatsapp(whatsapp_cliente)

                with st.form("form_reserva"):
                    if cli_existente:
                        st.success(f"👋 ¡Hola de nuevo, **{cli_existente['nombre']}**! Ya tenemos tus datos guardados.")
                        primer_nombre = cli_existente["nombre"]
                        dir_sugerida = cli_existente.get("ultima_direccion", "")
                        direccion_cliente = st.text_input(
                            "Confirma o cambia la dirección para hoy *",
                            value=dir_sugerida,
                            placeholder="Ej. Calle Dato 12, 3ºB"
                        )
                    else:
                        primer_nombre = st.text_input("Tu primer nombre *", placeholder="Ej. Laura")
                        direccion_cliente = st.text_input(
                            "Dirección / Portal para ir a atenderte *",
                            placeholder="Ej. Calle Dato 12, 3ºB"
                        )

                    if st.form_submit_button("✅ Confirmar Cita", type="primary", width="stretch"):
                        if len(normalizar_whatsapp(whatsapp_cliente)) < 6 or not primer_nombre.strip() or not direccion_cliente.strip():
                            st.error("Por favor completa tu WhatsApp, primer nombre y dirección.")
                        else:
                            cod_cli, nom_oficial = obtener_o_crear_cliente(primer_nombre, whatsapp_cliente, direccion_cliente)
                            cod_res = generar_codigo_reserva()

                            liberados_dia = set(db["bloques_liberados"].get(f_iso, []))
                            for fr in franjas_de_cita(h_elegida, duracion_total):
                                liberados_dia.discard(fr)
                            db["bloques_liberados"][f_iso] = sorted(list(liberados_dia))

                            db["citas"].append({
                                "codigo_reserva": cod_res,
                                "codigo_cliente": cod_cli,
                                "estado": "Activa",
                                "fecha": f_iso,
                                "dia_texto": f_texto,
                                "inicio": h_elegida,
                                "duracion_servicio_min": duracion_servicio,
                                "duracion_total_min": duracion_total,
                                "costo": costo_servicio,
                                "cliente": nom_oficial,
                                "contacto": whatsapp_cliente.strip(),
                                "servicio": serv_sel,
                                "zona": zona_sel,
                                "direccion": direccion_cliente.strip(),
                                "fecha_hora_reserva": datetime.now().strftime("%d/%m/%Y %H:%M"),
                                "fecha_hora_cancelacion": "-",
                                "cancelado_por": "-"
                            })
                            guardar_datos(db)
                            st.session_state.seleccion_cita = None
                            st.session_state.aviso_tiempo = None
                            st.success(
                                f"🎉 **¡Listo {nom_oficial}, cita reservada!**\n\n"
                                f"• **Tu código por si necesitas cancelar:** `{cod_res}`"
                            )

# ==============================================================================
# PESTAÑA 2: PANEL DE ADMINISTRACIÓN
# ==============================================================================
with tab_admin:
    clave = st.text_input("Contraseña de administradora", type="password")
    if clave == "1234":
        st.subheader("1. Servicios, Traslados y Política de Cancelación")

        nueva_pol = st.number_input(
            "Horas mínimas de antelación para que una clienta pueda cancelar online:",
            min_value=0, max_value=168, value=int(db["politica_cancelacion_horas"]), step=1
        )
        if nueva_pol != db["politica_cancelacion_horas"]:
            db["politica_cancelacion_horas"] = int(nueva_pol)
            guardar_datos(db)
            st.success(f"Política actualizada a {nueva_pol} horas de antelación.")

        col_t1, col_t2 = st.columns([3, 2])
        with col_t1:
            st.markdown("**Catálogo de Servicios**")
            edit_servicios = st.data_editor(
                pd.DataFrame(db["servicios"]),
                num_rows="dynamic",
                width="stretch",
                column_config={
                    "Activo": st.column_config.CheckboxColumn("Activo", default=True),
                    "Servicio": st.column_config.TextColumn("Servicio", required=True),
                    "Duracion_min": st.column_config.NumberColumn("Duración (min)", min_value=15, step=15, required=True),
                    "Costo": st.column_config.NumberColumn("Costo (€)", min_value=0.0, step=1.0, format="%.2f €", required=True),
                }
            )

        with col_t2:
            st.markdown("**Tiempos de Traslado por Zona**")
            edit_zonas = st.data_editor(
                pd.DataFrame(db["zonas"]),
                num_rows="dynamic",
                width="stretch",
                column_config={
                    "Activo": st.column_config.CheckboxColumn("Activo", default=True),
                    "Zona": st.column_config.TextColumn("Zona / Lugar", required=True),
                    "Traslado_min": st.column_config.NumberColumn("Traslado (min)", min_value=0, step=15, required=True),
                }
            )

        if st.button("💾 Guardar Servicios y Zonas", type="primary"):
            df_s_clean = edit_servicios.dropna(subset=["Servicio", "Duracion_min", "Costo"]).copy()
            df_s_clean["Activo"] = df_s_clean["Activo"].fillna(True).astype(bool)

            df_z_clean = edit_zonas.dropna(subset=["Zona", "Traslado_min"]).copy()
            df_z_clean["Activo"] = df_z_clean["Activo"].fillna(True).astype(bool)

            db["servicios"] = df_s_clean.to_dict(orient="records")
            db["zonas"] = df_z_clean.to_dict(orient="records")
            guardar_datos(db)
            st.success("¡Tablas guardadas correctamente!")
            st.rerun()

        st.divider()

        st.subheader("2. Configura tu horario semanal")
        if "semana_adm" not in st.session_state:
            hoy = date.today()
            st.session_state.semana_adm = 1 if hoy.weekday() == 6 else 0

        anav1, anav2, anav3 = st.columns([1, 2, 1])
        with anav1:
            if st.button("⬅️ Semana anterior", key="prev_adm", width="stretch"):
                st.session_state.semana_adm -= 1
                st.rerun()
        with anav3:
            if st.button("Semana siguiente ➡️", key="next_adm", width="stretch"):
                st.session_state.semana_adm += 1
                st.rerun()

        lunes_adm = obtener_lunes_semana(date.today(), st.session_state.semana_adm)
        dias_semana_adm = [lunes_adm + timedelta(days=i) for i in range(7)]

        with anav2:
            st.markdown(
                f"<h4 style='text-align:center; margin:0;'>Semana del {dias_semana_adm[0].strftime('%d/%m/%Y')} al {dias_semana_adm[6].strftime('%d/%m/%Y')}</h4>",
                unsafe_allow_html=True
            )

        col_copy1, col_copy2 = st.columns([3, 1])
        with col_copy1:
            st.caption("🟢 **Disponible** | 🔓 **Liberado tras cancelación** | 🔐 **Reservado (Activo)** | ⛔ **No disponible**")
        with col_copy2:
            if st.button("📋 Copiar a semana siguiente", type="secondary", width="stretch"):
                copiados = 0
                for d_obj in dias_semana_adm:
                    d_origen = d_obj.isoformat()
                    d_destino = (d_obj + timedelta(days=7)).isoformat()
                    horas_origen = db["bloques_habilitados"].get(d_origen, [])
                    if horas_origen:
                        actuales_dest = set(db["bloques_habilitados"].get(d_destino, []))
                        actuales_dest.update(horas_origen)
                        db["bloques_habilitados"][d_destino] = sorted(list(actuales_dest))
                        copiados += len(horas_origen)
                if copiados > 0:
                    guardar_datos(db)
                    st.session_state.semana_adm += 1
                    st.success("¡Horario copiado a la semana siguiente!")
                    st.rerun()
                else:
                    st.warning("Esta semana no tiene bloques verdes que copiar.")

        adm_header = st.columns([1] + [1.3] * 7)
        adm_header[0].markdown("**Hora**")
        for idx, d_obj in enumerate(dias_semana_adm):
            adm_header[idx + 1].markdown(f"**{formatear_cabecera_dia(d_obj)}**")

        with st.container(height=460):
            for hora in FRANJAS_HORARIAS:
                fila_adm = st.columns([1] + [1.3] * 7)
                fila_adm[0].markdown(f"**`{hora}`**")
                for idx, d_obj in enumerate(dias_semana_adm):
                    d_iso = d_obj.isoformat()
                    habilitados_dia = set(db["bloques_habilitados"].get(d_iso, []))
                    ocupados_dia = bloques_ocupados_por_citas(d_iso)
                    liberados_dia = set(db["bloques_liberados"].get(d_iso, []))

                    with fila_adm[idx + 1]:
                        if hora in ocupados_dia:
                            st.button("🔐", key=f"adm_lock_{d_iso}_{hora}", disabled=True, width="stretch")
                        elif hora in habilitados_dia:
                            icono_adm = "🔓" if hora in liberados_dia else "🟢"
                            if st.button(icono_adm, key=f"adm_on_{d_iso}_{hora}", help="Clic para cerrar bloque", width="stretch"):
                                habilitados_dia.remove(hora)
                                liberados_dia.discard(hora)
                                db["bloques_habilitados"][d_iso] = sorted(list(habilitados_dia))
                                db["bloques_liberados"][d_iso] = sorted(list(liberados_dia))
                                guardar_datos(db)
                                st.rerun()
                        else:
                            if st.button("⛔", key=f"adm_off_{d_iso}_{hora}", help="Clic para habilitar bloque", width="stretch"):
                                habilitados_dia.add(hora)
                                db["bloques_habilitados"][d_iso] = sorted(list(habilitados_dia))
                                guardar_datos(db)
                                st.rerun()

        st.divider()

        st.subheader("3. Historial y Auditoría de Citas")
        if not db["citas"]:
            st.info("Todavía no hay citas registradas.")
        else:
            df_citas = pd.DataFrame(db["citas"])
            cols_orden = [
                "codigo_reserva", "codigo_cliente", "estado", "dia_texto", "inicio",
                "cliente", "contacto", "servicio", "costo", "direccion",
                "fecha_hora_reserva", "fecha_hora_cancelacion", "cancelado_por"
            ]
            cols_presentes = [c for c in cols_orden if c in df_citas.columns]
            st.dataframe(df_citas[cols_presentes], width="stretch")

            citas_activas = [c for c in db["citas"] if c.get("estado") == "Activa"]
            if citas_activas:
                st.markdown("**Cancelación forzada por Administración**")
                opciones_activas = [
                    f"{c['codigo_reserva']} | {c['dia_texto']} {c['inicio']} — {c['cliente']} ({c['servicio']})"
                    for c in citas_activas
                ]
                col_d1, col_d2 = st.columns([3, 1])
                with col_d1:
                    sel_forzada = st.selectbox("Cita activa a anular:", opciones_activas, label_visibility="collapsed")
                with col_d2:
                    if st.button("🗑️ Forzar Cancelación", width="stretch"):
                        cod_objetivo = sel_forzada.split(" | ")[0]
                        cita_obj = next(c for c in citas_activas if c["codigo_reserva"] == cod_objetivo)
                        cancelar_cita_y_liberar(cita_obj, quien="Admin (Forzada)")
                        guardar_datos(db)
                        st.success(f"Cita {cod_objetivo} anulada por Administración. Bloques marcados como liberados (🔓).")
                        st.rerun()

        st.divider()

        st.subheader("4. Base de Datos de Clientas e Incumplimientos")
        if not db["clientes"]:
            st.info("Aún no hay clientas registradas.")
        else:
            resumen_clientes = []
            for cli in db["clientes"]:
                cod = cli["codigo_cliente"]
                citas_cli = [c for c in db["citas"] if c.get("codigo_cliente") == cod]
                total_pedidas = len(citas_cli)
                canceladas_cli = len([c for c in citas_cli if c.get("cancelado_por") == "Clienta"])
                canceladas_adm = len([c for c in citas_cli if str(c.get("cancelado_por", "")).startswith("Admin")])
                activas_cli = len([c for c in citas_cli if c.get("estado") == "Activa"])
                tasa_incumplimiento = round((canceladas_cli / total_pedidas * 100), 1) if total_pedidas > 0 else 0.0

                resumen_clientes.append({
                    "Código": cod,
                    "Nombre": cli["nombre"],
                    "WhatsApp": cli["contacto"],
                    "Total Pedidas": total_pedidas,
                    "Activas / Completadas": activas_cli,
                    "Canceladas por Clienta": canceladas_cli,
                    "Canceladas por Admin": canceladas_adm,
                    "% Incumplimiento": tasa_incumplimiento
                })

            df_ranking = pd.DataFrame(resumen_clientes).sort_values(
                by=["Canceladas por Clienta", "% Incumplimiento"], ascending=False
            )
            st.dataframe(df_ranking, width="stretch")

    elif clave:
        st.error("Contraseña incorrecta (usa 1234).")
