import os
import json
import datetime
from fixed_income import (
    compile_data_dictionary,
    get_bond_state,
    calculate_parity,
    solve_ytm,
    calculate_duration_and_convexity,
    bond_price_from_yield,
    parse_date,
    clean_to_dirty_price,
    dirty_to_clean_price
)

PANEL_FILE = "on_panel.json"
DICT_FILE = "bonds_data_dictionary.json"

def load_data_dictionary() -> dict:
    if not os.path.exists(DICT_FILE):
        print(f"Data dictionary {DICT_FILE} not found. Compiling it now...")
        return compile_data_dictionary()
    with open(DICT_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def load_byma_prices() -> dict:
    """
    Load live/last closing prices from the fetched on_panel.json.
    Returns a dict: {symbol: {'price': float, 'currency': str, 'settlement': str}}
    """
    prices = {}
    if os.path.exists(PANEL_FILE):
        try:
            with open(PANEL_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    sym = item.get("symbol")
                    if not sym:
                        continue
                    price = float(item.get("trade", 0.0))
                    # Fallback to closing or settlement price if trade is 0.0
                    if price == 0.0:
                        price = float(item.get("closingPrice", 0.0))
                    if price == 0.0:
                        price = float(item.get("previousClosingPrice", 0.0))
                    
                    ccy = item.get("denominationCcy", "ARS")
                    sett = item.get("settlementType", "2")  # "1" = CI, "2" = 24hs
                    
                    # Prioritize 24hs settlement or non-zero price
                    if sym not in prices or (sett == "2" and price > 0.0) or prices[sym]["price"] == 0.0:
                        prices[sym] = {
                            "price": price,
                            "currency": ccy,
                            "settlement": "CI" if sett == "1" else "24hs"
                        }
        except Exception as e:
            print(f"Warning: Failed to load BYMA prices from {PANEL_FILE}: {e}")
    return prices

def format_currency(val: float, ccy: str) -> str:
    if ccy == "USD" or ccy == "EXT":
        return f"USD {val:,.2f}"
    return f"ARS {val:,.2f}"

def print_header(title: str):
    print("\n" + "=" * 80)
    print(f" {title} ".center(80, "="))
    print("=" * 80)

def main():
    print("================================================================================")
    print("                FIXED-INCOME ANALYSIS TOOL (Argentine Corporate Bonds)          ")
    print("================================================================================")
    
    bonds = load_data_dictionary()
    byma_prices = load_byma_prices()
    
    while True:
        print("\nOptions:")
        print("1. Analyze a specific bond")
        print("2. List all available bond tickers")
        print("3. Refresh data dictionary from Cashflows.xlsx")
        print("4. Exit")
        
        choice = input("\nSelect an option (1-4): ").strip()
        
        if choice == "4":
            print("\nExiting. Thank you!")
            break
            
        elif choice == "3":
            bonds = compile_data_dictionary()
            byma_prices = load_byma_prices()
            
        elif choice == "2":
            print_header("AVAILABLE BOND TICKERS")
            tickers = sorted(list(bonds.keys()))
            # Print in columns of 8 tickers
            cols = 8
            for i in range(0, len(tickers), cols):
                row = tickers[i:i+cols]
                print("  ".join(f"{t:<9}" for t in row))
            print(f"\nTotal: {len(tickers)} bonds in dictionary.")
            
        elif choice == "1":
            ticker_input = input("\nEnter bond ticker (e.g. LMS7O, MSSEO, DNC7O): ").strip().upper()
            if ticker_input not in bonds:
                # Try to map it if they entered a USD variant (e.g. LMS7D -> LMS7O)
                found = False
                for t, info in bonds.items():
                    if info["ticker_usd"] == ticker_input or info["ticker_usdc"] == ticker_input:
                        ticker_input = t
                        found = True
                        break
                if not found:
                    print(f"Error: Ticker {ticker_input} not found in data dictionary.")
                    continue
            
            bond_info = bonds[ticker_input]
            print_header(f"BOND: {ticker_input} - {bond_info['emisor']}")
            
            print(f"  ISIN:               {bond_info['isin']}")
            print(f"  Governing Law:      {bond_info['ley']}")
            print(f"  Nominal Currency:   {bond_info['moneda_original']}")
            if bond_info.get("moneda_liquidacion"):
                print(f"  Trading Currency:   {bond_info['moneda_liquidacion']}")
            if bond_info.get("cupon_excel") is not None:
                print(f"  Excel Coupon Rate:  {bond_info['cupon_excel']:.4f}%")
            print(f"  Amortization:       {bond_info['forma_amortizacion']}")
            print(f"  Coupon Description: {bond_info['interes_descripcion']}")
            
            # Show trading lines and prices in BYMA
            print("\n  Market Prices in BYMA:")
            t_ars = bond_info["ticker_ars"]
            t_usd = bond_info["ticker_usd"]
            t_usdc = bond_info["ticker_usdc"]
            
            p_ars = byma_prices.get(t_ars)
            p_usd = byma_prices.get(t_usd)
            p_usdc = byma_prices.get(t_usdc)
            
            print(f"    - ARS Line ({t_ars}):   " + (f"{p_ars['price']:,.2f} Pesos ({p_ars['settlement']})" if p_ars else "No trade data"))
            print(f"    - USD MEP Line ({t_usd}): " + (f"USD {p_usd['price']:,.2f} ({p_usd['settlement']})" if p_usd else "No trade data"))
            print(f"    - USD CCL Line ({t_usdc}): " + (f"USD {p_usdc['price']:,.2f} ({p_usdc['settlement']})" if p_usdc else "No trade data"))
            
            # Setup inputs for calculation
            # 1. Valuation Date
            today_str = datetime.date.today().strftime("%Y-%m-%d")
            # Default to a date where the bond is active if it matured
            cfs = bond_info["cashflows"]
            if not cfs:
                print("Error: No cashflows parsed for this bond.")
                continue
                
            matured_today = parse_date(today_str) > parse_date(cfs[-1]["fecha"])
            default_val_date = today_str
            if matured_today:
                # Default to emission date or first coupon date minus 180 days to see math
                first_date = parse_date(cfs[0]["fecha"])
                default_val_date = (first_date - datetime.timedelta(days=180)).strftime("%Y-%m-%d")
                print(f"\n  [NOTE] Bond already matured on {cfs[-1]['fecha']}.")
                print(f"  Setting default valuation date to pre-maturity: {default_val_date}")
            
            val_date_input = input(f"  Enter valuation date (YYYY-MM-DD) [{default_val_date}]: ").strip()
            if not val_date_input:
                val_date_input = default_val_date
                
            # 2. Compounding
            comp_input = input("  Enter compounding type (1: annual, 2: semiannual) [1]: ").strip()
            compounding = "semiannual" if comp_input == "2" else "annual"
            
            # Run Technical calculations first to obtain accrued interest
            emission_date = bond_info.get("fecha_emision")
            state = get_bond_state(val_date_input, cfs, emission_date)
            
            if state["matured"]:
                print(f"\n  [RESULT] Bond has matured on the valuation date {val_date_input}.")
                continue
                
            technical_value = state["technical_value"]
            accrued_interest = state["accrued_interest"]
            residual_capital = state["residual_capital"]
            
            # 3. Clean or Dirty Price Prompt
            print(f"\n  Accrued interest on {val_date_input} is {accrued_interest:,.4f}%")
            price_type = input("  Input price type (1: Clean Price, 2: Dirty Price) [2]: ").strip()
            if not price_type:
                price_type = "2"
                
            # Suggest a price based on USD MEP or CCL if available, otherwise default to 100.0
            suggested_price = 100.0
            if p_usd and p_usd["price"] > 0:
                suggested_price = p_usd["price"]
            elif p_usdc and p_usdc["price"] > 0:
                suggested_price = p_usdc["price"]
                
            if price_type == "1":
                price_input = input(f"  Enter clean price [{suggested_price}]: ").strip()
                clean_price = float(price_input) if price_input else suggested_price
                dirty_price = clean_to_dirty_price(clean_price, accrued_interest)
                print(f"    -> Calculated Dirty Price: USD {dirty_price:,.4f}")
            else:
                price_input = input(f"  Enter dirty price [{suggested_price}]: ").strip()
                dirty_price = float(price_input) if price_input else suggested_price
                clean_price = dirty_to_clean_price(dirty_price, accrued_interest)
                print(f"    -> Calculated Clean Price: USD {clean_price:,.4f}")
            
            parity = calculate_parity(dirty_price, technical_value)
            
            print_header("TECHNICAL DETAILS")
            print(f"  Valuation Date:       {val_date_input}")
            print(f"  Residual Capital:     {residual_capital:,.4f}%")
            print(f"  Accrued Interest:     {accrued_interest:,.4f}%")
            print(f"  Technical Value:      {technical_value:,.4f}%")
            print(f"  Current Period:")
            print(f"    - Previous Payment: {state['prev_coupon_date']}")
            print(f"    - Next Payment:     {state['next_coupon_date']}")
            print(f"    - Accrued Days:     {state['days_accrued']} / {state['days_in_period']} days")
            
            print_header("QUANTITATIVE RESULTS")
            print(f"  Dirty Price:          USD {dirty_price:,.4f}")
            print(f"  Clean Price:          USD {clean_price:,.4f}")
            print(f"  Parity:               {parity:,.2f}%")
            
            # Solve YTM
            ytm = solve_ytm(dirty_price, val_date_input, cfs, compounding=compounding)
            if ytm is not None:
                print(f"  YTM ({compounding}):    {ytm*100:,.4f}%")
                
                # Duration & Convexity
                metrics = calculate_duration_and_convexity(dirty_price, ytm, val_date_input, cfs, compounding=compounding)
                print(f"  Macaulay Duration:    {metrics['macaulay_duration']:,.4f} years")
                print(f"  Modified Duration:    {metrics['modified_duration']:,.4f} years")
                print(f"  Convexity:            {metrics['convexity']:,.4f}")
            else:
                print("  YTM:                  Solver failed to find a yield.")
                metrics = None
                
            # Print Future Cashflows Schedule
            print_header("FUTURE CASHFLOW SCHEDULE")
            print(f" {'Date':<12} | {'Prev Capital':<13} | {'Amortization':<13} | {'Interest':<11} | {'Total Flow':<11} | {'Discounted PV':<13}")
            print("-" * 85)
            
            val_d = parse_date(val_date_input)
            for cf in cfs:
                cf_date = parse_date(cf["fecha"])
                if cf_date <= val_d:
                    continue
                
                flow = cf["flujo"]
                # Calculate present value discounted at resolved YTM
                if ytm is not None:
                    t_years = (cf_date - val_d).days / 365.0
                    if compounding == "annual":
                        pv = flow / ((1.0 + ytm) ** t_years)
                    else:
                        pv = flow / ((1.0 + ytm / 2.0) ** (2.0 * t_years))
                    pv_str = f"{pv:,.4f}"
                else:
                    pv_str = "N/A"
                    
                print(f" {cf['fecha']:<12} | {cf['capital_previo']:<13,.4f} | {cf['amortizacion']:<13,.4f} | {cf['renta']:<11,.4f} | {cf['flujo']:<11,.4f} | {pv_str:<13}")
                
            print("=" * 85)

if __name__ == "__main__":
    main()
