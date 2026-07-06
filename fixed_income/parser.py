import os
import json
import time
import requests
import pandas as pd
import urllib3
from typing import Optional

# Suppress SSL warnings for BYMA certs
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BYMA_API_BASE = "https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Content-Type": "application/json",
}

CACHE_FILE = "bond_metadata_cache.json"

ALLOWED_TICKERS = {
    "T662O", "VBC2O", "YFCNO", "RC2CO", "BACAO", "AFCIO", "BGC4O", "YFCKO", "DNC3O",
    "BYCWO", "BPCUO", "BF39O", "LMS8O", "BYCXO", "YM41O", "PNDCO", "T672O", "IRCJO",
    "YM35O", "VSCOO", "VBC1O", "VSCWO", "PN42O", "T641O", "YM37O", "RCCRO", "YFCMO",
    "HJCIO", "TLCVO", "IRCQO", "TLCQO", "YCAMO", "LOC5O", "YM38O", "PN38O", "LMS7O",
    "TTCBO", "TTC8O", "PLC1O", "IRCFO", "YMCIO", "PLC3O", "OLC5O", "DNC5O", "MGCQO",
    "VSCPO", "YM40O", "BYCHO", "YMCYO", "YMCZO", "MGCNO", "GN47O", "CS47O", "YFCLO",
    "PN37O", "TLCOO", "HJCKO", "LOC6O", "PLC6O", "TLCUO", "YM42O", "MGCTO", "OLC6O",
    "TTCEO", "ARC1O", "BACGO", "NPCCO", "PN41O", "DNC7O", "PN35O", "TTC9O", "PLC2O",
    "VSCUO", "YM43O", "TLCMO", "MCC3O", "YM39O", "NPCDO", "TLCWO", "OLC7O", "VSCRO",
    "TTCDO", "BACHO", "YMCXO", "PNXCO", "PLC5O", "TSC3O", "MGCMO", "YFCJO", "PN36O",
    "TTCAO", "DNCAO", "YMCJO", "PLC4O", "VSCVO", "RC1CO", "TLCPO", "YM34O", "GN49O",
    "IRCPO", "TLCTO", "MGCOO", "VSCTO", "PN43O", "TSC4O", "PLC7O", "VSCXO", "MGCRO",
    "T673O", "DNCBO"
}

def fetch_byma_bond_info(ticker: str) -> Optional[dict]:
    """
    Fetch bond metadata (ISIN, emisor, etc.) from the public BYMA API.
    """
    url = f"{BYMA_API_BASE}/bnown/fichatecnica/especies/general"
    try:
        r = requests.post(url, headers=HEADERS, json={"symbol": ticker}, timeout=10, verify=False)
        r.raise_for_status()
        resp = r.json()
        if not resp.get("empty") and resp.get("data"):
            return resp["data"][0]
    except Exception as e:
        print(f"Warning: Failed to fetch metadata for {ticker} from BYMA: {e}")
    return None

def load_cache() -> dict:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_cache(cache: dict):
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Warning: Failed to save metadata cache: {e}")

def map_ticker(ticker: str) -> tuple[str, str, str, str]:
    """
    Given a ticker (like LMS7O or DNC20), return:
    (base_ticker, ticker_ars, ticker_usd, ticker_usdc)
    """
    if ticker == "DNC20":
        return "DNC2", "DNC2O", "DNC2D", "DNC2C"
    
    if ticker.endswith("O"):
        base = ticker[:-1]
        return base, ticker, base + "D", base + "C"
    
    # Fallback if ticker doesn't follow standard O suffix
    base = ticker
    return base, ticker + "O", ticker + "D", ticker + "C"

