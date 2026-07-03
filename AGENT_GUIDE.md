# AI Agent Context Guide: Fixed-Income Analyzer

This document provides future AI coding agents (such as Gemini/Antigravity) with the necessary technical, architectural, and mathematical context to modify, debug, or extend this repository.

---

## 1. Mathematical Formulas & Conventions

The quantitative core is implemented in Python ([calculator.py](file:///c:/Users/USUARIO/Desktop/Antigravity_Projects/Herramientas%20de%20calculo/fixed_income/calculator.py)) and mirrored in JavaScript ([app.js](file:///c:/Users/USUARIO/Desktop/Antigravity_Projects/Herramientas%20de%20calculo/app.js)).

### Accrued Interest (Renta Corrida) & Technical Value
- We calculate accrued interest using the **exact day count fraction of the current coupon period**:
  $$\text{Days Accrued} = t - t_{prev}$$
  $$\text{Days in Period} = t_{next} - t_{prev}$$
  $$\text{Accrued Interest} = \text{Coupon Renta} \times \frac{\text{Days Accrued}}{\text{Days in Period}}$$
  - **Boundary Condition:** On coupon payment dates ($t = t_{next}$), the accrued interest resets to $0$, and outstanding capital is updated.
- **Technical Value ($V_T$):** Sum of outstanding capital residual plus accrued interest:
  $$V_T = V_{residual} + \text{Accrued Interest}$$
- **Parity ($P$):** Defined as the ratio between the Dirty Price ($P_{dirty}$) and the Technical Value ($V_T$):
  $$\text{Parity} = \frac{P_{dirty}}{V_T} \times 100$$

### Clean vs. Dirty Price Conversion
- In the Argentine corporate market (BYMA), bonds are traded and quoted in **Clean Price** (excluding accrued interest).
- Calculations (TIR/YTM, Durations) must always discount cashflows against the **Dirty Price** ($P_{dirty}$):
  $$P_{dirty} = P_{clean} + \text{Accrued Interest}$$
  $$P_{clean} = P_{dirty} - \text{Accrued Interest}$$

### Yield to Maturity (YTM) Solver
The YTM is solved numerically by finding the root $y$ of:
- **Annual Compounding:**
  $$P_{dirty} = \sum_{j=1}^N \frac{CF_j}{(1 + y)^{\Delta t_j}}$$
- **Semi-annual Compounding:**
  $$P_{dirty} = \sum_{j=1}^N \frac{CF_j}{(1 + y/2)^{2\Delta t_j}}$$
where $\Delta t_j = \frac{\text{Days}(t_j - t)}{365.0}$ is the exact year fraction.
- **Numerical Solver:** Standard Secant Method in Python, with a Bisection Method fallback to guarantee convergence when initial guesses fail or bounds are wide. The JS engine implements a 100-iteration Bisection solver which is mathematically robust and has zero external dependencies.

### Macaulay Duration ($D$), Modified Duration ($MD$), and Convexity ($C$)
- **Annual Compounding:**
  $$D = \frac{1}{P_{dirty}} \sum_j \frac{CF_j \Delta t_j}{(1+y)^{\Delta t_j}}$$
  $$MD = \frac{D}{1 + y}$$
  $$C = \frac{1}{P_{dirty}} \sum_j \frac{CF_j \Delta t_j (\Delta t_j + 1)}{(1+y)^{\Delta t_j + 2}}$$
- **Semi-annual Compounding:**
  $$D = \frac{1}{P_{dirty}} \sum_j \frac{CF_j \Delta t_j}{(1+y/2)^{2\Delta t_j}}$$
  $$MD = \frac{D}{1 + y/2}$$
  $$C = \frac{1}{P_{dirty}} \sum_j \frac{CF_j \Delta t_j (\Delta t_j + 0.5)}{(1+y/2)^{2\Delta t_j + 2}}$$

---

## 2. Database Schema (`bonds_data_dictionary.json`)

The parser script [parser.py](file:///c:/Users/USUARIO/Desktop/Antigravity_Projects/Herramientas%20de%20calculo/fixed_income/parser.py) compiles raw spreadsheets into a unified JSON database. The dictionary is keyed by the base ARS ticker (typically 5 letters ending with `O`, e.g., `"LMS7O"`).

### Schema of each bond entry:
```json
"LMS7O": {
  "base_ticker": "LMS7",
  "ticker_ars": "LMS7O",
  "ticker_usd": "LMS7D",     // MEP Trading line
  "ticker_usdc": "LMS7C",    // CCL Trading line
  "isin": "ARARGE320623",
  "emisor": "LOMA NEGRA COMPAÑÍA INDUSTRIAL ARGENTINA S.A.",
  "ley": "Ley Local (Argentina)", // Mapped ARG -> Ley Local, NY -> Ley Extranjera
  "moneda_original": "Dólares",
  "moneda_liquidacion": "MEP",    // Mapped from excel column 'Moneda' (MEP vs CCL)
  "cupon_excel": 6.5,             // Annual coupon rate in %
  "fecha_emision": "2023-11-07",
  "fecha_vencimiento": "2026-11-07",
  "forma_amortizacion": "al vencimiento",
  "interes_descripcion": "FIJO 6,50%",
  "cashflows": [
    {
      "fecha": "2026-05-07",
      "capital_residual": 100.0,
      "amortizacion": 0.0,
      "renta": 3.22328,
      "flujo": 3.22328,
      "capital_previo": 100.0
    }
  ]
}
```

---

## 3. Extension Guidelines

### Adding New Bonds or Cashflows
1. Paste the raw coupon payment schedule columns into the spreadsheet `Cashflows.xlsx` under the sheet `cashflows.ON`.
2. Add static metadata attributes (Issuer, Law, payment currency, coupon rate) to the `Datos de bonos excel.xlsx` (Hoja 2) spreadsheet using the bond base ticker as the index key.
3. Re-run `python fixed_income/parser.py` to compile the new entries.

### Modifying Financial Calculations
- If you change formulas in [calculator.py](file:///c:/Users/USUARIO/Desktop/Antigravity_Projects/Herramientas%20de%20calculo/fixed_income/calculator.py), you **must** replicate those changes in [app.js](file:///c:/Users/USUARIO/Desktop/Antigravity_Projects/Herramientas%20de%20calculo/app.js) to keep the web client consistent with the Python backend.
- Run `python -m unittest fixed_income/test_calculations.py` to confirm that the package test cases pass successfully.
