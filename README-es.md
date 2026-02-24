# 🛡️ Sanctions Watcher

[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Streamlit](https://img.shields.io/badge/streamlit-1.28+-red.svg)](https://streamlit.io/)
[![Pandas](https://img.shields.io/badge/pandas-2.0+-green.svg)](https://pandas.pydata.org/)

## Título y descripción del proyecto

**Sanctions Watcher** es un **simulador de cribado de nombres AML/Cumplimiento** y **herramienta de formación y QA**. Permite a instituciones financieras formar a analistas KYC/AML, validar flujos de cribado y auditar decisiones de screening en un entorno controlado.

---

## Stack tecnológico

| Capa | Tecnología |
|------|------------|
| **Lenguaje** | Python |
| **Frontend** | Streamlit |
| **ETL / Datos** | Pandas |

---

## Funcionalidades principales

### ETL e ingeniería de datos

- **Ingesta automática de listas** — Carga de listas OFAC y OpenSanctions con fuentes configurables.
- **Algoritmos de coincidencia difusa** — Emparejamiento por nombre con umbrales configurables.
- **Inyección determinista de "True Hits"** — Coincidencias conocidas inyectadas para pruebas y validación de QA.
- **Codificación UTF-8 estricta** — Soporte completo para alias internacionales (árabe, cirílico, chino).

### Modo Analista (UI de cribado)

- **Comparación en paralelo** — Perfil KYC del cliente frente a entidad sancionada en una sola vista.
- **Modo oscuro/claro adaptable** — Paneles que respetan el tema para reducir fatiga visual.
- **Enrutamiento de cumplimiento estricto** — Memo de justificación obligatorio y selectores de riesgo PEP y riesgo sanciones antes de enviar la decisión.
- **Registro de auditoría transaccional** — Cada decisión (Pasar / Escalar / RFI) registrada con marca temporal y nombre del analista.

### Modo Formador/QA (Panel de gestión)

- **Panel interactivo** — Creación de lotes de formación a partir de los resultados de coincidencias difusas.
- **Toggle "Sniper"** — Aislar True Hits deterministas de falsos positivos para barajas de prueba focalizadas.
- **Persistencia del estado de sesión** — Las selecciones de casillas se mantienen al cambiar filtros al crear barajas de prueba.
- **Generación aleatoria de lotes** — Orden de casos aleatorio para evitar secuencias predecibles para el analista.

---

## Inicio rápido / Instalación

Ejecute la aplicación en local con los siguientes comandos:

```bash
# Clonar el repositorio
git clone https://github.com/YOUR_ORG/sanctions-watcher.git
cd sanctions-watcher

# Instalar dependencias
pip install -r requirements.txt

# Ejecutar la aplicación Streamlit
streamlit run app.py
```

A continuación, abra la URL que aparece en la terminal (normalmente `http://localhost:8501`) y elija **Modo Formador** o **Modo Analista** en la página de inicio.

> **Nota:** Para ejecutar el pipeline completo de cribado (coincidencias difusas, inyección de True Hits), ejecute primero el backend: `python main.py`. Esto genera los datos que utilizan las UIs de Formador y Analista.

---

## Licencia

Consulte el archivo de licencia del repositorio.