def compile_data_dictionary(excel_path: str = "Cashflows.xlsx", output_path: str = "bonds_data_dictionary.json") -> dict:
    import shutil
    temp_excel_path = "temp_Cashflows.xlsx"
    try:
        shutil.copy2(excel_path, temp_excel_path)
        print(f"Reading cashflows from {excel_path} (via temp)...")
        df = pd.read_excel(temp_excel_path, sheet_name="cashflows.ON")
    finally:
        if os.path.exists(temp_excel_path):
            os.remove(temp_excel_path)
    
    # Rename columns to standard clean ASCII names
    df.columns = ["Ticker", "Fecha", "Moneda", "Capital", "Amortizacion", "Renta", "FlujoDeFondos", "Unnamed7"]
    
    # Drop rows where ticker or date is null
    df = df.dropna(subset=["Ticker", "Fecha"]).copy()
    
    # Group by Ticker
    grouped = df.groupby("Ticker")
    tickers = [t for t in grouped.groups.keys() if t in ALLOWED_TICKERS]
    print(f"Found {len(grouped.groups.keys())} unique tickers in cashflow sheet. Filtering to {len(tickers)} allowed tickers.")
    
    # Load additional bond characteristics from "Datos de bonos excel.xlsx" if present
    char_excel_path = "Datos de bonos excel.xlsx"
    char_df = None
    if os.path.exists(char_excel_path):
        temp_char_path = "temp_Datos_de_bonos_excel.xlsx"
        try:
            print(f"Reading static bond characteristics from {char_excel_path} (via temp)...")
            shutil.copy2(char_excel_path, temp_char_path)
            char_df = pd.read_excel(temp_char_path, sheet_name="Hoja 2")
            char_df.columns = ['Empresa', 'Bono', 'Vencimiento', 'AnioVenc', 'Precio', 'TIR', 'Duration', 'MDuration', 'DV01_100k', 'Capital', 'IntCorr', 'ValorTecnico', 'Paridad', 'Cupon', 'Legislacion', 'Moneda', 'Periodo', 'PrecioCapital', 'TirToCall']
            char_df['Bono'] = char_df['Bono'].astype(str).str.strip().str.upper()
            char_df = char_df.set_index('Bono')
        except Exception as e:
            print(f"Warning: Failed to load bond characteristics from Excel: {e}")
        finally:
            if os.path.exists(temp_char_path):
                os.remove(temp_char_path)
            
    # Load cached metadata
    metadata_cache = load_cache()
    new_fetches = 0
    
    bonds_dict = {}
    
    for ticker, group in grouped:
        if ticker not in ALLOWED_TICKERS:
            continue
        base_ticker, ticker_ars, ticker_usd, ticker_usdc = map_ticker(ticker)
        
        # Look for metadata in cache or fetch it
        meta = metadata_cache.get(ticker)
        if not meta:
            print(f"Fetching metadata for {ticker}...")
            meta = fetch_byma_bond_info(ticker)
            if meta:
                metadata_cache[ticker] = meta
                new_fetches += 1
                # Respect rate limiting
                time.sleep(0.3)
            else:
                # If BYMA doesn't have it (e.g. matured bond), store a default structure
                meta = {
                    "ley": "Unknown",
                    "emisor": "Unknown",
                    "codigoIsin": "Unknown",
                    "moneda": group["Moneda"].iloc[0] if not group["Moneda"].empty else "USD",
                    "denominacion": f"Corporate Bond {base_ticker}",
                }
                metadata_cache[ticker] = meta
        
        # Merge with Excel characteristics if available
        excel_meta = None
        if char_df is not None and ticker in char_df.index:
            excel_meta = char_df.loc[ticker]
            if isinstance(excel_meta, pd.DataFrame):
                excel_meta = excel_meta.iloc[0]
        
        emisor_val = meta.get("emisor", "Unknown")
        if (not emisor_val or emisor_val == "Unknown") and excel_meta is not None:
            emisor_val = str(excel_meta["Empresa"])
            
        ley_val = meta.get("ley", "Unknown")
        if (not ley_val or ley_val == "Unknown" or not str(ley_val).strip()) and excel_meta is not None:
            leg_val = str(excel_meta["Legislacion"])
            if leg_val == "ARG":
                ley_val = "Ley Local (Argentina)"
            elif leg_val == "NY":
                ley_val = "Ley Extranjera (Nueva York)"
            else:
                ley_val = f"Ley {leg_val}"
                
        moneda_val = meta.get("moneda", "Dólares")
        if (not moneda_val or moneda_val == "Unknown") and excel_meta is not None:
            moneda_val = "Dólares"
            
        cupon_rate_val = None
        if excel_meta is not None and not pd.isna(excel_meta["Cupon"]):
            cupon_rate_val = float(excel_meta["Cupon"]) * 100.0
            
        moneda_liq = None
        if excel_meta is not None and not pd.isna(excel_meta["Moneda"]):
            moneda_liq = str(excel_meta["Moneda"])
        if ticker == "BACAO":
            moneda_liq = "CCL"
            
        # Sort cashflows by date
        sorted_group = group.sort_values("Fecha")
        
        cashflows = []
        for _, row in sorted_group.iterrows():
            flujo = float(row["FlujoDeFondos"]) if not pd.isna(row["FlujoDeFondos"]) else 0.0
            
            # Skip emission or negative initial flow (represented as cash outflow e.g. -100)
            if flujo < 0:
                continue
                
            fecha_str = row["Fecha"].strftime("%Y-%m-%d")
            cap_residual = float(row["Capital"]) if not pd.isna(row["Capital"]) else 0.0
            amort = float(row["Amortizacion"]) if not pd.isna(row["Amortizacion"]) else 0.0
            renta = float(row["Renta"]) if not pd.isna(row["Renta"]) else 0.0
            
            # Capital outstanding BEFORE this payment occurred
            cap_previo = cap_residual + amort
            
            # If both amort and renta are zero, but flow is non-zero, let's adjust them
            if amort == 0.0 and renta == 0.0 and flujo > 0.0:
                # Fallback to coupon/renta
                renta = flujo
            
            cashflows.append({
                "fecha": fecha_str,
                "capital_residual": cap_residual,
                "amortizacion": amort,
                "renta": renta,
                "flujo": flujo,
                "capital_previo": cap_previo
            })
            
        bonds_dict[ticker] = {
            "base_ticker": base_ticker,
            "ticker_ars": ticker_ars,
            "ticker_usd": ticker_usd,
            "ticker_usdc": ticker_usdc,
            "isin": meta.get("codigoIsin", "Unknown"),
            "emisor": emisor_val,
            "ley": ley_val,
            "moneda_original": moneda_val,
            "moneda_liquidacion": moneda_liq,
            "cupon_excel": cupon_rate_val,
            "fecha_emision": meta.get("fechaEmision", None),
            "fecha_vencimiento": meta.get("fechaVencimiento", None),
            "forma_amortizacion": meta.get("formaAmortizacion", "Unknown"),
            "interes_descripcion": meta.get("interes", "Unknown"),
            "cashflows": cashflows
        }
        
    # Save cache if we performed new API calls
    if new_fetches > 0:
        save_cache(metadata_cache)
        print(f"Saved {new_fetches} new tickers to metadata cache.")
        
    # Save the compiled dictionary
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(bonds_dict, f, indent=2, ensure_ascii=False)
        
    print(f"Compiled bonds data dictionary saved to {output_path}.")
    return bonds_dict

if __name__ == "__main__":
    compile_data_dictionary()
