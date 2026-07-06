# Contexto del Proyecto para Agentes Antigravity

Este repositorio contiene el sistema de **ON Monitor (Monitor de Obligaciones Negociables Corporativas)** de Argentina, permitiendo analizar curvas cuantitativas de renta fija local y extranjera.

---

## Historial y Estado de Versiones

### Versión 1.0 (Base)
- Implementación de la calculadora cuantitativa para resolución de TIR (YTM), Duración Modificada y Paridad.
- Pantalla de análisis individual (con toggle Clean/Dirty) y Screener de Mercado básico con filtros nativos de búsqueda e inputs simples.

### Versión 2.0 (Actual - Filtros Premium y Corrección de Convención)
- **Base de Datos y Override**: La lista de activos se limitó estrictamente a 109 bonos permitidos en `bonds_data_dictionary.json`. El bono `BACAO` cuenta con un override manual de moneda a `"CCL"` que no debe ser sobrescrito en futuras actualizaciones de metadatos.
- **Rediseño de Filtros Multiselección**:
  - Reemplazo de controles de búsqueda y dropdowns nativos en `index.html` por componentes de multiselección personalizados (`.custom-multiselect`).
  - Los desplegables no utilizan checkboxes HTML nativos; se gestionan mediante eventos CSS/JS que aplican la clase `.selected` y muestran un check lateral (`✓`).
  - **Filtros en Cascada**: El filtro de **Ticker** (pesos ARS) se conecta dinámicamente con el de **Emisor**. Si se modifican los emisores, la lista de tickers seleccionables se regenera mostrando solo los de los emisores seleccionados (ej: marcar solo YPF limita los tickers a *YM34O, YM35O, etc.*).
- **Consistencia de Precios (Convención Dirty)**: Se alineó el cálculo del Screener de Mercado con el Analizador Individual. En ambas pantallas, la cotización provista por la API de BYMA se trata como **Precio Dirty** de manera directa, garantizando que el cálculo de la TIR sea idéntico en todos los paneles (ej: YM39O a 114.75 arroja una TIR de **5.8042%**).
- **Comportamiento del Filtro de Moneda**: Por defecto, todo el monitor calcula rendimientos priorizando la mejor cotización disponible (usualmente MEP). El filtro "Moneda de Liquidación" en el screener simplemente filtra y muestra las ONs que pagan en la moneda correspondiente basándose en su atributo `moneda_pago` estático (por defecto inicializado en MEP).

---

## Instrucciones y Pautas para Próximos Agentes

> [!IMPORTANT]
> **Consistencia Financiera**:
> Las cotizaciones de mercado consumidas por el backend y cargadas por el frontend en el Screener se deben tratar como **Precio Dirty** (Dirty Price) para el descuento de flujos. No sumes el interés corrido de forma redundante en los cálculos del Screener.

> [!WARNING]
> **Preservación del Backup**:
> Si necesitas realizar restauraciones o filtrados de metadatos masivos, respeta los archivos auxiliares y **nunca sobrescribas** la moneda de pago de `BACAO` que fue fijada manualmente a `CCL`.

> [!TIP]
> **Reutilización de Componentes**:
> Si vas a agregar nuevos filtros dinámicos al Screener de Mercado, reutiliza la clase `Multiselect` definida en `app.js` y los estilos declarados para `.custom-multiselect` en `style.css`.

### Comandos de Ejecución Local
Para correr el monitor localmente, se provee el script por lotes **run.bat** en la raíz del proyecto. Este levanta el servidor web en `http://localhost:8000`.
