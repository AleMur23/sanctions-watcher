# 🛡️ Sanctions Watcher: Sandbox de Entrenamiento AML y Calibración

🌍 **[Read in English](README.md)**

Un entorno de pruebas (sandbox) determinístico y local diseñado para simular el Monitoreo de Sanciones (Screening) Multi-Fuente. Este proyecto fue construido para entrenar Analistas KYC/AML Nivel 1 y testear la calibración de algoritmos de coincidencia aproximada (fuzzy matching) sin exponer Información de Identificación Personal (PII) real de clientes.

**Tecnologías:** Python, Pandas, SQLite, `thefuzz`, `Levenshtein` (Optimizado en C), `tqdm`, `requests`, hashlib.

## 🎯 El Caso de Negocio: ¿Por qué construir un Sandbox?
En el mundo real, el compliance corporativo depende de proveedores establecidos (como World-Check o Neterium) para el screening diario. Sin embargo, los departamentos enfrentan dos grandes desafíos:
1. **Entrenamiento de Analistas:** Entrenar nuevos analistas L1 sobre cómo descartar Falsos Positivos requiere alertas realistas. Usar datos reales de clientes viola las políticas de privacidad.
2. **Calibración de Algoritmos:** Entender la matemática detrás de las colisiones de nombres comunes es crucial para los equipos de QA que deben ajustar los umbrales de los proveedores.

Este proyecto resuelve ambos problemas proporcionando un motor offline que imita la lógica de screening empresarial.

## 🏗️ Arquitectura y Características

- **Monitoreo por Niveles (Opciones CLI):** Pipeline configurable que demuestra un enfoque basado en riesgo. Soporta un escaneo rápido (solo OFAC) y un escaneo profundo y exhaustivo (PEPs Globales).
- **Ingesta Multi-Fuente (`extractors.py`):** Extrae y estandariza listas de vigilancia en vivo del Tesoro de EE.UU. (OFAC) y OpenSanctions (PEPs Globales).
- **Base de Datos Mock PII (`setup_db.py`):** Una base de datos SQLite local que genera 100 perfiles sintéticos de clientes.
- **Casos de Prueba Determinísticos:** Se plantaron intencionalmente objetivos de alto riesgo para garantizar una tasa de captura del 100% durante las pruebas.
- **Motor Fuzzy Optimizado (`main.py`):** Utiliza `fuzz.token_set_ratio` respaldado por extensiones en C (`Levenshtein`) y estructuras nativas de Python para procesar millones de comparaciones de cadenas eficientemente.
- **Linaje de Auditoría Criptográfica:** Genera un hash SHA-256 para cada alerta, simulando los requisitos regulatorios de trazabilidad.

## 🧠 Filosofía "Human-in-the-Loop" (HITL)
Si ejecutas este motor, generará muchas más alertas que los objetivos plantados. **Esto está diseñado así a propósito.** El motor utiliza un umbral del 80%, lo que capta intencionalmente colisiones de nombres. Esto produce los "Falsos Positivos" crudos a los que se enfrentan los analistas L1 a diario. El output está diseñado para ser revisado por un humano (Human-in-the-Loop) utilizando identificadores secundarios (Nacionalidad, Fecha de Nacimiento).

*Nota: Este output servirá como materia prima para un próximo proyecto de un Agente de Compliance con IA Generativa.*

## 🚀 Cómo ejecutarlo

1. Clona el repositorio y navega a la carpeta del proyecto.
2. Instala las dependencias necesarias:
   `pip install -r requirements.txt`
3. Genera la base de datos SQLite mock (100 perfiles):
   `python setup_db.py`
4. Ejecuta el motor de screening. Elige tu nivel:
   - **Escaneo Estándar** (Rápido, solo OFAC):
     `python main.py`
   - **Escaneo Profundo** (Exhaustivo, OFAC + PEPs Globales):
     `python main.py --full-scan`
5. Revisa la carpeta `output` para ver las alertas generadas (`screening_alerts.json`, `screening_alerts.csv`).